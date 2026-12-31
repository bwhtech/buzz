import { APIRequestContext, expect, test } from "@playwright/test"

import {
	CHECK_IN_ATTENDEE_EMAIL,
	CHECK_IN_ATTENDEE_NAME,
	CHECK_IN_EVENT_ROUTE,
	NO_ROLE_STATE_PATH,
} from "../data/check-in"
import { createDoc, getList, newApiContext } from "../helpers"
import { CheckInPage } from "../pages"

interface NamedDoc {
	name: string
}

let admin: APIRequestContext
let eventName: string
let ticketType: string
let ticketId: string

// A fresh ticket per test: checking one in is not undoable within a run, so sharing would
// leave a retry scanning an already-used ticket.
async function createTicket(): Promise<string> {
	const ticket = await createDoc<NamedDoc>(admin, "Event Ticket", {
		event: eventName,
		ticket_type: ticketType,
		attendee_name: CHECK_IN_ATTENDEE_NAME,
		attendee_email: CHECK_IN_ATTENDEE_EMAIL,
	})
	return ticket.name
}

test.beforeAll(async ({ baseURL }) => {
	admin = await newApiContext(baseURL!)

	const events = await getList<NamedDoc>(admin, "Buzz Event", {
		filters: { route: ["=", CHECK_IN_EVENT_ROUTE] },
	})
	expect(events.length).toBeGreaterThan(0)
	eventName = events[0].name

	const ticketTypes = await getList<NamedDoc>(admin, "Event Ticket Type", {
		filters: { event: ["=", eventName] },
	})
	expect(ticketTypes.length).toBeGreaterThan(0)
	ticketType = ticketTypes[0].name
})

test.beforeEach(async () => {
	ticketId = await createTicket()
})

test.afterAll(async () => {
	await admin?.dispose()
})

test.describe("Check-in scanner", () => {
	test("a valid ticket opens the details modal", async ({ page }) => {
		const checkInPage = new CheckInPage(page)
		await checkInPage.goto(eventName)
		await checkInPage.expectScannerVisible()

		await checkInPage.submitTicketId(ticketId)

		await checkInPage.expectTicketModal(CHECK_IN_ATTENDEE_NAME)
	})

	test("a long add-on name reads in full on a phone", async ({ page }) => {
		// Add-on titles are unique per event, so a fixed one would fail every retry.
		const title = `Conference dinner, vegan and gluten-free, with airport shuttle ${Date.now()}`
		const addOn = await createDoc<NamedDoc>(admin, "Ticket Add-on", { event: eventName, title })
		const ticket = await createDoc<NamedDoc>(admin, "Event Ticket", {
			event: eventName,
			ticket_type: ticketType,
			attendee_name: CHECK_IN_ATTENDEE_NAME,
			attendee_email: CHECK_IN_ATTENDEE_EMAIL,
			add_ons: [{ add_on: addOn.name, value: "Yes", price: 0, currency: "INR" }],
		})

		await page.setViewportSize({ width: 390, height: 844 })
		const checkInPage = new CheckInPage(page)
		await checkInPage.goto(eventName)
		await checkInPage.expectScannerVisible()
		await checkInPage.submitTicketId(ticket.name)
		await checkInPage.expectTicketModal(CHECK_IN_ATTENDEE_NAME)

		await checkInPage.expectReadInFull(title)
	})

	test("an unknown ticket surfaces the server message", async ({ page }) => {
		const checkInPage = new CheckInPage(page)
		await checkInPage.goto(eventName)
		await checkInPage.expectScannerVisible()

		await checkInPage.submitTicketId("NOSUCHTICKET")

		await checkInPage.expectToast(/No ticket matches this code/i)
	})

	test("checking in records the visit", async ({ page }) => {
		const checkInPage = new CheckInPage(page)
		await checkInPage.goto(eventName)
		await checkInPage.expectScannerVisible()

		await checkInPage.submitTicketId(ticketId)
		await checkInPage.expectTicketModal(CHECK_IN_ATTENDEE_NAME)
		await checkInPage.confirmCheckIn()

		const checkIns = await getList<NamedDoc>(admin, "Event Check In", {
			filters: { ticket: ["=", ticketId] },
		})
		expect(checkIns.length).toBe(1)
	})

	test("a second scan the same day is refused", async ({ page }) => {
		const checkInPage = new CheckInPage(page)
		await checkInPage.goto(eventName)
		await checkInPage.expectScannerVisible()

		await checkInPage.submitTicketId(ticketId)
		await checkInPage.expectTicketModal(CHECK_IN_ATTENDEE_NAME)
		await checkInPage.confirmCheckIn()

		await checkInPage.submitTicketId(ticketId)

		await checkInPage.expectToast(/already checked in at/i)
	})
})

test.describe("Check-in access control", () => {
	test.use({ storageState: NO_ROLE_STATE_PATH })

	test("a user outside the event's team is refused", async ({ page }) => {
		const checkInPage = new CheckInPage(page)
		await checkInPage.goto(eventName)

		await checkInPage.expectAccessDenied()
	})
})
