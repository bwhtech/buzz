import { type APIRequestContext, expect, test } from "@playwright/test"

import {
	callMethod,
	createDoc,
	deleteDoc,
	ensureTestTeam,
	getDoc,
	updateDoc,
} from "../helpers/frappe"

test.describe("Who's going", () => {
	let eventId: string
	let route: string
	let ticketType: string
	const tickets: string[] = []

	test.beforeEach(async ({ request }) => {
		const team = await ensureTestTeam(request)
		const event = await callMethod<{ name: string }>(request, "buzz.api.events.create_event", {
			event: {
				team,
				title: `Guest List Event ${Date.now()}`,
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
			},
		})
		eventId = String(event.name)
		route = (
			await updateDoc<{ route: string }>(request, "Buzz Event", eventId, { is_published: 1 })
		).route
		const type = await createDoc<{ name: string }>(request, "Event Ticket Type", {
			event: eventId,
			title: "Guest List",
		})
		ticketType = String(type.name)
		for (const firstName of ["Zephyrine", "Barnaby", "Cosima", "Leopold"]) {
			await book(request, firstName)
		}
	})

	async function book(request: APIRequestContext, first_name: string) {
		const ticket = await createDoc<{ name: string }>(request, "Event Ticket", {
			event: eventId,
			ticket_type: ticketType,
			first_name,
			last_name: "Quillfeather",
			attendee_email: `${first_name.toLowerCase()}-${Date.now()}@guests.test`,
			docstatus: 1,
		})
		tickets.push(String(ticket.name))
	}

	test.afterEach(async ({ request }) => {
		for (const ticket of tickets.splice(0)) {
			await updateDoc(request, "Event Ticket", ticket, { docstatus: 2 }).catch(() => {})
			await deleteDoc(request, "Event Ticket", ticket).catch(() => {})
		}
		// The event's delete is refused while a ticket type still links to it
		await deleteDoc(request, "Event Ticket Type", ticketType).catch(() => {})
		await deleteDoc(request, "Buzz Event", eventId).catch(() => {})
	})

	test("shows visitors a count and no names, from five guests and only while it is on", async ({
		page,
		browser,
		request,
	}) => {
		const visitor = await browser.newContext({ storageState: { cookies: [], origins: [] } })
		const eventPage = await visitor.newPage()
		const going = eventPage.getByRole("complementary").getByText("5 going", { exact: true })

		await page.goto(`/b/manage/events/${eventId}/details`)
		const toggle = page.getByRole("switch", { name: "Show who's going" })
		await expect(toggle).not.toBeChecked({ timeout: 15000 })
		await toggle.click()
		// The preview reads the saved event back, so the save has landed once it shows
		await expect(page.getByText("4 going. Hidden below 5 guests.")).toBeVisible()

		await eventPage.goto(`/events/${route}`)
		await expect(eventPage.getByRole("heading", { name: "About" })).toBeVisible()
		await expect(going).toHaveCount(0)

		await book(request, "Marguerite")
		await eventPage.reload()
		await expect(going).toBeVisible()
		const html = await eventPage.content()
		const names = ["Zephyrine", "Barnaby", "Cosima", "Leopold", "Marguerite", "Quillfeather"]
		for (const secret of [...names, "@guests.test"]) {
			expect(html).not.toContain(secret)
		}

		await toggle.click()
		// The switch flips before the save lands, so wait for the stored value before reloading
		await expect
			.poll(async () => (await getDoc(page.request, "Buzz Event", eventId)).show_guest_count)
			.toBe(0)
		await page.reload()
		await expect(toggle).not.toBeChecked({ timeout: 15000 })
		await eventPage.reload()
		await expect(eventPage.getByRole("heading", { name: "About" })).toBeVisible()
		await expect(going).toHaveCount(0)

		await visitor.close()
	})
})
