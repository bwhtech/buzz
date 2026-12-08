import { createSharedComposable } from "@vueuse/core"
import { toast } from "frappe-ui"
import { computed, ref } from "vue"

// Chrome's install prompt event; not in TypeScript's DOM types.
interface InstallPromptEvent extends Event {
	prompt: () => Promise<void>
}

const addToHead = (tag: string, attributes: Record<string, string>) => {
	const element = document.createElement(tag)
	Object.assign(element, attributes)
	document.head.append(element)
}

const isIos = /iPad|iPhone|iPod/.test(navigator.userAgent)

/**
 * Makes the check-in page an app a phone can install: a manifest scoped to /b/check-in, and
 * a service worker that keeps the page for offline use. Only the check-in page offers this,
 * so installing from it opens straight into check-in.
 */
export const useCheckInApp = createSharedComposable(() => {
	addToHead("link", { rel: "manifest", href: "/assets/buzz/checkin.webmanifest" })
	addToHead("link", { rel: "apple-touch-icon", href: "/assets/buzz/images/buzz-logo.png" })

	navigator.serviceWorker
		?.register("/api/method/buzz.api.checkin.service_worker", { scope: "/b/check-in" })
		.catch(() => {})

	const installed = ref(
		matchMedia("(display-mode: standalone)").matches ||
			(navigator as { standalone?: boolean }).standalone === true,
	)
	const prompt = ref<InstallPromptEvent | null>(null)
	addEventListener("beforeinstallprompt", (event) => {
		event.preventDefault()
		prompt.value = event as InstallPromptEvent
	})
	addEventListener("appinstalled", () => (installed.value = true))

	const install = () => {
		if (prompt.value) return prompt.value.prompt().then(() => (prompt.value = null))
		// Safari has no prompt to call: the share sheet is the only way in.
		toast.info("Tap Share, then Add to Home Screen")
	}

	return {
		// Safari installs from its share sheet, so there it is always offered.
		canInstall: computed(() => !installed.value && (!!prompt.value || isIos)),
		install,
	}
})
