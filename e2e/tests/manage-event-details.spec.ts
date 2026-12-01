import { type APIRequestContext, expect, test } from "@playwright/test"

import {
	callMethod,
	createDoc,
	deleteDoc,
	ensureTestTeam,
	getDoc,
	updateDoc,
} from "../helpers/frappe"

// The details form holds edits in memory, so moving between sections used to drop them.
// They are kept in localStorage now; this block seeds its own event rather than leaving
// the shared one dirty for the specs above.
test.describe("Talk links", () => {
	const NOTES = Array.from({ length: 12 }, (_, index) => `Review note ${index + 1}`)

	let eventId: string
	let proposal: string
	let notes: string[]

	test.beforeEach(async ({ request }) => {
		const team = await ensureTestTeam(request)
		const event = await callMethod<{ name: string }>(request, "buzz.api.events.create_event", {
			event: {
				team,
				title: `Talk Links Event ${Date.now()}`,
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
			},
		})
		eventId = String(event.name)
		const doc = await createDoc<{ name: string }>(request, "Talk Proposal", {
			event: eventId,
			title: "Linked Talk",
			speakers: [{ first_name: "Ada", email: "ada@example.com" }],
		})
		proposal = doc.name
		notes = []
		for (const note of NOTES) {
			notes.push(
				await callMethod<string>(request, "buzz.api.comments.add_comment", {
					reference_doctype: "Talk Proposal",
					reference_name: proposal,
					content: `<p>${note}</p>`,
				}),
			)
		}
	})

	test("scrolls to and highlights the linked note", async ({ page }) => {
		await page.goto(
			`/b/manage/events/${eventId}/talks?proposal=${proposal}&activity=${notes.at(-1)}`,
		)

		const entry = page.locator(`[data-entry="${notes.at(-1)}"]`)
		await expect(entry).toHaveAttribute("data-highlighted")
		await expect(entry).toBeInViewport()
		await expect(page).toHaveURL(new RegExp(`/events/${eventId}/talks$`))
	})
})

test.describe("Unsaved details", () => {
	let eventId: string

	test.beforeEach(async ({ page, request }) => {
		const team = await ensureTestTeam(request)
		const event = await callMethod<{ name: string }>(request, "buzz.api.events.create_event", {
			event: {
				team,
				title: `Draft Event ${Date.now()}`,
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
			},
		})
		eventId = String(event.name)
		await page.goto(`/b/manage/events/${eventId}/details`)
	})

	// Each run seeds its own event, so each run takes it away again rather than leaving a
	// trail of them on the shared site.
	test.afterEach(async ({ request }) => {
		await deleteDoc(request, "Buzz Event", eventId).catch(() => {})
	})

	test("keeps edits through a trip to another section, and drops them on discard", async ({
		page,
	}) => {
		const description = page.getByRole("textbox", { name: "Short description" })
		await expect(description).toBeVisible({ timeout: 15000 })

		const text = `Typed but not saved ${Date.now()}`
		await description.fill(text)
		// Save showing is the form registering the edit, so the trip below starts dirty.
		await expect(page.getByRole("button", { name: "Save" })).toBeVisible()

		await page.getByRole("link", { name: "Guests" }).click()
		await expect(page).toHaveURL(new RegExp(`/b/manage/events/${eventId}/guests$`))
		await page.getByRole("link", { name: "Details" }).click()

		await expect(description).toHaveValue(text, { timeout: 15000 })
		await expect(page.getByText("Restored your unsaved changes")).toBeVisible()
		await expect(page.getByRole("button", { name: "Save" })).toBeVisible()

		// Discard is the deliberate way out, and it has to take the stored draft with it.
		await page.getByRole("button", { name: "Discard" }).click()
		await expect(description).toHaveValue("")

		await page.getByRole("link", { name: "Guests" }).click()
		await expect(page).toHaveURL(new RegExp(`/b/manage/events/${eventId}/guests$`))
		await page.getByRole("link", { name: "Details" }).click()

		await expect(description).toHaveValue("", { timeout: 15000 })
		await expect(page.getByRole("button", { name: "Save" })).toHaveCount(0)
	})

	// Leaving the site warns first, and taking that exit means the edits go with it —
	// otherwise the reload would hand back the text the warning offered to save.
	test("warns on reload, and drops the draft once the warning is accepted", async ({ page }) => {
		const description = page.getByRole("textbox", { name: "Short description" })
		await expect(description).toBeVisible({ timeout: 15000 })

		await description.fill(`Typed then reloaded ${Date.now()}`)
		await expect(page.getByRole("button", { name: "Save" })).toBeVisible()

		let warned = false
		page.on("dialog", (dialog) => {
			warned = dialog.type() === "beforeunload"
			return dialog.accept()
		})
		await page.reload()

		expect(warned).toBe(true)
		await expect(description).toHaveValue("", { timeout: 15000 })
		await expect(page.getByRole("button", { name: "Save" })).toHaveCount(0)
		await expect(page.getByText("Restored your unsaved changes")).toHaveCount(0)
	})

	test("drops the draft once the edits are saved", async ({ page }) => {
		const description = page.getByRole("textbox", { name: "Short description" })
		await expect(description).toBeVisible({ timeout: 15000 })

		const text = `Saved after a detour ${Date.now()}`
		await description.fill(text)
		await page.getByRole("button", { name: "Save" }).click()
		await expect(page.getByText("Event saved")).toBeVisible()

		await page.getByRole("link", { name: "Guests" }).click()
		await expect(page).toHaveURL(new RegExp(`/b/manage/events/${eventId}/guests$`))
		await page.getByRole("link", { name: "Details" }).click()

		// The value is the event's own now, so it arrives without a draft behind it.
		await expect(description).toHaveValue(text, { timeout: 15000 })
		await expect(page.getByText("Restored your unsaved changes")).toHaveCount(0)
		await expect(page.getByRole("button", { name: "Save" })).toHaveCount(0)
	})
})

type EventLinks = { route: string; external_links: { icon: string; label: string; url: string }[] }

test.describe("Event links", () => {
	let eventId: string

	test.beforeEach(async ({ page, request }) => {
		const team = await ensureTestTeam(request)
		const event = await callMethod<{ name: string }>(request, "buzz.api.events.create_event", {
			event: {
				team,
				title: `Links Event ${Date.now()}`,
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
			},
		})
		eventId = String(event.name)
		await updateDoc(request, "Buzz Event", eventId, { is_published: 1 })
		await page.goto(`/b/manage/events/${eventId}/details`)
	})

	test.afterEach(async ({ request }) => {
		await deleteDoc(request, "Buzz Event", eventId).catch(() => {})
	})

	test("adds a link that the event page then shows", async ({ page, request }) => {
		const links = page
			.locator("section")
			.filter({ has: page.getByRole("heading", { name: "Links" }) })
		await links.getByRole("button", { name: "Add", exact: true }).click({ timeout: 15000 })

		const dialog = page.getByRole("dialog")
		await dialog.getByRole("textbox", { name: "URL" }).fill("t.me/buzz-e2e")
		await dialog.getByRole("textbox", { name: "Label" }).fill("Community chat")
		await dialog.getByRole("button", { name: "Community", exact: true }).click()
		await dialog.getByRole("button", { name: "Add", exact: true }).click()
		await expect(dialog).toBeHidden()

		await page.getByRole("button", { name: "Save" }).click()
		await expect(page.getByText("Event saved")).toBeVisible()

		const saved = await getDoc<EventLinks>(request, "Buzz Event", eventId)
		expect(saved.external_links).toMatchObject([
			{ icon: "message-circle", label: "Community chat", url: "https://t.me/buzz-e2e" },
		])

		await page.goto(`/events/${saved.route}`)
		const link = page.locator(".event-aside").getByRole("link", { name: "Community chat" })
		await expect(link).toHaveAttribute("href", "https://t.me/buzz-e2e")
	})

	test("refuses an address that is not a web address", async ({ page }) => {
		const links = page
			.locator("section")
			.filter({ has: page.getByRole("heading", { name: "Links" }) })
		await links.getByRole("button", { name: "Add", exact: true }).click({ timeout: 15000 })

		const dialog = page.getByRole("dialog")
		await dialog.getByRole("textbox", { name: "URL" }).fill("not a link")
		await dialog.getByRole("button", { name: "Add", exact: true }).click()

		await expect(dialog.getByText("That doesn't look like a web address.")).toBeVisible()
		await expect(dialog.getByText("Give the link a name attendees will recognise.")).toBeVisible()
	})
})

test.describe("Taxes", () => {
	const TAX_DETAILS = {
		legal_name: "Acme Events Pvt Ltd",
		tax_id: "29ABCDE1234F1Z5",
		billing_address: "12 MG Road, Bengaluru",
	}
	let eventId: string

	test.beforeEach(async ({ page, request }) => {
		const team = await ensureTestTeam(request)
		const event = await callMethod<{ name: string }>(request, "buzz.api.events.create_event", {
			event: {
				team,
				title: `Tax Settings Event ${Date.now()}`,
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
			},
		})
		eventId = String(event.name)
		await page.goto(`/b/manage/events/${eventId}/payments`)
	})

	async function addTeamTaxDetails(request: APIRequestContext) {
		await callMethod(request, "buzz.api.events.update_team_tax_details", {
			event: eventId,
			...TAX_DETAILS,
		})
	}

	test("asks for team tax details before tax can be turned on", async ({ page, request }) => {
		// A tax ID cannot be removed once set, so this runs on a team that never had one.
		const team = await createDoc<{ name: string }>(request, "Buzz Team", {
			team_name: `Untaxed Team ${Date.now()}`,
		})
		const event = await callMethod<{ name: string }>(request, "buzz.api.events.create_event", {
			event: {
				team: team.name,
				title: `Untaxed Event ${Date.now()}`,
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
			},
		})
		await page.goto(`/b/manage/events/${event.name}/payments`)

		const alert = page.getByText("Tax details required")
		await expect(alert).toBeVisible({ timeout: 15000 })
		await expect(page.getByRole("switch", { name: "Charge tax on tickets" })).toBeDisabled()

		await page.getByRole("button", { name: "Add tax details" }).click()
		const dialog = page.getByRole("dialog")
		await dialog.getByLabel("Tax ID").fill(TAX_DETAILS.tax_id)
		await dialog.getByRole("button", { name: "Save tax details" }).click()
		// The browser holds the submit on the first empty required field.
		const legalName = dialog.getByLabel("Legal name")
		expect(await legalName.evaluate((input: HTMLInputElement) => input.validity.valueMissing)).toBe(
			true,
		)
		await expect(dialog).toBeVisible()

		await dialog.getByLabel("Legal name").fill(TAX_DETAILS.legal_name)
		await dialog.getByLabel("Billing address").fill(TAX_DETAILS.billing_address)
		await dialog.getByRole("button", { name: "Save tax details" }).click()

		await expect(alert).toBeHidden()
		await expect(page.getByText(`Invoiced as ${TAX_DETAILS.legal_name}`)).toBeVisible()
		await expect(page.getByRole("switch", { name: "Charge tax on tickets" })).toBeEnabled()
	})

	test("turns tax on with the organiser paying", async ({ page, request }) => {
		await addTeamTaxDetails(request)
		await page.reload()
		const rate = page.getByLabel("Tax rate")
		await expect(rate).toBeDisabled({ timeout: 15000 })

		await page.getByRole("switch", { name: "Charge tax on tickets" }).click()
		await page.getByText("Organiser", { exact: true }).click()
		await rate.fill("12")
		await page.getByRole("button", { name: "Save" }).click()

		await expect(page.getByRole("button", { name: "Save" })).toBeHidden()
		const event = await getDoc<Record<string, number>>(request, "Buzz Event", eventId)
		expect(event.apply_tax).toBe(1)
		expect(event.tax_inclusive).toBe(1)
		expect(event.tax_percentage).toBe(12)
	})

	test("refuses a tax rate above 100", async ({ page, request }) => {
		await addTeamTaxDetails(request)
		await page.reload()
		await page.getByRole("switch", { name: "Charge tax on tickets" }).click({ timeout: 15000 })
		await page.getByLabel("Tax rate").fill("150")
		await page.getByRole("button", { name: "Save" }).click()

		await expect(page.getByText("Tax rate must be between 0 and 100")).toBeVisible()
		const event = await getDoc<Record<string, number>>(request, "Buzz Event", eventId)
		expect(event.apply_tax).toBe(0)
	})

	test("asks before leaving with unsaved tax changes", async ({ page, request }) => {
		await addTeamTaxDetails(request)
		await page.reload()
		await page.getByRole("switch", { name: "Charge tax on tickets" }).click({ timeout: 15000 })

		page.once("dialog", (dialog) => dialog.dismiss())
		await page.getByRole("link", { name: "Guests" }).click()
		await expect(page).toHaveURL(new RegExp(`/b/manage/events/${eventId}/payments$`))

		page.once("dialog", (dialog) => dialog.accept())
		await page.getByRole("link", { name: "Guests" }).click()
		await expect(page).toHaveURL(new RegExp(`/b/manage/events/${eventId}/guests$`))
	})
})
