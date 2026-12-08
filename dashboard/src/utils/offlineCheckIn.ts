import type { EventGuest, ZoneStatus } from "../types.ts"

/** A check-in made without a connection, waiting to reach the server. */
export interface QueuedCheckIn {
	event: string
	ticket: string
	// Empty is the event's default zone, as the API reads it.
	zone: string
	name: string
}

/** The guest's status at a zone; no zone is the default zone, which the server lists first. */
export const zoneOf = (guest: EventGuest, zone: string): ZoneStatus | undefined =>
	zone ? guest.zones.find((row) => row.name === zone) : guest.zones[0]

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
export const isNetworkError = (error: unknown) =>
	error instanceof TypeError || (error as Error)?.message === "Failed to fetch"
