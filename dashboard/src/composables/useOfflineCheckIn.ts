import { useLocalStorage, useOnline } from "@vueuse/core"
import { call, dayjs, toast } from "frappe-ui"
import { computed, onMounted, ref, watch } from "vue"

import type { EventGuest, EventGuests } from "@/types"
import { fetchAllPages } from "@/utils/fetchAllPages"
import {
	type QueuedCheckIn,
	checkInError,
	isNetworkError,
	offlineGuests,
	withArrival,
} from "@/utils/offlineCheckIn"
import { serverErrorMessage } from "@/utils/serverError"

type Roster = { meta: Omit<EventGuests, "guests">; guests: EventGuest[]; saved_at: string }

// What a check-in made on the device answers with, shaped like the API's own reply.
export interface OfflineResult {
	error?: string
	message?: string
	ticket?: { id: string; check_in_time: string | null }
	zones?: EventGuest["zones"]
}

// Not in localStorage: a large event's guest list outgrows its few megabytes.
const DATA_CACHE = "buzz-checkin-data"
const rosterKey = (event: string) => `/b/check-in/offline/${encodeURIComponent(event)}`

const online = useOnline()
const roster = ref<Roster | null>(null)
const queue = useLocalStorage<QueuedCheckIn[]>("buzz:checkin-queue", [])
const syncing = ref(false)
let rosterEvent = ""

/** Offline with a guest list on the device: the page works from that list. */
export const offline = computed(() => !online.value && !!roster.value)

const saveRoster = () =>
	roster.value &&
	caches
		?.open(DATA_CACHE)
		.then((cache) => cache.put(rosterKey(rosterEvent), Response.json(roster.value)))
		.catch(() => {})

async function loadRoster(event: string) {
	rosterEvent = event
	roster.value = null
	try {
		const hit = await (await caches.open(DATA_CACHE)).match(rosterKey(event))
		if (hit && rosterEvent === event) roster.value = await hit.json()
	} catch {
		// No Cache Storage (an insecure origin): the page works online only.
	}
}

export const findGuest = (ticket: string) =>
	roster.value?.guests.find((guest) => guest.name === ticket)

/** A check-in on the device, queued until the server can take it. */
export function checkInOffline(ticket: string, zone: string): OfflineResult {
	const guest = findGuest(ticket)
	if (!guest) return { error: "This ticket is not in the guest list saved on this device" }
	const error = checkInError(guest, zone)
	if (error) return { error }

	// ponytail: the server stamps its own time when the queue syncs, not the offline arrival.
	// In the site's time zone, as the server writes it and the page reads it.
	const system = window.timezone?.system
	const at = (system ? dayjs().tz(system) : dayjs()).format("YYYY-MM-DD HH:mm:ss")
	guest.zones = withArrival(guest, zone, at)
	const name = guest.attendee_name || guest.attendee_email || ticket
	queue.value = [...queue.value, { event: rosterEvent, ticket, zone, name }]
	saveRoster()
	return {
		message: "Checked in. It will sync when you are back online.",
		ticket: { id: ticket, check_in_time: at },
		zones: guest.zones,
	}
}

/** Offline, only a check-in still waiting in the queue can be taken back. */
export function undoOffline(ticket: string, zone: string): OfflineResult {
	const queued = queue.value.find((item) => item.ticket === ticket && item.zone === zone)
	const guest = findGuest(ticket)
	if (!queued || !guest) return { error: "Undoing a synced check-in needs a connection" }
	queue.value = queue.value.filter((item) => item !== queued)
	guest.zones = withArrival(guest, zone, null)
	saveRoster()
	return {
		message: "Check-in undone",
		ticket: { id: ticket, check_in_time: null },
		zones: guest.zones,
	}
}

/** Send the queued check-ins, oldest first; stop at the first failed connection. */
async function sync(): Promise<number> {
	if (syncing.value || !online.value || !queue.value.length) return 0
	syncing.value = true
	let synced = 0
	const failed: string[] = []
	try {
		for (const item of queue.value) {
			try {
				await call("buzz.api.checkin.checkin_ticket", {
					ticket_id: item.ticket,
					...(item.zone && { zone: item.zone }),
				})
				synced++
			} catch (error) {
				if (isNetworkError(error)) break
				// Refused for good, such as checked in at another desk meanwhile: say so and drop it.
				failed.push(`${item.name}: ${serverErrorMessage(error)}`)
			}
			queue.value = queue.value.filter(
				(row) => !(row.ticket === item.ticket && row.zone === item.zone),
			)
		}
	} finally {
		syncing.value = false
	}
	if (synced) toast.success(`Synced ${synced} offline check-in${synced === 1 ? "" : "s"}`)
	if (failed.length) toast.error(`Not synced. ${failed.join(". ")}`)
	return synced + failed.length
}

/**
 * The check-in page's offline mode. Online, it keeps a copy of the whole guest list on the
 * device; offline, the page lists, scans and checks guests in from that copy, and the
 * check-ins sync when the connection is back. The server stays the source of truth: a
 * check-in it refuses on sync is dropped and reported.
 */
export function useOfflineCheckIn(event: string, { onSynced }: { onSynced: () => void }) {
	const downloading = ref(false)

	// ponytail: walks the list a hundred guests at a time; a dedicated light endpoint if
	// events of many thousands make this slow.
	async function download(meta: EventGuests) {
		if (downloading.value || !online.value) return
		downloading.value = true
		try {
			const guests = await fetchAllPages<EventGuest, EventGuests>(
				"buzz.api.checkin.get_checkin_guests",
				{ event },
				(page) => page.guests.map((guest) => ({ ...guest, answers: [] })),
			)
			const { guests: _, ...rest } = meta
			rosterEvent = event
			roster.value = { meta: rest, guests, saved_at: dayjs().format() }
			saveRoster()
		} catch {
			// Kept from the last download; the next page load tries again.
		} finally {
			downloading.value = false
		}
	}

	const syncThenRefresh = () => sync().then((count) => count && onSynced())

	onMounted(() => loadRoster(event).then(syncThenRefresh))
	watch(online, (now) => now && syncThenRefresh())

	return {
		online,
		offline,
		roster,
		download,
		syncing,
		sync,
		pending: computed(() => queue.value.length),
		guests: (options: Parameters<typeof offlineGuests>[1]) =>
			offlineGuests(roster.value?.guests ?? [], options),
	}
}
