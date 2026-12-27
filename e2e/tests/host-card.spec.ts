import { expect, test } from "@playwright/test"

import { createDoc, deleteDoc } from "../helpers/frappe"

test.describe("Host card on the event page", () => {
	const run = Date.now()
	const route = `host-card-${run}`
	const teamName = `Host Card Team ${run}`
	let team: string
	let event: string

	test.beforeAll(async ({ request }) => {
		const values = { team_name: teamName, is_published: 1 }
		team = (await createDoc<{ name: string }>(request, "Buzz Team", values)).name
		event = (
			await createDoc<{ name: string }>(request, "Buzz Event", {
				team,
				title: `Host Card ${run}`,
				route,
				category: "E2E Test Category",
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
				medium: "Online",
				is_published: 1,
			})
		).name
	})

	test.afterAll(async ({ request }) => {
		await deleteDoc(request, "Buzz Event", event).catch(() => {})
		await deleteDoc(request, "Buzz Team", team).catch(() => {})
	})

	test("a visitor follows a host by keyboard and still follows after a reload", async ({
		page,
	}) => {
		await page.goto(`/events/${route}`)
		const host = page.getByRole("complementary").getByRole("link", { name: teamName })
		const card = page.getByRole("dialog", { name: teamName })

		await host.focus()
		await expect(card).toContainText("1 event · 0 followers")
		// Past the name in the card, to Follow
		await page.keyboard.press("Tab")
		await page.keyboard.press("Tab")
		await expect(card.getByRole("button", { name: "Follow" })).toBeFocused()
		const saved = page.waitForResponse(/buzz\.api\.followers\.follow/)
		await page.keyboard.press("Enter")
		expect((await saved).ok()).toBe(true)

		await page.reload()
		await host.focus()
		await expect(card.getByRole("button", { name: "Following" })).toBeVisible()
		await expect(card).toContainText("1 event · 1 follower")
	})
})
