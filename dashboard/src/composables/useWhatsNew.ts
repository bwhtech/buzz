import { useCall } from "frappe-ui"
import { computed, ref } from "vue"

import { teams } from "@/data/teams"
import { userResource } from "@/data/user"
import { getWhatsNewEntries, isUnseen, WHATS_NEW_RELEASE } from "@/whatsnew"

// Shared so the sidebar card, user menu and command palette open the same dialog.
export const whatsNewOpen = ref(false)
// The dialog mounts on its first open, so its code loads only when needed.
export const whatsNewMounted = ref(false)
// The slide the dialog opens on: the sidebar card opens at the update it is showing.
export const whatsNewStart = ref(0)

export const whatsNewEntries = computed(() => getWhatsNewEntries())

const ORGANIZER_ROLES = ["System Manager", "Event Manager"]

// Attendees share /manage/events with organizers; a System Manager may hold no team.
const isOrganizer = computed(
	() =>
		teams.value.length > 0 ||
		Boolean(userResource.data?.roles?.some((row) => ORGANIZER_ROLES.includes(row.role))),
)

export const canShowWhatsNew = computed(
	() =>
		isOrganizer.value && whatsNewEntries.value.length > 0 && window.playground?.hours_left == null,
)

// Set on dismiss, so the card and dot go at once instead of on the next user fetch.
const seenHere = ref<string | null>(null)
const seen = computed(() => seenHere.value ?? userResource.data?.whats_new_seen)

// Waits for the user record, so a seen release never flashes the card while it loads.
export const hasUnseenWhatsNew = computed(
	() =>
		canShowWhatsNew.value && Boolean(userResource.data) && isUnseen(seen.value, WHATS_NEW_RELEASE),
)

const markSeen = useCall<unknown, { release: string }>({
	url: "/api/v2/method/buzz.api.account.mark_whats_new_seen",
	method: "POST",
	immediate: false,
})

export function openWhatsNew(source: "sidebar" | "user-menu" | "command-palette", start = 0) {
	whatsNewStart.value = start
	whatsNewMounted.value = true
	whatsNewOpen.value = true
	window.posthog?.capture("whats_new_opened", {
		source,
		release: WHATS_NEW_RELEASE,
	})
}

// Hides the card and dot at once; the server copy keeps it hidden on other devices.
export function markWhatsNewSeen() {
	if (!isUnseen(seen.value, WHATS_NEW_RELEASE)) return
	seenHere.value = WHATS_NEW_RELEASE
	// A failed save only means the dialog shows again on the next visit.
	markSeen.submit({ release: WHATS_NEW_RELEASE }).catch(() => {})
}
