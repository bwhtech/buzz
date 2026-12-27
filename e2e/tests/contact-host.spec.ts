import { expect, test } from "@playwright/test"

import { createDoc, ensureEventHost, updateDoc } from "../helpers/frappe"

const ADDRESS = "e2e-contact@example.com"

test("a community's email reaches its event page only once it is turned on", async ({ page }) => {
	const run = Date.now()
	const route = `contact-host-${run}`
	const request = page.context().request
	// Its own community: the setting would show on every event of a shared one.
	const team = (
		await createDoc<{ name: string }>(request, "Buzz Team", { team_name: `E2E Contact ${run}` })
	).name
	await updateDoc(request, "Buzz Team Settings", team, { support_email: ADDRESS })
	const event = await createDoc<{ name: string }>(request, "Buzz Event", {
		team,
		title: `Contact Host ${run}`,
		route,
		category: "E2E Test Category",
		host: await ensureEventHost(request, "E2E Test Host", team),
		start_date: "2030-01-01",
		start_time: "09:00:00",
		end_time: "17:00:00",
		medium: "Online",
		is_published: 1,
	})

	// CI serves plain http, where a browser has no clipboard
	await page.addInitScript(() => {
		Object.defineProperty(navigator, "clipboard", {
			value: { writeText: async (text: string) => void Object.assign(window, { copied: text }) },
		})
	})

	try {
		await page.goto(`/events/${route}`)
		await expect(page.getByRole("heading", { name: `Contact Host ${run}` })).toBeVisible()
		expect(await page.content()).not.toContain(ADDRESS)

		await page.goto(`/b/manage/communities/${team}/settings/automations`)
		const toggle = page.getByRole("switch", { name: "Show this email on event pages" })
		await toggle.click()
		await page.getByRole("button", { name: "Save" }).click()
		await expect(page.getByRole("button", { name: "Discard" })).toBeHidden()
		await page.reload()
		await expect(toggle).toBeChecked()

		await page.goto(`/events/${route}`)
		await expect(page.getByRole("link", { name: "Questions? Email us" })).toHaveAttribute(
			"href",
			`mailto:${ADDRESS}?subject=Question%20about%20Contact%20Host%20${run}`,
		)

		await page.getByRole("button", { name: /^Copy the email address/ }).click()
		await expect
			.poll(() => page.evaluate(() => (window as { copied?: string }).copied))
			.toBe(ADDRESS)
	} finally {
		// Kept off the public listings for other specs
		await updateDoc(request, "Buzz Event", event.name, { is_published: 0 })
	}
})
