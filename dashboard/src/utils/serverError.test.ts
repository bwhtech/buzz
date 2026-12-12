import assert from "node:assert/strict"
import { test } from "node:test"

import { serverErrorMessage } from "./serverError.ts"

test("serverErrorMessage strips the type prefix from FrappeResponseError", () => {
	assert.equal(
		serverErrorMessage({ type: "ValidationError", message: "ValidationError: Coupon expired" }),
		"Coupon expired",
	)
	assert.equal(serverErrorMessage({ message: "Network error" }), "Network error")
})

test("serverErrorMessage prefers the human message from FrappeResourceError messages", () => {
	assert.equal(
		serverErrorMessage({
			exc_type: "AlreadyCheckedIn",
			message: "/api/method/buzz.api.checkin.checkin_ticket AlreadyCheckedIn",
			messages: ["This ticket was already checked in at Main Entrance, on 10-12-2026 at 10:00 AM."],
		}),
		"This ticket was already checked in at Main Entrance, on 10-12-2026 at 10:00 AM.",
	)
	assert.equal(
		serverErrorMessage({
			message: "/api/method/x Internal Server Error",
			messages: ["", "  "],
		}),
		"/api/method/x Internal Server Error",
	)
})

test("serverErrorMessage skips entries in messages that are not text", () => {
	const error = { message: "x", messages: [null, 5, "Ticket not found"] as unknown as string[] }
	assert.equal(serverErrorMessage(error), "Ticket not found")
	assert.equal(serverErrorMessage(null), "")
})
