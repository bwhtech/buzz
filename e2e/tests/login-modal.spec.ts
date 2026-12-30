import { test, expect } from "@playwright/test"

const FRAPPE_USER = process.env.FRAPPE_USER || "Administrator"
const FRAPPE_PASSWORD = process.env.FRAPPE_PASSWORD || "admin"

test.describe("Login Modal", () => {
	test.use({ storageState: { cookies: [], origins: [] } })

	test("email/password login via modal", async ({ page }) => {
		await page.goto("/b")
		await page.waitForLoadState("networkidle")
		await page.getByRole("button", { name: "Log In" }).first().click()
		await expect(page.getByRole("dialog")).toBeVisible()
		await expect(page.getByRole("heading", { name: "Log In to Continue" })).toBeVisible()
		await page.getByLabel("Email").fill(FRAPPE_USER)
		await page.getByRole("textbox", { name: "Password" }).fill(FRAPPE_PASSWORD)
		await page.getByRole("dialog").getByRole("button", { name: "Log In", exact: true }).click()
		await expect(page.getByRole("dialog")).not.toBeVisible({ timeout: 10000 })
		await expect(page.getByRole("button", { name: "Log In" })).not.toBeVisible()
	})

	test("shows error for invalid credentials", async ({ page }) => {
		await page.goto("/b")
		await page.waitForLoadState("networkidle")

		await page.getByRole("button", { name: "Log In" }).first().click()
		await expect(page.getByRole("dialog")).toBeVisible()

		await page.getByLabel("Email").fill("wrong@example.com")
		await page.getByRole("textbox", { name: "Password" }).fill("wrongpassword")
		await page.getByRole("dialog").getByRole("button", { name: "Log In", exact: true }).click()
		await expect(page.getByRole("dialog")).toBeVisible()
		await expect(page.getByRole("dialog").getByRole("alert")).toBeVisible()
	})

	test("blocks external and javascript: redirect-to targets after login", async ({
		page,
		baseURL,
	}) => {
		const proposalsUrl = new URL("/b/manage/proposals", baseURL!).toString()
		// An unsafe target falls back to /b, which the router may send on to the user's home.
		const fellBack = async () => {
			await expect(page).not.toHaveURL(/\/b\/login/, { timeout: 10000 })
			expect(new URL(page.url()).origin).toBe(new URL(baseURL!).origin)
		}
		let dialogFired = false
		page.on("dialog", (dialog) => {
			dialogFired = true
			void dialog.dismiss()
		})

		// Guest flow: /b/login opens the modal automatically and resolves redirect-to on login.
		await page.goto(`/b/login?redirect-to=${encodeURIComponent("https://evil.example/phish")}`)
		await expect(page.getByRole("dialog")).toBeVisible()
		await page.getByLabel("Email").fill(FRAPPE_USER)
		await page.getByRole("textbox", { name: "Password" }).fill(FRAPPE_PASSWORD)
		await page.getByRole("dialog").getByRole("button", { name: "Log In", exact: true }).click()
		await fellBack()

		// Positive control: a safe same-origin target is honoured.
		await page.goto(`/b/login?redirect-to=${encodeURIComponent("/b/manage/proposals")}`)
		await expect(page).toHaveURL(proposalsUrl)

		// Remaining unsafe targets exercise LoginPage's immediate logged-in redirect path.
		await page.goto(`/b/login?redirect-to=${encodeURIComponent("javascript:alert(1)")}`)
		await fellBack()
		expect(dialogFired).toBe(false)

		await page.goto(`/b/login?redirect-to=${encodeURIComponent("//evil.example/phish")}`)
		await fellBack()
	})
})
