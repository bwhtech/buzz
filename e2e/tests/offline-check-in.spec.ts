import { type APIRequestContext, expect, test } from "@playwright/test"

import { CHECK_IN_EVENT_ROUTE, FRONTDESK_STATE_PATH } from "../data/check-in"
import { createDoc, getList, newApiContext } from "../helpers"
import { CheckInPage } from "../pages"

interface NamedDoc {
	name: string
}

// The front desk keeps checking guests in when the venue Wi-Fi drops: the page works from the
// guest list saved on the device, queues each check-in, and sends the queue on reconnect.
test.use({ storageState: FRONTDESK_STATE_PATH })

test("a check-in made offline reaches the server on reconnect", async ({
	page,
	context,
	baseURL,
}) => {
	const admin: APIRequestContext = await newApiContext(baseURL!)
	const attendee = `Wifi Drop Guest ${Date.now()}`
	const [{ name: event }] = await getList<NamedDoc>(admin, "Buzz Event", {
		filters: { route: ["=", CHECK_IN_EVENT_ROUTE] },
	})
	const [{ name: ticketType }] = await getList<NamedDoc>(admin, "Event Ticket Type", {
		filters: { event: ["=", event] },
	})
	const { name: ticket } = await createDoc<NamedDoc>(admin, "Event Ticket", {
		event,
		ticket_type: ticketType,
		attendee_name: attendee,
		attendee_email: "offline-guest@buzz.test",
		docstatus: 1,
	})
	const checkIns = () =>
		getList<NamedDoc>(admin, "Event Check In", { filters: { ticket: ["=", ticket] } })

	const checkInPage = new CheckInPage(page)
	await checkInPage.goto(event)
	await expect(page.getByText(attendee)).toBeVisible({ timeout: 15000 })
	// The device copy is written just after the list loads; going offline earlier finds none.
	await expect
		.poll(() =>
			page.evaluate(async (key) => !!(await caches.match(key)), `/b/check-in/offline/${event}`),
		)
		.toBe(true)
	await checkInPage.expectScannerVisible()

	await context.setOffline(true)
	await expect(page.getByText("Offline", { exact: true })).toBeVisible()
	await checkInPage.submitTicketId(ticket)
	await checkInPage.expectTicketModal(attendee)
	await page.getByRole("button", { name: "Check in", exact: true }).click()

	await expect(page.getByText("Offline · 1 to send")).toBeVisible()
	expect(await checkIns()).toHaveLength(0)

	await context.setOffline(false)
	await expect.poll(async () => (await checkIns()).length, { timeout: 15000 }).toBe(1)
	await expect(page.getByText(/to send/)).toBeHidden()

	await admin.dispose()
})
