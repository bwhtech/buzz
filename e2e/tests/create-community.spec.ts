import { expect, test } from "@playwright/test"

import { SETTINGS_EMAIL, SETTINGS_PASSWORD } from "../data/user-settings"
import { updateDoc } from "../helpers/frappe"

// Runs as the admin even in the guest block, whose own storage state is empty.
test.beforeAll(async ({ playwright, baseURL }) => {
	const admin = await playwright.request.newContext({
		baseURL,
		storageState: "e2e/.auth/user.json",
	})
	await updateDoc(admin, "Buzz Settings", "Buzz Settings", { enable_communities: 1 })
	await admin.dispose()
})

// CI renders WebGL in software, so the hero globe starves the page. Without WebGL the
// page hides the globe, as it would for any browser that lacks it.
test.beforeEach(async ({ page }) => {
	await page.addInitScript(() => {
		const getContext = HTMLCanvasElement.prototype.getContext
		HTMLCanvasElement.prototype.getContext = function (
			this: HTMLCanvasElement,
			type: string,
			...rest: unknown[]
		) {
			return type.startsWith("webgl") ? null : getContext.call(this, type, ...rest)
		} as typeof getContext
	})
})

test("an onboarded host creates another community from an old create link", async ({ page }) => {
	await page.goto("/community?create")
	await expect(page).toHaveURL(/\/b\/communities\/new$/)
	await expect(page.getByRole("heading", { name: "Set up your community" })).toBeVisible()

	await page.getByLabel("Community name").fill("Night Owls")
	await page.getByLabel("Community page link").fill(`night-owls-${Date.now()}`)
	const create = page.getByRole("button", { name: "Create community" })
	await expect(create).toBeEnabled()
	await create.click()

	await expect(page.getByRole("heading", { name: /You're all set/ })).toBeVisible()
	await page.getByRole("button", { name: /Go to dashboard/ }).click()
	await expect(page).toHaveURL(/\/b\/manage\/communities\/[^/]+\/calendar$/)
})

test("Back returns to the page the create button was on", async ({ page }) => {
	await page.goto("/community")
	await page.getByRole("link", { name: "Create a community" }).first().click()
	await expect(page).toHaveURL(/\/b\/communities\/new$/)

	await page.getByRole("button", { name: "Back" }).click()
	await expect(page).toHaveURL(/\/community$/)
})

test.describe("as a guest", () => {
	test.use({ storageState: { cookies: [], origins: [] } })

	test("is asked to sign in or sign up", async ({ page }) => {
		await page.goto("/b/communities/new")
		await expect(page.getByText("Sign in or sign up to create your community.")).toBeVisible()
	})

	test("signs in from /community and lands on the create page", async ({ page }) => {
		await page.goto("/community")
		await page.getByRole("link", { name: "Create a community" }).first().click()
		await expect(page.getByText("Login to Continue")).toBeVisible()
		await expect(page).toHaveURL(/\/b\/communities\/new$/)

		await page.keyboard.press("Escape")
		await expect(page).toHaveURL(/\/community$/)

		await page.getByRole("link", { name: "Create a community" }).first().click()
		await page.getByLabel("Email").fill(SETTINGS_EMAIL)
		await page.getByLabel("Password").fill(SETTINGS_PASSWORD)
		await page.getByRole("button", { name: "Login", exact: true }).click()
		await expect(page.getByRole("heading", { name: "Set up your community" })).toBeVisible()
	})
})
