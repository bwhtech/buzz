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
const QUESTIONS = [
	{ label: "Experience level", fieldname: "experience_level", fieldtype: "Radio" },
	{ label: "Shirt size", fieldname: "shirt_size", fieldtype: "Select" },
]
const OPTIONS = { experience_level: ["Beginner", "Expert"], shirt_size: ["Small", "Large"] }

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

	const questions = QUESTIONS.map((question) => ({
		...question,
		options: OPTIONS[question.fieldname as keyof typeof OPTIONS].join("\n"),
	}))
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

// Choice questions open onto their options; a text question would add a chip to type into.
async function expectChoiceFilters(page: Page, filterButton: Locator) {
	for (const question of QUESTIONS) {
		const [first, second] = OPTIONS[question.fieldname as keyof typeof OPTIONS]
		await filterButton.click()
		await page.getByRole("menuitem", { name: question.label }).hover()
		await expect(page.getByRole("menuitem", { name: second })).toBeVisible()
		await page.getByRole("menuitem", { name: first }).click()
		await expect(page.getByRole("button", { name: first, exact: true })).toBeVisible()
		await expect(page.getByRole("textbox", { name: `${question.label} value` })).toHaveCount(0)
	}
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

	test("guest list offers a choice question's options", async ({ page }) => {
		await page.goto(`/b/manage/events/${event}/guests`)
		await expectChoiceFilters(page, page.getByRole("button", { name: "Filter", exact: true }))
	})

	test("announcement recipients offer a choice question's options", async ({ page }) => {
		await page.goto(`/b/manage/events/${event}/communications`)
		// The recipient filters sit in the composer's advanced drawer.
		await page.locator(".composer .ProseMirror").click()
		await page.getByRole("button", { name: "Advanced" }).click()
		await expectChoiceFilters(
			page,
			page.getByRole("dialog").getByRole("button", { name: "Filter", exact: true }),
		)
	})
})
