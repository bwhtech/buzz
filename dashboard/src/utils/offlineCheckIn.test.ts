import assert from "node:assert/strict"
import { test } from "node:test"

import type { EventGuest } from "../types.ts"
import { checkInError, offlineGuests, withArrival } from "./offlineCheckIn.ts"

const guest = (name: string, mainAt: string | null = null, vipAllowed = false): EventGuest => ({
	name,
	attendee_name: `Guest ${name}`,
	attendee_email: `${name.toLowerCase()}@example.com`,
	ticket_type: "General",
	registered_at: null,
	add_ons: [],
	zones: [
		{ name: "main", title: "Main", allowed: true, checked_in_at: mainAt },
		{ name: "vip", title: "VIP", allowed: vipAllowed, checked_in_at: null },
	],
	booking: null,
	answers: [],
})

test("checkInError refuses a zone the ticket does not allow or has entered", () => {
	assert.equal(checkInError(guest("A"), ""), null)
	assert.equal(checkInError(guest("A"), "vip"), "This ticket does not allow entry to VIP")
	assert.equal(checkInError(guest("A", "2026-12-08 10:00"), "main"), "Already checked in to Main")
	assert.equal(checkInError(guest("A"), "gone"), "This ticket does not allow entry to this zone")
})

test("withArrival sets only the zone checked into, the default when none is named", () => {
	const zones = withArrival(guest("A"), "", "2026-12-08 10:00")
	assert.equal(zones[0].checked_in_at, "2026-12-08 10:00")
	assert.equal(zones[1].checked_in_at, null)
})

test("offlineGuests filters by search, arrival and zone", () => {
	const rows = [guest("A", "2026-12-08 10:00"), guest("B"), guest("C", null, true)]
	const names = (options: Parameters<typeof offlineGuests>[1]) =>
		offlineGuests(rows, options).map((row) => row.name)

	assert.deepEqual(names({ search: "", checkedIn: "all", zone: "" }), ["A", "B", "C"])
	assert.deepEqual(names({ search: "b@", checkedIn: "all", zone: "" }), ["B"])
	assert.deepEqual(names({ search: "", checkedIn: "1", zone: "" }), ["A"])
	assert.deepEqual(names({ search: "", checkedIn: "0", zone: "" }), ["B", "C"])
	assert.deepEqual(names({ search: "", checkedIn: "all", zone: "vip" }), ["C"])
})
