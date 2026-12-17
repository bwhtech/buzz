// The check-in app's service worker, served by buzz.api.checkin.service_worker so that it
// may control /b/check-in. It keeps the page and its assets, so the desk opens with no
// connection. The guest list and the check-ins made offline are kept by the page itself.

// ponytail: one cache that grows with every deploy's hashed assets; bump the name to clear it.
const CACHE = "buzz-checkin-v1"
// Every check-in URL serves the same single-page shell.
const SHELL = "/b/check-in"
const HASHED_ASSET_PREFIX = "/assets/buzz/dashboard/assets/"

self.addEventListener("install", (event) =>
	event.waitUntil(
		caches
			.open(CACHE)
			.then((cache) =>
				fetch(SHELL).then((response) =>
					response.status === 200 ? cache.put(SHELL, response) : undefined,
				),
			)
			.catch(() => {})
			.then(() => self.skipWaiting()),
	),
)

self.addEventListener("activate", (event) =>
	event.waitUntil(
		caches
			.keys()
			.then((keys) =>
				Promise.all(
					keys
						.filter((key) => key.startsWith("buzz-checkin-v") && key !== CACHE)
						.map((key) => caches.delete(key)),
				),
			)
			.then(() => self.clients.claim()),
	),
)

self.addEventListener("message", (event) => {
	if (event.data?.type !== "warm" || !Array.isArray(event.data.urls)) return
	const urls = event.data.urls.filter((raw) => {
		try {
			const url = new URL(raw, self.location.origin)
			return url.origin === self.location.origin && url.pathname.startsWith("/assets/")
		} catch {
			return false
		}
	})
	event.waitUntil(
		caches.open(CACHE).then((cache) =>
			Promise.all(
				urls.map((url) =>
					cache.match(url).then((hit) =>
						hit
							? undefined
							: fetch(url)
									.then((response) =>
										response.status === 200 ? cache.put(url, response) : undefined,
									)
									.catch(() => {}),
					),
				),
			),
		),
	)
})

// Cloned before the page reads the body, which a later clone could no longer copy.
const keep = (event, key, response) => {
	// Only whole responses: a ranged 206, as audio asks for, cannot be kept.
	if (response.status === 200) {
		const copy = response.clone()
		event.waitUntil(caches.open(CACHE).then((cache) => cache.put(key, copy)))
	}
	return response
}

self.addEventListener("fetch", (event) => {
	const { request } = event
	const url = new URL(request.url)
	if (request.method !== "GET" || url.origin !== self.location.origin) return

	// The network first, so a deploy or a new sign-in shows at once; the kept shell offline.
	if (request.mode === "navigate") {
		event.respondWith(
			fetch(request)
				.then((response) => keep(event, SHELL, response))
				.catch(async () => (await caches.match(SHELL)) ?? Response.error()),
		)
	} else if (url.pathname.startsWith(HASHED_ASSET_PREFIX)) {
		// Built dashboard assets carry a content hash in their name, so a kept copy never goes stale.
		event.respondWith(
			caches
				.match(request)
				.then((hit) => hit || fetch(request).then((response) => keep(event, request, response))),
		)
	} else if (url.pathname.startsWith("/assets/")) {
		// Unhashed assets (manifest, icons) return quickly from cache while refreshing in background.
		event.respondWith(
			caches.match(request).then((hit) => {
				const fresh = fetch(request).then((response) => keep(event, request, response))
				if (hit) {
					event.waitUntil(fresh.catch(() => {}))
					return hit
				}
				return fresh.catch(() => Response.error())
			}),
		)
	}
})
