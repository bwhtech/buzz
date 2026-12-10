import { createSharedComposable, useEventListener } from "@vueuse/core"
import { toast } from "frappe-ui"
import { computed, onScopeDispose, ref } from "vue"

// Chrome's install prompt event; not in TypeScript's DOM types.
interface InstallPromptEvent extends Event {
	prompt: () => Promise<void>
}

const STATIC_ASSETS = [
	"/assets/buzz/checkin.webmanifest",
	"/assets/buzz/images/buzz-logo.png",
	"/assets/buzz/images/buzz-logo.svg",
]

const addToHead = (tag: string, attributes: Record<string, string>) => {
	const element = document.createElement(tag)
	Object.assign(element, attributes)
	document.head.append(element)
	return element
}

function collectAssetUrls(): string[] {
	const urls = new Set<string>(STATIC_ASSETS)
	for (const entry of performance.getEntriesByType("resource")) {
		urls.add(entry.name)
	}
	for (const el of document.querySelectorAll<HTMLLinkElement>(
		'link[rel="stylesheet"], link[rel="modulepreload"]',
	)) {
		if (el.href) urls.add(el.href)
	}
	for (const el of document.querySelectorAll<HTMLScriptElement>("script[src]")) {
		if (el.src) urls.add(el.src)
	}
	return [...urls].filter((raw) => {
		try {
			const parsed = new URL(raw, location.origin)
			return parsed.origin === location.origin && parsed.pathname.startsWith("/assets/")
		} catch {
			return false
		}
	})
}

const warmAssets = () =>
	navigator.serviceWorker?.ready
		.then((reg) => reg.active?.postMessage({ type: "warm", urls: collectAssetUrls() }))
		.catch(() => {})

const isIos =
	/iPad|iPhone|iPod/.test(navigator.userAgent) ||
	(navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1)

/** Opened as the installed app, where links outside /b/check-in leave it. */
export const isStandalone = () =>
	matchMedia("(display-mode: standalone)").matches ||
	(navigator as { standalone?: boolean }).standalone === true

/**
 * Makes the check-in page an app a phone can install: a manifest scoped to /b/check-in, and
 * a service worker that keeps the page for offline use. Only the check-in page offers this,
 * so installing from it opens straight into check-in.
 */
export const useCheckInApp = createSharedComposable(() => {
	const manifestLink = addToHead("link", {
		rel: "manifest",
		href: "/assets/buzz/checkin.webmanifest",
	})
	const touchIconLink = addToHead("link", {
		rel: "apple-touch-icon",
		href: "/assets/buzz/images/buzz-logo.png",
	})
	onScopeDispose(() => {
		manifestLink.remove()
		touchIconLink.remove()
	})

	navigator.serviceWorker
		?.register("/api/method/buzz.api.checkin.service_worker", { scope: "/b/check-in" })
		.then(warmAssets)
		.catch(() => {})

	useEventListener(navigator.serviceWorker, "controllerchange", warmAssets)

	const installed = ref(isStandalone())
	const prompt = ref<InstallPromptEvent | null>(null)
	useEventListener(window, "beforeinstallprompt", (event) => {
		event.preventDefault()
		prompt.value = event as InstallPromptEvent
	})
	useEventListener(window, "appinstalled", () => (installed.value = true))

	const install = () => {
		if (prompt.value) {
			return prompt.value
				.prompt()
				.catch(() => {})
				.finally(() => (prompt.value = null))
		}
		// Safari has no prompt to call: the share sheet is the only way in.
		toast.info("Tap Share, then Add to Home Screen")
	}

	return {
		// Safari installs from its share sheet, so there it is always offered.
		canInstall: computed(() => !installed.value && (!!prompt.value || isIos)),
		installed,
		install,
		warm: warmAssets,
	}
})
