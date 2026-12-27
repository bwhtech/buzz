import { type APIRequestContext, expect, type Page, test } from "@playwright/test"

import { SETTINGS_EMAIL, SETTINGS_PASSWORD } from "../data/user-settings"
import { newApiContext } from "../helpers/auth"
import {
	callMethod,
	createDoc,
	ensureDoc,
	ensureEventHost,
	getList,
	userId,
} from "../helpers/frappe"

// Follow stays in reach: once a community's header scrolls away, its button moves to a row under
// the site header. Scores 9 on BENCHMARK.md: a core flow, checked after a reload.

const CATEGORY = "E2E Follow Row Category"
const EVENT_COUNT = 8

let admin: APIRequestContext
let team: { name: string; route: string }

function daysFromNow(days: number): string {
	return new Date(Date.now() + days * 86_400_000).toISOString().split("T")[0]
}

// A community of this run's own, so nobody follows it yet, with enough events to scroll.
test.beforeAll(async ({ baseURL }) => {
	admin = await newApiContext(baseURL!)
	const run = Date.now()
	await ensureDoc(admin, "Event Category", {
		name: CATEGORY,
		enabled: 1,
		slug: "e2e-follow-row",
	})
	team = await createDoc(admin, "Buzz Team", {
		team_name: "Follow Row Club",
		slug: `follow-row-${run}`,
		is_published: 1,
	})
	const host = await ensureEventHost(admin, "Follow Row Host", team.name)
	for (let index = 1; index <= EVENT_COUNT; index++) {
		await createDoc(admin, "Buzz Event", {
			team: team.name,
			title: `Follow Row Meetup ${index}`,
			category: CATEGORY,
			host,
			start_date: daysFromNow(index * 3),
			end_date: daysFromNow(index * 3),
			start_time: "09:00:00",
			end_time: "17:00:00",
			route: `follow-row-${run}-${index}`,
			is_published: 1,
			medium: "Online",
		})
	}
})

test.afterAll(() => admin.dispose())

async function scrollPastHeader(page: Page) {
	await page.getByRole("heading", { level: 1 }).hover()
	await page.mouse.wheel(0, 600)
	await expect(page.getByRole("button", { name: "Follow Row Club, back to top" })).toBeVisible()
}

async function followers(user: string) {
	return getList(admin, "Community Follower", {
		filters: { team: ["=", team.name], user: ["=", user] },
	})
}

test("a member follows from the row, and the header agrees", async ({ page }) => {
	await page.goto(`/${team.route}`)
	const header = page.getByRole("main")
	const row = page.locator(".follow-row")
	await expect(header.getByRole("button", { name: "Follow", exact: true })).toBeVisible()

	await scrollPastHeader(page)
	await row.getByRole("button", { name: "Follow", exact: true }).click()
	await expect(row.getByRole("button", { name: "Following" })).toBeVisible()
	await expect(row.getByText("1 follower")).toBeVisible()

	await page.mouse.wheel(0, -2000)
	await expect(header.getByRole("button", { name: "Following" })).toBeVisible()
	await expect(row).toBeHidden()

	await page.reload()
	await expect(header.getByRole("button", { name: "Following" })).toBeVisible()
	expect(await followers("Administrator")).toHaveLength(1)

	await callMethod(admin, "buzz.api.followers.unfollow", { team: team.name })
})

test.describe("as a guest", () => {
	test.use({ storageState: { cookies: [], origins: [] } })

	test("signs in from the row and comes back following", async ({ page }) => {
		await page.goto(`/${team.route}`)
		await scrollPastHeader(page)
		await page.locator(".follow-row").getByRole("link", { name: "Follow", exact: true }).click()

		await page.getByLabel("Email").fill(SETTINGS_EMAIL)
		await page.getByLabel("Password").fill(SETTINGS_PASSWORD)
		await page.getByRole("button", { name: "Login", exact: true }).click()

		await expect(page.getByRole("button", { name: "Following" })).toBeVisible()
		await page.reload()
		await expect(page.getByRole("button", { name: "Following" })).toBeVisible()
		const user = (await userId(admin, SETTINGS_EMAIL))!
		expect(await followers(user)).toHaveLength(1)
	})
})
