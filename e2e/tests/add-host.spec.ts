import * as fs from "fs"

import { type APIRequestContext, type Page, expect, test } from "@playwright/test"

import { EVENT_FILE, INVITEE_EMAIL, PARTNER_TEAM_NAME } from "../data/add-host"
import { getList } from "../helpers/frappe"

const SEARCH_PLACEHOLDER = "Search, paste a link, or type an email"

const eventId = () => JSON.parse(fs.readFileSync(EVENT_FILE, "utf-8")).event as string
const dialog = (page: Page) => page.getByRole("dialog")

async function openAddHostDialog(page: Page) {
	await page.goto(`/b/manage/events/${eventId()}/details`)
	await page.getByRole("button", { name: "Add Host", exact: true }).click()
	await expect(dialog(page).getByText("Who’s hosting with you?")).toBeVisible()
}

async function search(page: Page, text: string) {
	await dialog(page).getByPlaceholder(SEARCH_PLACEHOLDER).fill(text)
}

// The accept link only exists in the queued email (newest for this event), so it is read from the queue.
async function latestInviteKey(request: APIRequestContext): Promise<string> {
	const queued = await getList<{ message: string }>(request, "Email Queue", {
		fields: ["message"],
		filters: { reference_doctype: "Buzz Event", reference_name: eventId() },
		orderBy: "creation desc",
		limit: 1,
	})
	for (const { message } of queued) {
		const unwrapped = message.replace(/=\r?\n/g, "").replace(/=3D/g, "=")
		const match = unwrapped.match(/co-host-invite\?key=([0-9a-f]+)/)
		if (match) return match[1]
	}
	throw new Error("No invite email queued")
}

test.describe("Add Host", () => {
	test("adds a team the admin manages as a host", async ({ page }) => {
		await openAddHostDialog(page)
		await search(page, PARTNER_TEAM_NAME)

		const result = dialog(page).getByRole("button", { name: new RegExp(PARTNER_TEAM_NAME) })
		await expect(result.getByText("You manage this")).toBeVisible()
		await result.click()

		await expect(dialog(page).getByText("Choose what they can do in this event.")).toBeVisible()
		await dialog(page).getByText("Manager", { exact: true }).click()
		await dialog(page).getByRole("button", { name: "Add Host", exact: true }).click()

		await expect(dialog(page).getByText(`${PARTNER_TEAM_NAME} is now a host`)).toBeVisible()
		await dialog(page).getByRole("button", { name: "Done" }).click()
		await expect(dialog(page)).toBeHidden()
		await expect(page.getByRole("list").getByText(PARTNER_TEAM_NAME)).toBeVisible()
	})

	test("invites a host by email, then the invitee declines", async ({ page, request, browser }) => {
		await openAddHostDialog(page)
		await search(page, INVITEE_EMAIL)
		await dialog(page)
			.getByRole("button", { name: `Send a host invite to ${INVITEE_EMAIL}` })
			.click()
		await dialog(page).getByRole("button", { name: "Send Invite" }).click()

		await expect(dialog(page).getByText("Invite sent")).toBeVisible()
		await dialog(page).getByRole("button", { name: "Done" }).click()
		const row = page.getByRole("listitem").filter({ hasText: INVITEE_EMAIL })
		await expect(row.getByText("Pending")).toBeVisible()

		const key = await latestInviteKey(request)
		const guest = await browser.newContext({ storageState: { cookies: [], origins: [] } })
		const guestPage = await guest.newPage()
		await guestPage.goto(`/b/manage/co-host-invite?key=${key}`)
		await expect(guestPage.getByRole("heading", { name: /^Host .+\?$/ })).toBeVisible()
		await guestPage.getByRole("button", { name: "Decline" }).click()
		await expect(guestPage.getByText("Invitation declined")).toBeVisible()
		await guest.close()

		await page.reload()
		await expect(row.getByText("Declined")).toBeVisible()
	})

	test("offers a collaborator when nothing matches", async ({ page }) => {
		await openAddHostDialog(page)
		await search(page, "zzqxnomatch")

		await expect(dialog(page).getByText("No teams or people match.")).toBeVisible()
		await expect(dialog(page).getByText("Only need help managing?")).toBeVisible()
		await dialog(page).getByRole("button", { name: "Add Collaborator" }).click()

		await expect(page.getByText("Invite collaborators")).toBeVisible()
		await expect(page.getByText("Who’s hosting with you?")).toBeHidden()
	})

	test("hides manual entry while the team flag is off", async ({ page }) => {
		await openAddHostDialog(page)
		await expect(dialog(page).getByText("Find a person or a community by name")).toBeVisible()
		await expect(dialog(page).getByRole("button", { name: "Add Details Manually" })).toHaveCount(0)
	})
})
