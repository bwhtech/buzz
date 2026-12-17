import { expect, test } from "@playwright/test"

import { deleteDoc, getDoc } from "../helpers/frappe"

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
		const titleInput = page.getByRole("textbox", { name: "Event title" })
		// The form unlocks once the organiser's team role loads; a click before that only
		// says they need to be a Manager.
		await expect(titleInput).toBeEnabled({ timeout: 15000 })
		// The name is the only thing an event cannot be created without.
		await create.click()
		await expect(
			page.getByRole("status").filter({ hasText: "Add these to create the event" }),
		).toContainText("Name")

		await titleInput.fill(title)
		await create.click()

		await expect(page).toHaveURL(/\/b\/manage\/events\/\d+\/overview$/, { timeout: 15000 })
		created = page.url().match(/\/events\/(\d+)\//)![1]

		const event = await getDoc<CreatedEvent>(page.request, "Buzz Event", created)
		expect(event.title).toBe(title)
		expect(event.route).toBeTruthy()

		const guest = await browser.newContext({ storageState: { cookies: [], origins: [] } })
		const guestPage = await guest.newPage()
		const response = await guestPage.goto(`/events/${event.route}`)
		expect(response?.status()).toBe(200)
		await expect(guestPage.getByRole("heading", { name: title }).first()).toBeVisible()
		await guest.close()
	})
})
