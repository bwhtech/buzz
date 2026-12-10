import { useLocalStorage, useOnline } from "@vueuse/core"
import { call, dayjs, toast } from "frappe-ui"
import { computed, onMounted, ref, watch } from "vue"

import { session } from "@/data/session"
import type { EventGuest, EventGuests, ZoneStatus } from "@/types"
import { fetchAllPages } from "@/utils/fetchAllPages"
import {
	type QueuedCheckIn,
	applyQueuedCheckIns,
	checkInError,
	isRetryableSyncError,
	offlineGuests,
	resolveZone,
	sameZone,
	withArrival,
} from "@/utils/offlineCheckIn"
import { serverErrorMessage } from "@/utils/serverError"

type Roster = {
	event?: string
	user?: string
	meta: Omit<EventGuests, "guests">
	guests: EventGuest[]
	saved_at: string
}

export interface OfflineSavedEvent {
	name: string
	title: string
	start_date: string | null
	start_time: string | null
	end_date: string | null
	end_time: string | null
}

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
const rosterReady = ref(false)
const queue = useLocalStorage<QueuedCheckIn[]>("buzz:checkin-queue", [])
const syncing = ref(false)
let rosterEvent = ""

/** Offline with a guest list on the device: the page works from that list. */
export const offline = computed(() => !online.value && !!roster.value)

export const hasRoster = () => !!roster.value

const matchesUser = (cached: Roster) => !cached.user || cached.user === session.user

const siteNow = () => {
	// In the site's time zone, as the server writes it and the page reads it.
	const system = window.timezone?.system
	return (system ? dayjs().tz(system) : dayjs()).format("YYYY-MM-DD HH:mm:ss")
}

const saveRoster = () =>
	roster.value &&
	caches
		?.open(DATA_CACHE)
		.then((cache) => cache.put(rosterKey(rosterEvent), Response.json(roster.value)))
		.catch(() => {})

async function loadRoster(event: string) {
	rosterEvent = event
	roster.value = null
	rosterReady.value = false
	try {
		const hit = await (await caches.open(DATA_CACHE)).match(rosterKey(event))
		if (hit && rosterEvent === event) {
			const cached = (await hit.json()) as Roster
			if (matchesUser(cached)) {
				roster.value = {
					...cached,
					guests: applyQueuedCheckIns(cached.guests, queue.value, event, siteNow()),
				}
			}
		}
	} catch {
		// No Cache Storage (an insecure origin): the page works online only.
	} finally {
		if (rosterEvent === event) rosterReady.value = true
	}
}

export const findGuest = (ticket: string) =>
	roster.value?.guests.find((guest) => guest.name === ticket)

export function recordRosterZones(ticket: string, zones: ZoneStatus[]) {
	const guest = findGuest(ticket)
	if (!guest) return
	guest.zones = zones
	saveRoster()
}

export function isQueued(ticket: string, zone: string): boolean {
	const guest = findGuest(ticket)
	return queue.value.some(
		(item) =>
			item.event === rosterEvent &&
			item.ticket === ticket &&
			(guest ? sameZone(guest, item.zone, zone) : item.zone === zone),
	)
}

/** A check-in on the device, queued until the server can take it. */
export function checkInOffline(ticket: string, zone: string): OfflineResult {
	const guest = findGuest(ticket)
	if (!guest) return { error: "This ticket is not in the guest list saved on this device" }
	const error = checkInError(guest, zone)
	if (error) return { error }

	const canonicalZone = resolveZone(guest, zone)
	// ponytail: the server stamps its own time when the queue syncs, not the offline arrival.
	const at = siteNow()
	guest.zones = withArrival(guest, canonicalZone, at)
	const name = guest.attendee_name || guest.attendee_email || ticket
	const alreadyQueued = queue.value.some(
		(item) =>
			item.event === rosterEvent &&
			item.ticket === ticket &&
			sameZone(guest, item.zone, canonicalZone),
	)
	if (!alreadyQueued) {
		queue.value = [...queue.value, { event: rosterEvent, ticket, zone: canonicalZone, name, at }]
	}
	saveRoster()
	return {
		message: "Checked in. It will sync when you are back online.",
		ticket: { id: ticket, check_in_time: at },
		zones: guest.zones,
	}
}

/** Offline, only a check-in still waiting in the queue can be taken back. */
export function undoOffline(ticket: string, zone: string): OfflineResult {
	const guest = findGuest(ticket)
	const queued = guest
		? queue.value.find(
				(item) =>
					item.event === rosterEvent && item.ticket === ticket && sameZone(guest, item.zone, zone),
			)
		: undefined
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

/** Send the queued check-ins, oldest first; stop at the first transient failure. */
async function sync(): Promise<number> {
	if (syncing.value || !online.value || !queue.value.length) return 0
	syncing.value = true
	let synced = 0
	const failed: string[] = []
	let authExpired = false
	try {
		while (queue.value.length) {
			const item = queue.value[0]!
			try {
				await call("buzz.api.checkin.checkin_ticket", {
					ticket_id: item.ticket,
					...(item.zone && { zone: item.zone }),
				})
				synced++
			} catch (error) {
				if (isRetryableSyncError(error)) {
					const { status, exc_type } = error as { status?: number; exc_type?: string }
					if (status === 401 || exc_type === "CSRFTokenError") authExpired = true
					break
				}
				// Refused for good, such as checked in at another desk meanwhile: say so and drop it.
				failed.push(`${item.name}: ${serverErrorMessage(error) || "Check-in refused"}`)
			}
			queue.value = queue.value.filter(
				(row) =>
					!(row.event === item.event && row.ticket === item.ticket && row.zone === item.zone),
			)
		}
	} finally {
		syncing.value = false
	}
	if (synced) toast.success(`Synced ${synced} offline check-in${synced === 1 ? "" : "s"}`)
	if (failed.length) toast.error(`Not synced. ${failed.join(". ")}`)
	if (authExpired) toast.error("Sign in again to sync remaining offline check-ins")
	return synced + failed.length
}

export async function savedOfflineEvents(): Promise<OfflineSavedEvent[]> {
	try {
		const cache = await caches.open(DATA_CACHE)
		const keys = await cache.keys()
		const events: OfflineSavedEvent[] = []
		for (const request of keys) {
			const hit = await cache.match(request)
			if (!hit) continue
			const cached = (await hit.json()) as Roster
			if (!matchesUser(cached)) continue
			const path = new URL(request.url).pathname
			const name = cached.event || decodeURIComponent(path.split("/").pop() ?? "")
			if (!name) continue
			events.push({
				name,
				title: cached.meta?.title || name,
				start_date: cached.meta?.start_date ?? null,
				start_time: cached.meta?.start_time ?? null,
				end_date: cached.meta?.end_date ?? null,
				end_time: cached.meta?.end_time ?? null,
			})
		}
		return events
	} catch {
		return []
	}
}

export async function clearCheckInCache() {
	roster.value = null
	try {
		await caches?.delete(DATA_CACHE)
	} catch {
		// Ignore when Cache Storage is unavailable.
	}
}

/**
 * The check-in page's offline mode. Online, it keeps a copy of the whole guest list on the
 * device; offline, the page lists, scans and checks guests in from that copy, and the
 * check-ins sync when the connection is back. The server stays the source of truth: a
 * check-in it refuses on sync is dropped and reported.
 */
export function useOfflineCheckIn(
	event: string,
	{ onSynced, onReconnect }: { onSynced: () => void; onReconnect?: () => void },
) {
	rosterEvent = event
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
			if (rosterEvent !== event) return
			const { guests: _, ...rest } = meta
			roster.value = {
				event,
				user: session.user,
				meta: rest,
				guests: applyQueuedCheckIns(guests, queue.value, event, siteNow()),
				saved_at: dayjs().format(),
			}
			saveRoster()
		} catch {
			// Kept from the last download; the next page load tries again.
		} finally {
			downloading.value = false
		}
	}

	const syncThenRefresh = async () => {
		const count = await sync()
		if (count) onSynced()
		return count
	}

	onMounted(() =>
		loadRoster(event).then(() => {
			if (online.value) return syncThenRefresh()
		}),
	)
	watch(online, (now) => {
		if (!now) return
		syncThenRefresh().then((count) => {
			if (!count) onReconnect?.()
		})
	})

	return {
		online,
		offline,
		roster,
		rosterReady,
		download,
		syncing,
		sync: syncThenRefresh,
		pending: computed(() => queue.value.filter((item) => item.event === event).length),
		guests: (options: Parameters<typeof offlineGuests>[1]) =>
			offlineGuests(roster.value?.guests ?? [], options),
	}
}
