import { expect, test } from "@playwright/test"

import { deleteDoc, getDoc, getList } from "../helpers/frappe"

interface CreatedEvent {
	name: string
	title: string
	team: string
	route: string
}

test.describe("Create event", () => {
	let created: string | undefined

	test.afterEach(async ({ request }) => {
		if (created) await deleteDoc(request, "Buzz Event", created).catch(() => {})
	})

	test("creates an event that its team owns and the public can open", async ({ page, browser }) => {
		const title = `Created From The Dashboard ${Date.now()}`
		await page.goto("/b/manage/team/events/new")

		const create = page.getByRole("button", { name: "Create event", exact: true })
		// The name is the only thing an event cannot be created without.
		await create.click()
		await expect(
			page.getByRole("status").filter({ hasText: "Add these to create the event" }),
		).toContainText("Name")

		await page.getByRole("textbox", { name: "Event title" }).fill(title)
		await create.click()

		await expect(page).toHaveURL(/\/b\/manage\/events\/\d+\/overview$/, { timeout: 15000 })
		created = page.url().match(/\/events\/(\d+)\//)![1]

		const event = await getDoc<CreatedEvent>(page.request, "Buzz Event", created)
		expect(event.title).toBe(title)
		expect(event.route).toBeTruthy()
		// The team is one the organiser belongs to, so the event lands in their workspace.
		const teams = await getList<{ name: string }>(page.request, "Buzz Team", {
			filters: { name: event.team },
		})
		expect(teams).toHaveLength(1)

		const guest = await browser.newContext({ storageState: { cookies: [], origins: [] } })
		const guestPage = await guest.newPage()
		const response = await guestPage.goto(`/events/${event.route}`)
		expect(response?.status()).toBe(200)
		await expect(guestPage.getByRole("heading", { name: title }).first()).toBeVisible()
		await guest.close()
	})
})
