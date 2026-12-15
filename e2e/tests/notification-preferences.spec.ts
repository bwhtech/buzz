import { type APIRequestContext, expect, test } from "@playwright/test"

import { SETTINGS_STATE_PATH } from "../data/user-settings"
import { createDoc, ensureEventHost, ensureTestTeam, getList } from "../helpers/frappe"

interface NamedDoc {
	name: string
}

async function createEvent(
	request: APIRequestContext,
	team: string,
	title: string,
): Promise<string> {
	const host = await ensureEventHost(request, "E2E Test Host", team)
	const start = new Date()
	start.setMonth(start.getMonth() + 1)
	const event = await createDoc<NamedDoc>(request, "Buzz Event", {
		team,
		title,
		category: "E2E Test Category",
		host,
		start_date: start.toISOString().split("T")[0],
		start_time: "09:00:00",
		end_time: "17:00:00",
		medium: "Online",
	})
	return String(event.name)
}

async function proposeTalk(
	request: APIRequestContext,
	event: string,
	title: string,
): Promise<string> {
	const proposal = await createDoc<NamedDoc>(request, "Talk Proposal", {
		event,
		title,
		speakers: [{ first_name: "E2E Speaker", email: "e2e-notify-speaker@example.com" }],
	})
	return proposal.name
}

// Frappe shows each person only their own notifications, so `request` must be the member's.
// No `for_user` filter: a user's name is a hash, not their email.
async function notificationsAbout(
	request: APIRequestContext,
	proposal: string,
): Promise<NamedDoc[]> {
	return getList<NamedDoc>(request, "Notification Log", {
		filters: { document_type: "Talk Proposal", document_name: proposal },
	})
}

// The browser is a Manager on the shared test team, so it hears about the team's talks.
// An admin seeds the talks, since nobody is told about their own proposal.
test.use({ storageState: SETTINGS_STATE_PATH })

test("muting an event from its header silences it and no other event", async ({
	page,
	playwright,
	baseURL,
}) => {
	const request = await playwright.request.newContext({
		baseURL,
		storageState: "e2e/.auth/user.json",
	})
	const team = await ensureTestTeam(request)
	const stamp = Date.now()
	const muted = await createEvent(request, team, `E2E Muted ${stamp}`)
	const other = await createEvent(request, team, `E2E Not muted ${stamp}`)

	await page.goto(`/b/manage/events/${muted}`)
	await page.getByTestId("event-notifications").click()
	await page.getByRole("menuitem", { name: "Mute this event" }).click()
	await expect(page.getByText("Notifications for this event updated")).toBeVisible()

	// The choice is stored: after a reload the menu still marks it.
	await page.reload()
	await page.getByTestId("event-notifications").click()
	await expect(page.getByRole("menuitem", { name: "Mute this event" })).toHaveAttribute(
		"data-state",
		"checked",
	)
	await page.keyboard.press("Escape")

	const silenced = await proposeTalk(request, muted, `Muted talk ${stamp}`)
	const heard = await proposeTalk(request, other, `Heard talk ${stamp}`)

	// Read as the member: Frappe shows a notification only to its owner. A background job
	// writes them; the muted talk was queued first, so once this one lands, that one is decided.
	await expect
		.poll(() => notificationsAbout(page.request, heard).then((rows) => rows.length), {
			timeout: 30_000,
		})
		.toBe(1)
	expect(await notificationsAbout(page.request, silenced)).toHaveLength(0)
	await request.dispose()
})
