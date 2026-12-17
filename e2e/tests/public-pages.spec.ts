import { expect, test } from "@playwright/test"

import { createDoc, deleteDoc, ensureEventHost, ensureTestTeam, updateDoc } from "../helpers/frappe"

// Guests read these pages without a session, so every request here goes out signed out.
test.use({ storageState: { cookies: [], origins: [] } })

test.describe("Public event pages", () => {
	const run = Date.now()
	const title = `Public Pages ${run}`
	const route = `public-pages-${run}`
	let event: string

	test.beforeAll(async ({ playwright, baseURL }) => {
		const admin = await playwright.request.newContext({
			baseURL,
			storageState: "e2e/.auth/user.json",
		})
		const team = await ensureTestTeam(admin)
		event = (
			await createDoc<{ name: string }>(admin, "Buzz Event", {
				team,
				title,
				route,
				category: "E2E Test Category",
				host: await ensureEventHost(admin, "E2E Test Host", team),
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
				medium: "In Person",
				is_published: 0,
			})
		).name
		await admin.dispose()
	})

	test.afterAll(async ({ playwright, baseURL }) => {
		const admin = await playwright.request.newContext({
			baseURL,
			storageState: "e2e/.auth/user.json",
		})
		await deleteDoc(admin, "Buzz Event", event).catch(() => {})
		await admin.dispose()
	})

	test("an unpublished event stays hidden from guests and the sitemap", async ({
		request,
		playwright,
		baseURL,
	}) => {
		const admin = await playwright.request.newContext({
			baseURL,
			storageState: "e2e/.auth/user.json",
		})
		await updateDoc(admin, "Buzz Event", event, { is_published: 0 })

		const hidden = await request.get(`/events/${route}`)
		expect(hidden.status()).toBe(404)
		expect(await hidden.text()).not.toContain(title)
		expect(await (await request.get("/events-sitemap.xml")).text()).not.toContain(route)

		// Publishing is what opens it, so the 404 above is the unpublished state and not a bad route.
		await updateDoc(admin, "Buzz Event", event, { is_published: 1 })
		await admin.dispose()

		expect((await request.get(`/events/${route}`)).status()).toBe(200)
		await expect
			.poll(async () => (await request.get("/events-sitemap.xml")).text(), { timeout: 15000 })
			.toContain(`/events/${route}`)
	})

	test("a published event page carries its title in the link preview", async ({
		page,
		playwright,
		baseURL,
	}) => {
		const admin = await playwright.request.newContext({
			baseURL,
			storageState: "e2e/.auth/user.json",
		})
		await updateDoc(admin, "Buzz Event", event, { is_published: 1 })
		await admin.dispose()

		await page.goto(`/events/${route}`)
		await expect(page.locator('meta[property="og:title"]')).toHaveAttribute("content", title)
		await expect(page.getByRole("heading", { name: title }).first()).toBeVisible()
	})
})
