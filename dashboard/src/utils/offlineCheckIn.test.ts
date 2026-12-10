import assert from "node:assert/strict"
import { test } from "node:test"

import type { EventGuest } from "../types.ts"
import {
	applyQueuedCheckIns,
	checkInError,
	isLive,
	isNetworkError,
	isRetryableSyncError,
	offlineGuests,
	resolveZone,
	sameZone,
	withArrival,
} from "./offlineCheckIn.ts"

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

test("resolveZone and sameZone equate empty default zone with the explicit default zone", () => {
	const row = guest("A")
	assert.equal(resolveZone(row, ""), "main")
	assert.equal(resolveZone(row, "vip"), "vip")
	assert.equal(sameZone(row, "", "main"), true)
	assert.equal(sameZone(row, "main", "vip"), false)
})

test("applyQueuedCheckIns overlays pending arrivals without overwriting server timestamps", () => {
	const rows = [guest("A", "2026-12-08 09:00"), guest("B"), guest("C", null, true)]
	const queue = [
		{ event: "EVT-1", ticket: "A", zone: "main", name: "Guest A", at: "2026-12-08 10:00" },
		{ event: "EVT-1", ticket: "B", zone: "", name: "Guest B", at: "2026-12-08 10:05" },
		{ event: "EVT-1", ticket: "C", zone: "vip", name: "Guest C" },
		{ event: "EVT-2", ticket: "C", zone: "", name: "Guest C", at: "2026-12-08 10:10" },
	]
	const merged = applyQueuedCheckIns(rows, queue, "EVT-1", "2026-12-08 10:15")
	assert.equal(merged[0].zones[0].checked_in_at, "2026-12-08 09:00")
	assert.equal(merged[1].zones[0].checked_in_at, "2026-12-08 10:05")
	assert.equal(merged[2].zones[0].checked_in_at, null)
	assert.equal(merged[2].zones[1].checked_in_at, "2026-12-08 10:15")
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

test("isNetworkError and isRetryableSyncError distinguish transient failures from refusals", () => {
	assert.equal(isNetworkError(new TypeError("Load failed")), true)
	assert.equal(isNetworkError(new Error("Failed to fetch")), true)
	assert.equal(isNetworkError({ status: 409 }), false)

	for (const transient of [
		new TypeError("Failed to fetch"),
		{ status: 500 },
		{ status: 502 },
		{ status: 503 },
		{ status: 429 },
		{ status: 408 },
		{ status: 401 },
		{ status: 403, exc_type: "CSRFTokenError" },
	]) {
		assert.equal(isRetryableSyncError(transient), true)
	}

	for (const permanent of [
		{ status: 404, exc_type: "TicketNotFound" },
		{ status: 409, exc_type: "AlreadyCheckedIn" },
		{ status: 417, exc_type: "ValidationError" },
		{ status: 403, exc_type: "PermissionError" },
	]) {
		assert.equal(isRetryableSyncError(permanent), false)
	}
})

const eventTimes = (
	start_date: string | null,
	end_date: string | null,
	start_time: string | null = null,
	end_time: string | null = null,
) => ({ start_date, end_date, start_time, end_time })

test("an event is live from its start to its end, by the device's clock", () => {
	const now = new Date(2026, 11, 10, 14, 0, 0)
	assert.equal(isLive(eventTimes("2026-12-10", null), now), true)
	assert.equal(isLive(eventTimes("2026-12-09", "2026-12-11"), now), true)
	assert.equal(isLive(eventTimes("2026-12-10", null, "09:00:00", "13:59:59"), now), false)
	assert.equal(isLive(eventTimes("2026-12-10", null, "14:30:00"), now), false)
	assert.equal(isLive(eventTimes("2026-12-10", null, "9:00:00"), now), true)
	assert.equal(isLive(eventTimes(null, null), now), false)
})
