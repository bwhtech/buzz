import { expect, type Page, test } from "@playwright/test"

import { callMethod, createDoc, ensureTestTeam, getDoc } from "../helpers/frappe"

// An event opens on its overview; the details section is the first sidebar link after it.
async function openDetails(page: Page) {
	await page.getByRole("link", { name: "Details", exact: true }).click()
	await expect(page).toHaveURL(/\/b\/manage\/events\/\d+\/details$/, { timeout: 15000 })
}

// Runs under the shared Administrator state, whose team hosts the event seeded by
// event.setup.ts — the one card guaranteed to carry a Manage button.
test.describe("Event workspace", () => {
	test.beforeEach(async ({ page }) => {
		await page.goto("/b/manage/events")
		await page.getByRole("link", { name: "Manage" }).first().click()
	})

	test("opens the event on its overview, with details one click away", async ({ page }) => {
		await expect(page).toHaveURL(/\/b\/manage\/events\/\d+\/overview$/, { timeout: 15000 })
		await expect(page.getByRole("heading", { name: "Finish setting up" })).toBeVisible({
			timeout: 15000,
		})

		await openDetails(page)
		// The details page opens on the event's own values, with the section after it
		// in the trail.
		await expect(page.getByRole("textbox", { name: "Event title" })).not.toHaveValue("", {
			timeout: 15000,
		})
		await expect(page.getByRole("banner").first()).toContainText("Details")
	})

	test("saves an edit, offering Save only once something changed", async ({ page }) => {
		await openDetails(page)
		const description = page.getByRole("textbox", { name: "Short description" })
		await expect(description).toBeVisible({ timeout: 15000 })

		const save = page.getByRole("button", { name: "Save" })
		await expect(save).toHaveCount(0)

		const text = `Edited at ${Date.now()}`
		await description.fill(text)
		await save.click()

		await expect(page.getByText("Event saved")).toBeVisible()
		await page.reload()
		await expect(description).toHaveValue(text, { timeout: 15000 })
	})

	test("shows the event's public address beside its name", async ({ page }) => {
		await openDetails(page)
		const field = page.getByRole("textbox", { name: "Event route" })
		await expect(field).toBeVisible({ timeout: 15000 })

		// The host is fixed text; only the part after the slash is editable.
		const route = await field.inputValue()
		expect(route).not.toBe("")

		const open = page.getByRole("link", { name: "Open event page" })
		await expect(open).toHaveAttribute("href", `/events/${route}`)
		await expect(page.getByRole("button", { name: "Copy" })).toBeVisible()
	})

	test("swaps the sidebar for the event's own destinations", async ({ page }) => {
		for (const label of ["Details", "Tickets", "Guests", "Talks"]) {
			await expect(page.getByRole("link", { name: label, exact: true })).toBeVisible({
				timeout: 15000,
			})
		}
		await expect(page.getByRole("button", { name: "Back to events" })).toBeVisible()
		await expect(page.getByRole("link", { name: "My Tickets" })).toHaveCount(0)
	})

	test("moves between sections", async ({ page }) => {
		await page.getByRole("link", { name: "Talks" }).click()

		await expect(page).toHaveURL(/\/b\/manage\/events\/\d+\/talks$/)
		// Exact heading: the sidebar link is named Talks, the empty state says "No talks yet".
		await expect(page.getByRole("heading", { name: "Talks", level: 2, exact: true })).toBeVisible({
			timeout: 15000,
		})
	})

	test("leaves the workspace through the back button", async ({ page }) => {
		await page.getByRole("button", { name: "Back to events" }).click()

		await expect(page).toHaveURL(/\/b\/manage\/events$/, { timeout: 15000 })
		await expect(page.getByRole("heading", { name: "Events", level: 1 })).toBeVisible()
	})
})

type EventLocation = { medium: string; venue: string | null; meeting_link: string | null }

// The shared event has no venue, and a switch has to have one to lose, so this block
// seeds its own.
test.describe("Switching an event's medium", () => {
	let eventId: string
	let venueName: string
	let venueId: string

	test.beforeEach(async ({ page, request }) => {
		const team = await ensureTestTeam(request)
		venueName = `E2E Venue ${Date.now()}`
		const venue = await createDoc<{ name: string }>(request, "Event Venue", {
			venue_name: venueName,
			address: "1 Test Street",
			team,
		})
		const event = await callMethod<{ name: string }>(request, "buzz.api.events.create_event", {
			event: {
				team,
				title: `Medium Event ${Date.now()}`,
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
				venue: venue.name,
			},
		})
		eventId = String(event.name)
		venueId = venue.name
		await page.goto(`/b/manage/events/${eventId}/details`)
	})

	test("converts to virtual with a meeting link, then back", async ({ page, request }) => {
		const link = "https://meet.example.com/e2e"
		await expect(page.getByText(venueName)).toBeVisible({ timeout: 15000 })

		await page.getByRole("button", { name: "Convert to a virtual event" }).click()
		const dialog = page.getByRole("dialog")
		await dialog.getByRole("textbox", { name: "Meeting link" }).fill(link)
		await dialog.getByRole("button", { name: "Convert", exact: true }).click()
		await expect(page.getByText("The event is now virtual")).toBeVisible()
		await expect(page.getByRole("textbox", { name: "Meeting link" })).toHaveValue(link)

		// The calendar invite and the booking page read the venue whatever the medium is,
		// so it has to be gone from the record, not just from the form.
		let saved = await getDoc<EventLocation>(request, "Buzz Event", eventId)
		expect(saved).toMatchObject({ medium: "Online", meeting_link: link })
		expect(saved.venue).toBeFalsy()

		// Back to in person only once a venue is picked and confirmed. Reloaded first, so the
		// page opens on a virtual event and the dialog has to load the venues itself.
		await page.reload()
		await page.getByRole("button", { name: "Convert to an in-person event" }).click()
		const locations = page.getByRole("dialog")
		await locations.getByPlaceholder("Search a venue or a place").fill(venueName)
		await locations.getByRole("button", { name: venueName }).click()
		await locations.getByRole("button", { name: "Use this location" }).click()
		await expect(page.getByText("The event is now in person")).toBeVisible()
		await expect(locations).toBeHidden()
		await expect(page.getByText(venueName)).toBeVisible()

		saved = await getDoc<EventLocation>(request, "Buzz Event", eventId)
		expect(saved).toMatchObject({ medium: "In Person", venue: venueId })
		expect(saved.meeting_link).toBeFalsy()
	})
})

// An event with no route yet has to claim one, so this block seeds its own rather than
// reusing the shared event, which already has one.
test.describe("Claiming a route", () => {
	let eventId: string

	test.beforeEach(async ({ page, request }) => {
		const team = await ensureTestTeam(request)
		// Through the app's own endpoint: it fills the category and host that a bare
		// insert would be missing.
		const event = await callMethod<{ name: string }>(request, "buzz.api.events.create_event", {
			event: {
				team,
				title: `Routeless Event ${Date.now()}`,
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
			},
		})
		eventId = String(event.name)
		await page.goto(`/b/manage/events/${eventId}/details`)
	})

	test("reports whether a typed route is free", async ({ page }) => {
		const field = page.getByRole("textbox", { name: "Event route" })
		await expect(field).toBeVisible({ timeout: 15000 })

		await field.fill(`free-route-${Date.now()}`)
		await expect(page.getByText("Available", { exact: true })).toBeVisible()

		// The shared event already answers to this one.
		await field.fill("test-event-e2e")
		await expect(page.getByText("Already exists", { exact: true })).toBeVisible()

		// Reserved so an event cannot shadow /b/account, and it reads the same as a claimed one.
		await field.fill("account")
		await expect(page.getByText("Already exists", { exact: true })).toBeVisible()
	})
})

// Nothing seeds a ticket against the shared event, so a guest list read off it is empty
// in CI. This block seeds the guests it asserts on.
test.describe("Guest list", () => {
	const TICKET_TYPE = "Guest List Ticket"
	const ADD_ON = "Guest List T-Shirt"
	const GUESTS = [
		{ name: "Ada Lovelace", email: "ada@example.com" },
		{ name: "Grace Hopper", email: "grace@example.com" },
	]
	const ANSWER = { label: "Dietary needs", value: "No peanuts" }

	let eventId: string
	let ticketNames: string[]

	test.beforeEach(async ({ page, request }) => {
		ticketNames = []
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

		const ticketType = await createDoc<{ name: string }>(request, "Event Ticket Type", {
			event: eventId,
			title: TICKET_TYPE,
			is_published: 1,
		})
		const addOn = await createDoc<{ name: string }>(request, "Ticket Add-on", {
			event: eventId,
			title: ADD_ON,
			user_selects_option: 1,
			options: ["Small", "Large"].join("\n"),
			price: 0,
			currency: "INR",
		})

		for (const [index, guest] of GUESTS.entries()) {
			const ticket = await createDoc<{ name: string }>(request, "Event Ticket", {
				event: eventId,
				ticket_type: ticketType.name,
				attendee_name: guest.name,
				attendee_email: guest.email,
				// Only the first guest holds one, so the badges belong to a row rather than
				// to every row alike.
				add_ons:
					index === 0 ? [{ add_on: addOn.name, value: "Large", price: 0, currency: "INR" }] : [],
				additional_fields:
					index === 0 ? [{ label: ANSWER.label, fieldname: "dietary", value: ANSWER.value }] : [],
			})
			// A draft ticket belongs to a booking still being paid for; only a submitted
			// one is somebody coming.
			await callMethod(request, "frappe.client.submit", { doc: ticket })
			ticketNames.push(ticket.name)
		}

		await page.goto(`/b/manage/events/${eventId}/details`)
	})

	test("lists the event's guests", async ({ page }) => {
		await page.getByRole("link", { name: "Guests" }).click()

		await expect(page).toHaveURL(new RegExp(`/b/manage/events/${eventId}/guests$`))
		await expect(page.getByRole("heading", { name: "Guest list" })).toBeVisible()
		const rows = page.getByRole("list").getByRole("listitem")
		await expect(rows).toHaveCount(GUESTS.length, { timeout: 15000 })

		// The count is the number of rows under it, not a separate claim.
		const registered = page.locator('[data-slot="chart-card"]', { hasText: "Registered" })
		const registrations = Number(await registered.getByText(/^\d+$/).first().textContent())
		expect(registrations).toBe(GUESTS.length)

		// Newest registration first, which is the reverse of the seeding above — so each
		// row is found by its guest rather than by a position the sort order decides. Both
		// the ticket type and the add-on are autonamed, so a docname here would read as a
		// bare number.
		const withAddOn = rows.filter({ hasText: GUESTS[0].email })
		await expect(withAddOn).toContainText(TICKET_TYPE)
		await expect(withAddOn).toContainText(ADD_ON)
		await expect(rows.filter({ hasText: GUESTS[1].email })).not.toContainText(ADD_ON)
	})

	test("keeps the registration state beside the tickets", async ({ page }) => {
		await page.getByRole("link", { name: "Tickets", exact: true }).click()

		await expect(page).toHaveURL(new RegExp(`/b/manage/events/${eventId}/tickets$`))
		// The registration state is the actions rail's own control, which reads the state
		// out and is how it gets changed.
		await expect(page.getByRole("button", { name: /Registration (Open|Closed)/ })).toBeVisible({
			timeout: 15000,
		})
	})

	test("opens a linked guest the filtered list leaves out", async ({ page }) => {
		await page.goto(`/b/manage/events/${eventId}/guests?q=Grace&guest=${ticketNames[0]}`)

		await expect(page.getByRole("dialog")).toContainText(GUESTS[0].email, { timeout: 15000 })
		// The param is read once and dropped; the search stays.
		await expect(page).toHaveURL(new RegExp(`/guests\\?q=Grace$`))
	})

	test("checks a guest in and out from the drawer", async ({ page }) => {
		await page.goto(`/b/manage/events/${eventId}/guests?guest=${ticketNames[0]}`)

		const drawer = page.getByRole("dialog")
		await expect(drawer.getByRole("heading", { name: GUESTS[0].name })).toBeVisible({
			timeout: 15000,
		})
		await expect(drawer.getByRole("button", { name: "Copy ticket ID" })).toBeVisible()
		await expect(drawer).toContainText(TICKET_TYPE)

		// Answers stay folded until asked for.
		const answers = drawer.getByRole("button", { name: /Registration answers/ })
		await expect(drawer.getByText(ANSWER.value)).toBeHidden()
		await answers.click()
		await expect(drawer.getByText(ANSWER.value)).toBeVisible()

		// Every event starts with the default zone, so the ticket has one to check in at.
		await drawer.getByRole("button", { name: "Check in at Main Entrance" }).click()
		const undo = drawer.getByRole("button", { name: "Undo check-in at Main Entrance" })
		await expect(undo).toHaveAttribute("aria-pressed", "true")
		await expect(drawer).toContainText("1 of 1")

		await undo.click()
		await expect(drawer.getByRole("button", { name: "Check in at Main Entrance" })).toBeVisible()
		await expect(drawer).toContainText("0 of 1")
	})

	test("narrows the guest list by search", async ({ page }) => {
		await page.goto(`/b/manage/events/${eventId}/guests`)

		const rows = page.getByRole("list").getByRole("listitem")
		await expect(rows).toHaveCount(GUESTS.length, { timeout: 15000 })

		const search = page.getByRole("textbox", { name: "Search by name or email" })
		await search.fill(GUESTS[1].email)
		await expect(rows).toHaveCount(1)
		await expect(rows.first()).toContainText(GUESTS[1].email)

		// By name as well as by email.
		await search.fill("Ada")
		await expect(rows).toHaveCount(1)
		await expect(rows.first()).toContainText(GUESTS[0].email)

		await search.fill("")
		await expect(rows).toHaveCount(GUESTS.length)
	})
})
