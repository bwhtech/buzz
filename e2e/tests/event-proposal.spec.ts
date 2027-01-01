import { expect, test } from "@playwright/test"

import { newApiContext } from "../helpers/auth"
import { deleteDoc, getList, updateDoc } from "../helpers/frappe"
import { EventProposalPage } from "../pages"

test.describe("Event proposals", () => {
	// Other setups save Buzz Settings as well, so each test starts by turning proposals on
	// rather than trusting a value written earlier.
	test.beforeEach(async ({ baseURL }) => {
		const admin = await newApiContext(baseURL!)
		await updateDoc(admin, "Buzz Settings", "Buzz Settings", {
			accept_event_proposals: 1,
			allow_guest_event_proposals: 1,
		})
		await admin.dispose()
	})

	test("a signed-in host's proposal is stored for review", async ({ page, request }) => {
		const title = `E2E Proposal ${Date.now()}`
		const proposalPage = new EventProposalPage(page)
		await proposalPage.goto()
		await proposalPage.waitForFormLoad()

		await proposalPage.getInputByLabel("Title").fill(title)
		await proposalPage.selectOptionByLabel("Event Category", "E2E Test Category")
		await proposalPage.selectOptionByLabel("Medium", "In Person")
		for (const [label, value] of [
			["Start Date", "2030-01-01"],
			["Start Time", "09:00"],
			["End Time", "17:00"],
		]) {
			await proposalPage.getInputByLabel(label).fill(value)
			await proposalPage.getInputByLabel(label).press("Enter")
		}
		await proposalPage.getInputByLabel("About the Event").fill("A day of talks on testing.")
		await page.keyboard.press("Escape")

		const { succeeded } = await proposalPage.submitAndExpectResponse()
		expect(succeeded).toBe(true)

		const [stored] = await getList<{
			name: string
			category: string
			medium: string
			start_date: string
		}>(request, "Event Proposal", {
			fields: ["name", "category", "medium", "start_date"],
			filters: { title },
		})
		expect(stored).toMatchObject({
			category: "E2E Test Category",
			medium: "In Person",
			start_date: "2030-01-01",
		})
		await deleteDoc(request, "Event Proposal", stored.name).catch(() => {})
	})

	test("shows not found while proposals are disabled", async ({ page, request }) => {
		await updateDoc(request, "Buzz Settings", "Buzz Settings", { accept_event_proposals: 0 })
		try {
			const proposalPage = new EventProposalPage(page)
			await proposalPage.goto()
			await proposalPage.expectNotFound()
			await expect(page.locator("form")).toHaveCount(0)
		} finally {
			await updateDoc(request, "Buzz Settings", "Buzz Settings", { accept_event_proposals: 1 })
		}
	})

	test("does not expose internal fields in the form data", async ({ request }) => {
		const response = await request.get("/api/v2/method/buzz.api.forms.get_event_proposal_form_data")
		expect(response.ok()).toBe(true)
		const { data } = (await response.json()) as {
			data: { form_fields: { fieldname: string }[] }
		}

		const fieldnames = data.form_fields.map((field) => field.fieldname)
		expect(fieldnames).toContain("title")
		for (const internal of ["status", "submitted_by", "host", "naming_series", "amended_from"]) {
			expect(fieldnames).not.toContain(internal)
		}
	})

	test.describe("as a guest", () => {
		test.use({ storageState: { cookies: [], origins: [] } })

		test("gets the login prompt once guest proposals are off", async ({ page, baseURL }) => {
			// This block runs signed out, so the settings flip needs the shared admin session.
			const admin = await newApiContext(baseURL!)
			await updateDoc(admin, "Buzz Settings", "Buzz Settings", { allow_guest_event_proposals: 0 })
			try {
				const proposalPage = new EventProposalPage(page)
				await proposalPage.goto()
				await proposalPage.expectLoginRequired()
				await expect(page.locator("form")).toHaveCount(0)
			} finally {
				await updateDoc(admin, "Buzz Settings", "Buzz Settings", {
					allow_guest_event_proposals: 1,
				})
				await admin.dispose()
			}
		})
	})
})
