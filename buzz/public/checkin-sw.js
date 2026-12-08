// The check-in app's service worker, served by buzz.api.checkin.service_worker so that it
// may control /b/check-in. It keeps the page and its assets, so the desk opens with no
// connection. The guest list and the check-ins made offline are kept by the page itself.

// ponytail: one cache that grows with every deploy's hashed assets; bump the name to clear it.
const CACHE = "buzz-checkin-v1"
// Every check-in URL serves the same single-page shell.
const SHELL = "/b/check-in"

self.addEventListener("install", () => self.skipWaiting())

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

// Cloned before the page reads the body, which a later clone could no longer copy.
const keep = (key, response) => {
	const copy = response.clone()
	// Only whole responses: a ranged 206, as audio asks for, cannot be kept.
	if (response.status === 200) caches.open(CACHE).then((cache) => cache.put(key, copy))
	return response
}

self.addEventListener("fetch", (event) => {
	const { request } = event
	const url = new URL(request.url)
	if (request.method !== "GET" || url.origin !== self.location.origin) return

	// The network first, so a deploy or a new sign-in shows at once; the kept shell offline.
	if (request.mode === "navigate")
		event.respondWith(
			fetch(request)
				.then((response) => keep(SHELL, response))
				.catch(() => caches.match(SHELL)),
		)
	// Built assets carry a content hash in their name, so a kept copy never goes stale.
	else if (url.pathname.startsWith("/assets/"))
		event.respondWith(
			caches.match(request).then((hit) => hit || fetch(request).then((response) => keep(request, response))),
		)
})
