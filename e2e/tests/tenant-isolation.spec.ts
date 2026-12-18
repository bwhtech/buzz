import {
	type APIRequestContext,
	expect,
	request as playwrightRequest,
	test,
} from "@playwright/test"

import { createUserWithRoles, loginViaAPI } from "../helpers/auth"
import {
	callMethod,
	createDoc,
	deleteDoc,
	ensureEventHost,
	ensureTestTeam,
	getDoc,
	getList,
} from "../helpers/frappe"

interface NamedDoc {
	name: string
}

const OUTSIDER = { email: "outsider-e2e@buzz.test", password: "Outsider@123" }
const ATTENDEE = { email: "isolated-attendee-e2e@buzz.test", password: "Attendee@123" }

async function signedIn(baseURL: string, user: typeof OUTSIDER): Promise<APIRequestContext> {
	const context = await playwrightRequest.newContext({ baseURL })
	await loginViaAPI(context, user.email, user.password)
	return context
}

// Runs under the shared Administrator state, who seeds the event. The outsider holds Buzz User
// and no membership of the event's team, which is the whole of what tenant isolation keys on.
test.describe("Tenant isolation", () => {
	const run = Date.now()
	let event: string
	let ticket: string
	let booking: string

	test.beforeAll(async ({ request }) => {
		const ids: string[] = []
		for (const user of [OUTSIDER, ATTENDEE]) {
			ids.push(
				await createUserWithRoles(request, {
					email: user.email,
					firstName: "Isolated",
					password: user.password,
					roles: ["Buzz User"],
				}),
			)
		}
		const attendee = ids[1]
		const team = await ensureTestTeam(request)
		event = (
			await createDoc<NamedDoc>(request, "Buzz Event", {
				team,
				title: `Isolation ${run}`,
				category: "E2E Test Category",
				host: await ensureEventHost(request, "E2E Test Host", team),
				start_date: "2030-01-01",
				start_time: "09:00:00",
				end_time: "17:00:00",
				medium: "In Person",
				is_published: 1,
				route: `isolation-${run}`,
			})
		).name
		const ticketType = await createDoc<NamedDoc>(request, "Event Ticket Type", {
			event,
			title: "Isolation Ticket",
			is_published: 1,
		})
		booking = (
			await createDoc<NamedDoc>(request, "Event Booking", {
				event,
				user: attendee,
				attendees: [
					{
						first_name: "Isolated",
						email: ATTENDEE.email,
						ticket_type: ticketType.name,
						currency: "INR",
						amount: 0,
					},
				],
				docstatus: 1,
			})
		).name
		;[{ name: ticket }] = await getList<NamedDoc>(request, "Event Ticket", {
			filters: { booking },
		})
	})

	test.afterAll(async ({ request }) => {
		if (!booking) return
		await callMethod(request, "frappe.client.cancel", { doctype: "Event Booking", name: booking })
		for (const row of await getList<NamedDoc>(request, "Event Ticket", { filters: { event } })) {
			await deleteDoc(request, "Event Ticket", row.name).catch(() => {})
		}
		await deleteDoc(request, "Event Booking", booking).catch(() => {})
	})

	test("a user outside the team can neither list nor open its tickets and bookings", async ({
		page,
		baseURL,
		browser,
	}) => {
		// The organiser sees the guest, so the empty lists below are isolation, not missing data.
		const organiserTickets = await getList<NamedDoc>(page.request, "Event Ticket", {
			filters: { event },
		})
		expect(organiserTickets.map((row) => row.name)).toContain(ticket)

		const outsider = await signedIn(baseURL!, OUTSIDER)
		expect(await getList(outsider, "Event Ticket", { filters: { event } })).toEqual([])
		expect(await getList(outsider, "Event Booking", { filters: { event } })).toEqual([])
		expect((await outsider.get(`/api/resource/Event Ticket/${ticket}`)).status()).toBe(403)
		expect((await outsider.get(`/api/resource/Event Booking/${booking}`)).status()).toBe(403)
		await expect(
			callMethod(outsider, "buzz.api.events.get_event_guests", { event: String(event) }),
		).rejects.toThrow(/PermissionError|not permitted|403/i)

		// The dashboard holds the same line: the guest request is refused and no attendee email shows.
		const context = await browser.newContext({ storageState: await outsider.storageState() })
		const outsiderPage = await context.newPage()
		const guests = outsiderPage.waitForResponse((r) => r.url().includes("get_event_guests"))
		await outsiderPage.goto(`/b/manage/events/${event}/guests`)
		expect((await guests).status()).toBe(403)
		await expect(outsiderPage.getByText(ATTENDEE.email)).toHaveCount(0)
		await context.close()
		await outsider.dispose()
	})

	test("an attendee reads their own ticket but cannot change it", async ({ request, baseURL }) => {
		const attendee = await signedIn(baseURL!, ATTENDEE)

		const own = await getDoc<{ attendee_email: string }>(attendee, "Event Ticket", ticket)
		expect(own.attendee_email).toBe(ATTENDEE.email)

		const write = await attendee.put(`/api/resource/Event Ticket/${ticket}`, {
			data: { attendee_email: "someone-else@buzz.test" },
		})
		expect(write.status()).toBe(403)
		const stored = await getDoc<{ attendee_email: string }>(request, "Event Ticket", ticket)
		expect(stored.attendee_email).toBe(ATTENDEE.email)
		await attendee.dispose()
	})
})
