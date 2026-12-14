import { test, expect } from "@playwright/test"

import {
	ATTENDEE_EMAIL,
	ATTENDEE_QUESTION,
	ATTENDEE_STATE_PATH,
	BOOKING_QUESTION,
	CLOSED_FORM_MESSAGE,
	CLOSED_FORM_ROUTE,
	CLOSED_FORM_TITLE,
	CUSTOM_FORMS_EVENT_ROUTE as testEventRoute,
	MEMBERS_ONLY_FORM_ROUTE,
} from "../data/custom-forms"
import { newApiContext } from "../helpers/auth"
import { callMethod, getDoc, getList, userId } from "../helpers/frappe"
import { BookingPage, CustomFormPage } from "../pages"

test.describe("Login Required Form", () => {
	test.describe("as a guest", () => {
		test.use({ storageState: { cookies: [], origins: [] } })

		test("gets the login prompt instead of the form", async ({ page }) => {
			const formPage = new CustomFormPage(page)

			await formPage.goto(testEventRoute, MEMBERS_ONLY_FORM_ROUTE)
			await formPage.expectLoginRequired()
		})

		test("still gets an open form that does not require login", async ({ page }) => {
			const formPage = new CustomFormPage(page)

			await formPage.goto(testEventRoute, "feedback")
			await formPage.waitForFormLoad()
			await formPage.expectFormVisible()
		})
	})
})

test.describe("Closed Form", () => {
	test("shows the closed notice instead of the form", async ({ page }) => {
		const formPage = new CustomFormPage(page)

		await formPage.goto(testEventRoute, CLOSED_FORM_ROUTE)
		await formPage.expectClosed(CLOSED_FORM_TITLE, CLOSED_FORM_MESSAGE)
		await expect(page.locator("form")).toHaveCount(0)
	})

	test("rejects a submission over the API", async ({ request }) => {
		const result = await callMethod(request, "buzz.api.forms.submit_custom_form", {
			event_route: testEventRoute,
			form_route: CLOSED_FORM_ROUTE,
			data: { feedback: "too late" },
		}).catch((err: Error) => err)

		expect(result).toBeInstanceOf(Error)
		expect((result as Error).message).toContain("SubmissionsClosed")
		expect((result as Error).message).toContain("Submissions for this form have closed.")
	})
})

interface AnsweredDoc {
	name: string
	additional_fields?: { fieldname: string; value: string }[]
	attendees?: { custom_fields: string | Record<string, string> }[]
}

test.describe("Registration Questions", () => {
	test.use({ storageState: ATTENDEE_STATE_PATH })

	test("booking and attendee answers are stored where each form keeps them", async ({
		page,
		baseURL,
	}) => {
		const bookingPage = new BookingPage(page)
		await bookingPage.goto(testEventRoute)
		await bookingPage.waitForFormLoad()
		await bookingPage.goToAttendees()
		await bookingPage.fillMyDetails("Form", "Attendee", ATTENDEE_EMAIL)
		await page.getByLabel(ATTENDEE_QUESTION.label).fill("Vegan")
		await bookingPage.continue()
		await page.getByLabel(BOOKING_QUESTION.label).fill("Acme")
		await bookingPage.submit()
		await expect(page.getByText("You're going to")).toBeVisible({ timeout: 30000 })

		const admin = await newApiContext(baseURL!)
		const [latest] = await getList<AnsweredDoc>(admin, "Event Booking", {
			filters: { user: ["=", (await userId(admin, ATTENDEE_EMAIL))!] },
			orderBy: "creation desc",
			limit: 1,
		})
		const booking = await getDoc<AnsweredDoc>(admin, "Event Booking", latest.name)
		expect(answers(booking)).toEqual({ [BOOKING_QUESTION.fieldname]: "Acme" })
		const attendeeAnswers = booking.attendees?.[0].custom_fields
		expect(
			typeof attendeeAnswers === "string" ? JSON.parse(attendeeAnswers) : attendeeAnswers,
		).toEqual({ [ATTENDEE_QUESTION.fieldname]: "Vegan" })

		const [ticket] = await getList<AnsweredDoc>(admin, "Event Ticket", {
			filters: { booking: ["=", booking.name] },
		})
		expect(answers(await getDoc<AnsweredDoc>(admin, "Event Ticket", ticket.name))).toEqual({
			[ATTENDEE_QUESTION.fieldname]: "Vegan",
		})
		await admin.dispose()
	})
})

function answers(doc: AnsweredDoc): Record<string, string> {
	return Object.fromEntries((doc.additional_fields ?? []).map((row) => [row.fieldname, row.value]))
}
