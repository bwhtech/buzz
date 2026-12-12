import { readFile } from "node:fs/promises"

import { expect, test } from "@playwright/test"

import { createDoc, ensureEventHost, ensureTestTeam } from "../helpers/frappe"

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
