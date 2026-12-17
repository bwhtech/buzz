import * as fs from "fs"
import * as path from "path"

import { type APIRequestContext, test as setup } from "@playwright/test"

import {
	ADD_HOST_EVENT_ROUTE,
	ADD_HOST_EVENT_TITLE,
	EVENT_FILE,
	PARTNER_TEAM_NAME,
} from "../data/add-host"
import {
	createDoc,
	deleteDoc,
	docExists,
	ensureEventHost,
	ensureTestTeam,
	getList,
	updateDoc,
} from "../helpers/frappe"

interface NamedDoc {
	name: string
}

const CATEGORY = "E2E Add Host Category"
const HOST = "E2E Add Host Host"

async function cleanUpPreviousRun(request: APIRequestContext) {
	const events = await getList<NamedDoc>(request, "Buzz Event", {
		filters: { route: ["=", ADD_HOST_EVENT_ROUTE] },
	})
	for (const event of events) {
		for (const doctype of ["Sponsorship Tier", "Event Ticket Type"]) {
			const rows = await getList<NamedDoc>(request, doctype, {
				filters: { event: ["=", event.name] },
			})
			for (const row of rows) await deleteDoc(request, doctype, row.name)
		}
		await deleteDoc(request, "Buzz Event", event.name)
	}
}

async function ensurePartnerTeam(request: APIRequestContext) {
	const [existing] = await getList<NamedDoc>(request, "Buzz Team", {
		filters: { team_name: PARTNER_TEAM_NAME },
		limit: 1,
	})
	if (!existing) await createDoc(request, "Buzz Team", { team_name: PARTNER_TEAM_NAME })
}

// Manual co-hosts and email invites are opt-in: the flag stays off, personal teams stay on.
async function configureSettings(request: APIRequestContext, team: string) {
	await updateDoc(request, "Buzz Settings", "Buzz Settings", { enable_personal_teams: 1 })
	if (await docExists(request, "Buzz Team Settings", team)) {
		await updateDoc(request, "Buzz Team Settings", team, { feature_manual_co_hosts: 0 })
	}
}

setup("seed an event and a second team the admin manages", async ({ request }) => {
	await cleanUpPreviousRun(request)

	if (!(await docExists(request, "Event Category", CATEGORY))) {
		await createDoc(request, "Event Category", {
			name: CATEGORY,
			enabled: 1,
			slug: "e2e-add-host",
		})
	}
	const team = await ensureTestTeam(request)
	await ensurePartnerTeam(request)
	await configureSettings(request, team)
	const host = await ensureEventHost(request, HOST, team)

	const startDate = new Date()
	startDate.setMonth(startDate.getMonth() + 1)
	const event = await createDoc<NamedDoc>(request, "Buzz Event", {
		team,
		title: ADD_HOST_EVENT_TITLE,
		category: CATEGORY,
		host,
		start_date: startDate.toISOString().split("T")[0],
		start_time: "09:00:00",
		end_time: "17:00:00",
		route: ADD_HOST_EVENT_ROUTE,
		is_published: 1,
		medium: "In Person",
	})

	fs.mkdirSync(path.dirname(EVENT_FILE), { recursive: true })
	fs.writeFileSync(EVENT_FILE, JSON.stringify({ event: String(event.name) }))
})
