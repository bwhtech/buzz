// Clips live outside the repo, on a public bucket. Keys are never overwritten: a new
// recording bumps the -v<n> suffix.
const MEDIA = "https://media.buzz.events/buzz/whatsnew"

// The current release. Bump it with every new set of entries so organizers see them again.
export const WHATS_NEW_RELEASE = "2026-12-18"

export interface WhatsNewEntry {
	id: string
	title: string
	line: string
	icon: string
	video?: string
	poster?: string
	// The CSS transform-origin the sidebar card zooms the poster at, when it has no demo.
	posterFocus?: string
}

// Only the current release: git history keeps the old ones. A function, not a constant,
// so strings translate after the translations load. Plain `__` calls, so the extractor finds them.
export function getWhatsNewEntries(): WhatsNewEntry[] {
	return [
		{
			id: "notifications",
			title: __("Notifications"),
			line: __("Get told in Buzz when something happens on your events and communities."),
			icon: "lucide-bell",
			video: `${MEDIA}/notifications-v1.mp4`,
			poster: `${MEDIA}/notifications-v1.webp`,
		},
		{
			id: "event-notifications",
			title: __("Notifications per event"),
			line: __("Choose email, inbox only or mute for each event from the bell in its header."),
			icon: "lucide-bell-off",
			video: `${MEDIA}/event-notifications-v1.mp4`,
			poster: `${MEDIA}/event-notifications-v1.webp`,
		},
		{
			id: "command-palette",
			title: __("Search everything"),
			line: __("Press Ctrl K or ⌘ K to jump to any event, community or page."),
			icon: "lucide-search",
			video: `${MEDIA}/command-palette-v1.mp4`,
			poster: `${MEDIA}/command-palette-v1.webp`,
		},
		{
			id: "check-in-app",
			title: __("Check-in app"),
			line: __(
				"Add the check-in page to your phone's home screen and check guests in from an app.",
			),
			icon: "lucide-smartphone",
			video: `${MEDIA}/check-in-app-v2.mp4`,
			poster: `${MEDIA}/check-in-app-v2.webp`,
		},
		{
			id: "offline-check-in",
			title: __("Offline check-in"),
			line: __(
				"Keep checking guests in when the venue Wi-Fi drops. Buzz syncs them when you are back online.",
			),
			icon: "lucide-wifi-off",
			video: `${MEDIA}/offline-check-in-v2.mp4`,
			poster: `${MEDIA}/offline-check-in-v2.webp`,
		},
	]
}

// Dates in YYYY-MM-DD form sort as strings.
export function isUnseen(seen: string | null | undefined, release: string): boolean {
	return !seen || seen < release
}
