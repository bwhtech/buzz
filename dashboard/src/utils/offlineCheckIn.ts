import type { EventGuest, ZoneStatus } from "../types.ts"

/** A check-in made without a connection, waiting to reach the server. */
export interface QueuedCheckIn {
	event: string
	ticket: string
	// Empty is the event's default zone, as the API reads it.
	zone: string
	name: string
	at?: string
}

/** The guest's status at a zone; no zone is the default zone, which the server lists first. */
export const zoneOf = (guest: EventGuest, zone: string): ZoneStatus | undefined =>
	zone ? guest.zones.find((row) => row.name === zone) : guest.zones[0]

/** The concrete zone name on the guest's ticket, resolving empty to the default zone. */
export const resolveZone = (guest: EventGuest, zone: string): string =>
	zoneOf(guest, zone)?.name ?? zone

/** Whether two zone parameters refer to the same zone on this guest's ticket. */
export const sameZone = (guest: EventGuest, a: string, b: string): boolean =>
	resolveZone(guest, a) === resolveZone(guest, b)

/** Why this guest cannot check in at the zone, from what the device last downloaded. */
export function checkInError(guest: EventGuest, zone: string): string | null {
	const status = zoneOf(guest, zone)
	if (!status?.allowed) return `This ticket does not allow entry to ${status?.title ?? "this zone"}`
	if (status.checked_in_at) return `Already checked in to ${status.title}`
	return null
}

/** The guest's zones with one arrival set or cleared. */
export const withArrival = (guest: EventGuest, zone: string, at: string | null): ZoneStatus[] => {
	const target = zoneOf(guest, zone)
	return guest.zones.map((row) => (row === target ? { ...row, checked_in_at: at } : row))
}

/** Overlay pending queued check-ins for an event onto a roster without clobbering server times. */
export function applyQueuedCheckIns(
	guests: EventGuest[],
	queue: QueuedCheckIn[],
	event: string,
	fallbackAt: string,
): EventGuest[] {
	const pending = queue.filter((item) => item.event === event)
	if (!pending.length) return guests
	return guests.map((guest) => {
		const queued = pending.filter((item) => item.ticket === guest.name)
		if (!queued.length) return guest
		let zones = guest.zones
		for (const item of queued) {
			const current = zoneOf({ ...guest, zones }, item.zone)
			if (current && !current.checked_in_at) {
				zones = withArrival({ ...guest, zones }, item.zone, item.at ?? fallbackAt)
			}
		}
		return { ...guest, zones }
	})
}

export function matchesGuest(guest: EventGuest, query: string): boolean {
	const needle = query.trim().toLowerCase()
	if (!needle) return true
	return [guest.attendee_name, guest.attendee_email, guest.name].some((field) =>
		field?.toLowerCase().includes(needle),
	)
}

/** The guest list as the check-in page shows it, filtered on the device. */
export function offlineGuests(
	guests: EventGuest[],
	{ search, checkedIn, zone }: { search: string; checkedIn: string; zone: string },
): EventGuest[] {
	return guests
		.filter((guest) => !zone || zoneOf(guest, zone)?.allowed)
		.map((guest) => ({ ...guest, checked_in_at: zoneOf(guest, zone)?.checked_in_at ?? null }))
		.filter(
			(guest) =>
				matchesGuest(guest, search) &&
				(checkedIn === "1" ? !!guest.checked_in_at : checkedIn !== "0" || !guest.checked_in_at),
		)
}

/** A network failure, as opposed to the server answering with an error. */
export const isNetworkError = (error: unknown): boolean =>
	error instanceof TypeError || (error as Error)?.message === "Failed to fetch"

/** Whether a failed sync request should remain queued and pause sync rather than be dropped. */
export function isRetryableSyncError(error: unknown): boolean {
	if (isNetworkError(error)) return true
	const { status, exc_type } = (error ?? {}) as { status?: number; exc_type?: string }
	if (exc_type === "CSRFTokenError") return true
	if (typeof status !== "number") return false
	return status >= 500 || status === 401 || status === 408 || status === 429
}

interface EventTimes {
	start_date: string | null
	start_time: string | null
	end_date: string | null
	end_time: string | null
}

/** Live by this device's clock, for events read from the offline cache: online, the server says. */
export function isLive(event: EventTimes, now = new Date()): boolean {
	if (!event.start_date) return false
	// Swedish dates read "2026-12-10 14:00:00", so they compare as strings.
	const current = now.toLocaleString("sv-SE")
	// The API sends a time as Python prints a timedelta: "9:30:00".
	const start = `${event.start_date} ${(event.start_time || "00:00:00").padStart(8, "0")}`
	const end = `${event.end_date || event.start_date} ${(event.end_time || "23:59:59").padStart(8, "0")}`
	return start <= current && current <= end
}
