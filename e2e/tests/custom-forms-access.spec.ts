import { test, expect, type APIRequestContext } from "@playwright/test"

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
import { callMethod, getDoc, getList, updateDoc, userId } from "../helpers/frappe"
import { BookingPage, CustomFormPage } from "../pages"

test.describe("Custom Form Edge Cases", () => {
	test("should show not found for nonexistent event", async ({ page }) => {
		const formPage = new CustomFormPage(page)
		await formPage.goto("nonexistent-event-route-xyz", "feedback")
		await formPage.expectNotFound()
	})

	test("should return error for invalid form route via API", async ({ request }) => {
		const result = await callMethod(request, "buzz.api.forms.get_custom_form_data", {
			event_route: testEventRoute,
			form_route: "invalid-route",
		}).catch((err: Error) => err)

		expect(result).toBeInstanceOf(Error)
	})

	test("should show not found for valid event but invalid form route", async ({ page }) => {
		const formPage = new CustomFormPage(page)
		await formPage.goto(testEventRoute, "nonexistent-form-route")
		await formPage.expectNotFound()
	})
})

test.describe("Login Required Form", () => {
	test("logged-in user gets the form", async ({ page }) => {
		const formPage = new CustomFormPage(page)

		await formPage.goto(testEventRoute, MEMBERS_ONLY_FORM_ROUTE)
		await formPage.waitForFormLoad()
		await formPage.expectFormVisible()
	})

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

		test("gets the public sponsorship form with a Contact Email field", async ({ page }) => {
			const formPage = new CustomFormPage(page)
			await formPage.goto(testEventRoute, "enquire-sponsorship")
			await formPage.waitForFormLoad()
			await formPage.expectFormVisible()
			await formPage.expectFieldVisible("Contact Email")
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

	test("renamed and hidden core fields and the custom confirmation show on the booking page", async ({
		page,
		baseURL,
	}) => {
		const admin = await newApiContext(baseURL!)
		await withCoreRows(
			admin,
			{
				"Event Booking Attendee": {
					questions: { first_name: { label: "Given name" }, last_name: { enabled: 0 } },
				},
				"Event Booking": {
					questions: { buyer_name: { label: "Name on invoice" } },
					success_title: "Welcome aboard",
					success_message: "See you **soon**",
				},
			},
			async () => {
				const bookingPage = new BookingPage(page)
				await bookingPage.goto(testEventRoute)
				await bookingPage.waitForFormLoad()
				await bookingPage.goToAttendees()
				await page.getByLabel("Given name").first().fill("Core")
				await expect(page.getByLabel("Last name")).toHaveCount(0)
				await page.getByLabel("Email").first().fill(ATTENDEE_EMAIL)
				await bookingPage.continue()
				await page.getByLabel(BOOKING_QUESTION.label).fill("Acme")
				await expect(page.getByLabel("Name on invoice")).toBeVisible()
				await bookingPage.submit()

				await expect(page.getByRole("heading", { name: "Welcome aboard" })).toBeVisible({
					timeout: 30000,
				})
				await expect(page.locator("strong", { hasText: "soon" })).toBeVisible()
			},
		)
		await admin.dispose()
	})
})

interface RegistrationRow {
	fieldname: string
	label: string
	enabled: number
}

// Edits core rows of the event's registration forms and puts the forms back after the callback.
async function withCoreRows(
	admin: APIRequestContext,
	changes: Record<string, Record<string, any>>,
	run: () => Promise<void>,
): Promise<void> {
	const [event] = await getList<{ name: string }>(admin, "Buzz Event", {
		filters: { route: ["=", testEventRoute] },
	})
	const forms = await getList<{ name: string; form_doctype: string }>(admin, "Buzz Form", {
		filters: { event: ["=", event.name], form_doctype: ["in", Object.keys(changes)] },
		fields: ["name", "form_doctype"],
	})
	const originals = await Promise.all(
		forms.map((form) => getDoc<Record<string, any>>(admin, "Buzz Form", form.name)),
	)
	try {
		for (const [index, form] of forms.entries()) {
			const { questions: edits, ...rest } = changes[form.form_doctype]
			await updateDoc(admin, "Buzz Form", form.name, {
				...rest,
				questions: originals[index].questions.map((row: RegistrationRow) => ({
					...row,
					...edits?.[row.fieldname],
				})),
			})
		}
		await run()
	} finally {
		for (const [index, form] of forms.entries()) {
			const { questions, success_title = null, success_message = null } = originals[index]
			await updateDoc(admin, "Buzz Form", form.name, { questions, success_title, success_message })
		}
	}
}

function answers(doc: AnsweredDoc): Record<string, string> {
	return Object.fromEntries((doc.additional_fields ?? []).map((row) => [row.fieldname, row.value]))
}
