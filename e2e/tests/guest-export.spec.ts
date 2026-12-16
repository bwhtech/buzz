import { readFile } from "node:fs/promises"

import { expect, test, type Page } from "@playwright/test"

import { createDoc, ensureEventHost, ensureTestTeam, getList, updateDoc } from "../helpers/frappe"

interface NamedDoc {
	name: string
}

// Guests type their own names, and organizers open the export in a spreadsheet. A name that
// starts with "=" would run there as a formula, so the export must hand it over as text.
const FORMULA_NAME = '=HYPERLINK("http://evil.test","Open")'
const QUOTED_NAME = 'Ann "The Host" Lee'

test.describe("Guest list CSV export", () => {
	const run = Date.now()
	let event: string

	test.beforeAll(async ({ request }) => {
		const team = await ensureTestTeam(request)
		event = (
			await createDoc<NamedDoc>(request, "Buzz Event", {
				team,
				title: `Guest Export ${run}`,
				category: "E2E Test Category",
				host: await ensureEventHost(request, "E2E Test Host", team),
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
				medium: "In Person",
				route: `guest-export-${run}`,
			})
		).name
		const ticketType = await createDoc<NamedDoc>(request, "Event Ticket Type", {
			event,
			title: "Export Ticket",
			is_published: 1,
		})
		for (const [name, email] of [
			[FORMULA_NAME, `formula-${run}@buzz.test`],
			[QUOTED_NAME, `quoted-${run}@buzz.test`],
		]) {
			await createDoc(request, "Event Ticket", {
				event,
				ticket_type: ticketType.name,
				attendee_name: name,
				attendee_email: email,
				docstatus: 1,
			})
		}
	})

	test("defuses formulas and quotes every cell", async ({ page }) => {
		await page.goto(`/b/manage/events/${event}/guests`)
		await expect(page.getByText(`quoted-${run}@buzz.test`)).toBeVisible({ timeout: 15000 })

		const download = page.waitForEvent("download")
		await page.getByRole("button", { name: "Download CSV" }).click()
		const csv = await readFile(await (await download).path(), "utf8")
		const rows = csv.split("\n")

		expect(rows[0]).toBe('"Name","Email","Ticket type","Registered at"')
		expect(rows).toHaveLength(3)
		// The leading quote makes the spreadsheet read the cell as text; inner quotes double.
		expect(csv).toContain(`"'=HYPERLINK(""http://evil.test"",""Open"")","formula-${run}@buzz.test"`)
		expect(csv).toContain(`"Ann ""The Host"" Lee","quoted-${run}@buzz.test"`)
	})
})

// A row of quoted cells, as the export writes it, back into plain values.
const cellsOf = (row: string) =>
	[...row.matchAll(/"((?:[^"]|"")*)"/g)].map(([, cell]) => cell.replace(/""/g, '"'))

test.describe("Guest list CSV export with form answers", () => {
	const run = Date.now()
	const email = (who: string) => `${who}-answers-${run}@buzz.test`
	let event: string

	test.beforeAll(async ({ request }) => {
		const team = await ensureTestTeam(request)
		event = (
			await createDoc<NamedDoc>(request, "Buzz Event", {
				team,
				title: `Guest Answers Export ${run}`,
				category: "E2E Test Category",
				host: await ensureEventHost(request, "E2E Test Host", team),
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
				medium: "In Person",
				route: `guest-answers-export-${run}`,
			})
		).name
		const ticketType = (
			await createDoc<NamedDoc>(request, "Event Ticket Type", {
				event,
				title: "Answers Ticket",
				is_published: 1,
			})
		).name
		const tshirt = { label: "T-shirt size", fieldname: "tshirt_size", fieldtype: "Data" }
		// A new event comes with its attendee form; Ann's answer to it lands on her ticket.
		const [form] = await getList<NamedDoc>(request, "Buzz Form", {
			filters: { event: ["=", event], form_doctype: ["=", "Event Booking Attendee"] },
		})
		await updateDoc(request, "Buzz Form", form.name, { questions: [tshirt] })

		// Ann also answers the booking form.
		await createDoc(request, "Event Booking", {
			event,
			user: "Administrator",
			attendees: [
				{
					first_name: "Ann",
					email: email("ann"),
					ticket_type: ticketType,
					currency: "INR",
					amount: 0,
					custom_fields: { tshirt_size: "L" },
				},
			],
			additional_fields: [{ label: "Company", fieldname: "company", value: "Acme" }],
			docstatus: 1,
		})
		const answer = (value: string) => ({ ...tshirt, value })

		// Ben's answer is free text that a spreadsheet would run; Cy answered nothing.
		for (const [who, fields] of [
			["ben", [answer("=1+1")]],
			["cy", []],
		] as const) {
			await createDoc(request, "Event Ticket", {
				event,
				ticket_type: ticketType,
				attendee_name: who,
				attendee_email: email(who),
				additional_fields: fields,
				docstatus: 1,
			})
		}
	})

	async function exportedRows(page: Page): Promise<string[][]> {
		await page.goto(`/b/manage/events/${event}/guests`)
		await expect(page.getByText(email("cy"))).toBeVisible({ timeout: 15000 })
		const download = page.waitForEvent("download")
		await page.getByRole("button", { name: "Download CSV" }).click()
		const csv = await readFile(await (await download).path(), "utf8")
		return csv.split("\n").map(cellsOf)
	}

	const answersOf = (rows: string[][], who: string) =>
		rows.find((row) => row[1] === email(who))?.slice(4)

	test("gives each question a column, blank for a guest who skipped it", async ({ page }) => {
		const [header, ...rows] = await exportedRows(page)

		expect(header).toEqual([
			"Name",
			"Email",
			"Ticket type",
			"Registered at",
			"T-shirt size",
			"Company",
		])
		expect(rows).toHaveLength(3)
		// The ticket's answer and the booking's both reach the guest's row.
		expect(answersOf(rows, "ann")).toEqual(["L", "Acme"])
		expect(answersOf(rows, "cy")).toEqual(["", ""])
	})

	test("exports an answer that looks like a formula as text", async ({ page }) => {
		const [, ...rows] = await exportedRows(page)

		expect(answersOf(rows, "ben")).toEqual(["'=1+1", ""])
	})
})
