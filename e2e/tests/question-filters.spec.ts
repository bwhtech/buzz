import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test"

import {
	createDoc,
	deleteDoc,
	ensureEventHost,
	ensureTestTeam,
	getList,
	updateDoc,
} from "../helpers/frappe"

interface NamedDoc {
	name: string
}

const EVENT_TITLE = "E2E Question Filters"
const LABEL = "Experience level"
const QUESTION = {
	label: LABEL,
	fieldname: "experience_level",
	fieldtype: "Radio",
	options: "Beginner\nExpert",
}

// An event of its own, so its attendee questions never reach another spec's booking flow.
async function eventWithChoiceQuestions(request: APIRequestContext): Promise<string> {
	const [existing] = await getList<NamedDoc>(request, "Buzz Event", {
		filters: { title: ["=", EVENT_TITLE] },
	})
	const team = await ensureTestTeam(request)
	const event =
		existing ??
		(await createDoc<NamedDoc>(request, "Buzz Event", {
			team,
			title: EVENT_TITLE,
			// event.setup.ts creates this category.
			category: "E2E Test Category",
			host: await ensureEventHost(request, "E2E Test Host", team),
			start_date: new Date(Date.now() + 30 * 86400000).toISOString().split("T")[0],
			route: "e2e-question-filters",
			start_time: "09:00:00",
			end_time: "17:00:00",
			medium: "In Person",
		}))

	const questions = [QUESTION]
	const [form] = await getList<NamedDoc>(request, "Buzz Form", {
		filters: { event: ["=", event.name], form_doctype: ["=", "Event Booking Attendee"] },
	})
	if (form) await updateDoc(request, "Buzz Form", form.name, { questions })
	else
		await createDoc(request, "Buzz Form", {
			event: event.name,
			title: "Attendee details",
			route: "attendee-details",
			form_doctype: "Event Booking Attendee",
			questions,
		})
	return event.name
}

// A choice question opens onto its options; a text question would add a chip to type into.
async function expectChoiceFilter(page: Page, filterButton: Locator) {
	await filterButton.click()
	await page.getByRole("menuitem", { name: LABEL }).hover()
	await expect(page.getByRole("menuitem", { name: "Expert" })).toBeVisible()
	await page.getByRole("menuitem", { name: "Beginner" }).click()
	await expect(page.getByRole("button", { name: "Beginner", exact: true })).toBeVisible()
	await expect(page.getByRole("textbox", { name: `${LABEL} value` })).toHaveCount(0)
}

test.describe("Filters on form questions", () => {
	let event: string

	test.beforeAll(async ({ request }) => {
		event = await eventWithChoiceQuestions(request)
	})

	test.afterAll(async ({ request }) => {
		const forms = await getList<NamedDoc>(request, "Buzz Form", {
			filters: { event: ["=", event] },
		})
		for (const form of forms) await deleteDoc(request, "Buzz Form", form.name).catch(() => {})
		await deleteDoc(request, "Buzz Event", event).catch(() => {})
	})

	test("guest list offers a single-choice question's options", async ({ page }) => {
		await page.goto(`/b/manage/events/${event}/guests`)
		await expectChoiceFilter(page, page.getByRole("button", { name: "Filter", exact: true }))
	})

	test("announcement recipients offer a single-choice question's options", async ({ page }) => {
		await page.goto(`/b/manage/events/${event}/communications`)
		// The recipient filters sit in the composer's advanced drawer.
		await page.locator(".composer .ProseMirror").click()
		await page.getByRole("button", { name: "Advanced" }).click()
		await expectChoiceFilter(
			page,
			page.getByRole("dialog").getByRole("button", { name: "Filter", exact: true }),
		)
	})
})
