import { type APIRequestContext, expect, test } from "@playwright/test"

import { CUSTOM_FORMS_EVENT_ROUTE as testEventRoute } from "../data/custom-forms"
import { deleteDoc, getDoc, getList } from "../helpers/frappe"
import { CustomFormPage } from "../pages"

const PNG_FILE = {
	name: "e2e-logo.png",
	mimeType: "image/png",
	buffer: Buffer.from(
		"89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000000020001e221bc330000000049454e44ae426082",
		"hex",
	),
}

interface NamedDoc {
	name: string
}

async function eventName(request: APIRequestContext): Promise<string> {
	const [event] = await getList<NamedDoc>(request, "Buzz Event", {
		filters: { route: ["=", testEventRoute] },
	})
	return String(event.name)
}

// Each submission carries the run's timestamp, so it is found by its own text and no other
// spec's rows can satisfy the assertion.
test.describe("Custom forms", () => {
	test("feedback is stored against the event", async ({ page, request }) => {
		const answer = `More coffee ${Date.now()}`
		const formPage = new CustomFormPage(page)
		await formPage.goto(testEventRoute, "feedback")
		await formPage.waitForFormLoad()

		await formPage.getInputByLabel("How can we improve?").fill(answer)
		const { succeeded } = await formPage.submitAndExpectResponse()
		expect(succeeded).toBe(true)

		const [stored] = await getList<NamedDoc & { event: string }>(request, "Event Feedback", {
			fields: ["name", "event"],
			filters: { how_can_we_improve: answer },
		})
		expect(stored.event).toBe(await eventName(request))
		await deleteDoc(request, "Event Feedback", stored.name).catch(() => {})
	})

	test("a talk proposal is stored with its speaker", async ({ page, request }) => {
		const title = `E2E Talk ${Date.now()}`
		const formPage = new CustomFormPage(page)
		await formPage.goto(testEventRoute, "propose-talk")
		await formPage.waitForFormLoad()

		await formPage.getInputByLabel("Title").fill(title)
		await page.getByRole("button", { name: "Add Speakers" }).click()
		const dialog = page.getByRole("dialog")
		await dialog.getByLabel("First Name").fill("Ada")
		await dialog.getByLabel("Email").fill("ada-speaker@example.com")
		await dialog.getByRole("button", { name: "Add", exact: true }).click()
		await expect(dialog).toBeHidden()

		const { succeeded } = await formPage.submitAndExpectResponse()
		expect(succeeded).toBe(true)

		const [row] = await getList<NamedDoc>(request, "Talk Proposal", { filters: { title } })
		const stored = await getDoc<{
			event: string
			speakers: { first_name: string; email: string }[]
		}>(request, "Talk Proposal", row.name)
		expect(stored.event).toBe(await eventName(request))
		expect(stored.speakers).toMatchObject([{ first_name: "Ada", email: "ada-speaker@example.com" }])
		await deleteDoc(request, "Talk Proposal", row.name).catch(() => {})
	})

	test("submits a sponsorship enquiry and opens it from the success link", async ({ page }) => {
		const company = `E2E Sponsor ${Date.now()}`
		const formPage = new CustomFormPage(page)
		await formPage.goto(testEventRoute, "enquire-sponsorship")
		await formPage.waitForFormLoad()
		await formPage.getInputByLabel("Company Name").fill(company)
		await page.locator('input[type="file"]').first().setInputFiles(PNG_FILE)
		await expect(page.getByRole("button", { name: "Remove image" })).toBeVisible()

		const { succeeded } = await formPage.submitAndExpectResponse()
		expect(succeeded).toBe(true)

		// The drawer reads the stored enquiry back, so it holds the company only if it was saved.
		await page.getByRole("link", { name: "View your enquiry" }).click()
		await expect(page).toHaveURL(/\/b\/manage\/sponsorship$/)
		await expect(page.getByRole("dialog").getByText(company).first()).toBeVisible({
			timeout: 15000,
		})
	})
})
