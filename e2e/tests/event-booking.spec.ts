import { test, expect } from "@playwright/test"

import { BookingPage } from "../pages"

// Walks the registration flow: tickets, then attendee details with their add-ons.
test.describe("Event Registration Page", () => {
	const testEventRoute = "test-event-e2e"

	test("adding a ticket adds an attendee", async ({ page }) => {
		const bookingPage = new BookingPage(page)
		await bookingPage.goto(testEventRoute)
		await bookingPage.waitForFormLoad()

		await page
			.getByRole("button", { name: /^Add one / })
			.first()
			.click()
		await expect(page.getByText("2 tickets selected")).toBeVisible()
		await bookingPage.goToAttendees()
		await expect(page.locator("article")).toHaveCount(2)
	})

	test("a missing attendee name blocks Continue", async ({ page }) => {
		const bookingPage = new BookingPage(page)
		await bookingPage.goto(testEventRoute)
		await bookingPage.waitForFormLoad()
		await bookingPage.goToAttendees()

		await bookingPage.fillAttendeeDetails("", "")
		await bookingPage.continue()
		await expect(page.getByText("Enter a first name").first()).toBeVisible()
	})
})
