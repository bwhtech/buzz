import { type APIRequestContext, expect, type Page, test } from "@playwright/test"

import { AGENT_OWNER_EMAIL } from "../data/agents"
import { newApiContext } from "../helpers/auth"
import { deleteDoc, getList, userId } from "../helpers/frappe"
import { McpAgent } from "../helpers/mcp-agent"

const AGENT = "E2E Agent"
const AGENT_ACCESS = "**/buzz.api.agents.get_agent_access"

const dialog = (page: Page) => page.getByRole("dialog")
const connectButton = (page: Page) => page.getByRole("button", { name: "Connect your agent" })

const agentRow = (page: Page) =>
	dialog(page).getByRole("button", { name: `${AGENT}, connected`, exact: true })
const disconnectButton = (page: Page) =>
	dialog(page).getByRole("button", { name: "Hold to disconnect" })

// Longer than the second a disconnect takes.
const HOLD_MS = 1200

/** The server URL as the dialog shows it, which is the one a person pastes into their agent. */
async function serverUrl(page: Page): Promise<string> {
	const url = await dialog(page)
		.getByRole("listitem")
		.filter({ hasText: "Copy the server URL" })
		.getByRole("code")
		.textContent()
	return url!.trim()
}

async function openSteps(page: Page) {
	await page.goto("/b/manage/events")
	await connectButton(page).click()
	await dialog(page).getByRole("button", { name: "Another agent" }).click()
}

async function deleteAll(
	admin: APIRequestContext,
	doctype: string,
	filters: Record<string, [string, unknown]>,
) {
	const docs = await getList<{ name: string }>(admin, doctype, { filters, limit: 100 })
	for (const { name } of docs) await deleteDoc(admin, doctype, name)
}

test.describe("Connect your agent", () => {
	let agent: McpAgent

	// Registered once: Frappe allows five registrations an address every ten minutes.
	test.beforeAll(async ({ baseURL }) => {
		agent = await McpAgent.register(baseURL!, AGENT)
	})

	// Each test starts signed out of every agent, whatever an earlier run left behind.
	test.beforeEach(async ({ baseURL }) => {
		const admin = await newApiContext(baseURL!)
		const user = await userId(admin, AGENT_OWNER_EMAIL)
		await deleteAll(admin, "OAuth Bearer Token", { user: ["=", user!] })
		await admin.dispose()
	})

	test.afterAll(async ({ baseURL }) => {
		if (!agent) return
		const admin = await newApiContext(baseURL!)
		const client = { client: ["=", agent.clientId] as [string, unknown] }
		await deleteAll(admin, "OAuth Bearer Token", client)
		await deleteAll(admin, "OAuth Authorization Code", client)
		await deleteDoc(admin, "OAuth Client", agent.clientId)
		await admin.dispose()
		await agent.dispose()
	})

	test("lists an agent once it signs in, and shuts it out when disconnected", async ({
		page,
		context,
	}) => {
		await openSteps(page)
		await expect(page.getByRole("dialog", { name: "Agents", exact: true })).toBeVisible()
		const url = await serverUrl(page)

		const consent = await context.newPage()
		await agent.signIn(consent)
		await consent.close()

		await expect(dialog(page).getByRole("status")).toContainText(AGENT)
		expect((await agent.listTools(url)).status).toBe(200)

		await page.reload()
		await page.getByRole("button", { name: "Agents", exact: true }).click()
		// Letting go early must cancel, so wait until a hold would have finished.
		await disconnectButton(page).click()
		await page.waitForTimeout(HOLD_MS)
		expect((await agent.listTools(url)).status).toBe(200)

		await disconnectButton(page).click({ delay: HOLD_MS })
		await expect(agentRow(page)).toBeHidden()
		// The button went with the agent, so focus moves to the row that is now selected.
		await expect(dialog(page).getByRole("button", { name: "Claude", exact: true })).toBeFocused()

		expect((await agent.listTools(url)).status).toBe(401)
		await page.reload()
		await expect(connectButton(page)).toBeVisible()
	})

	test("keeps an agent off the list when an answer from before the disconnect lands late", async ({
		page,
		context,
	}) => {
		const consent = await context.newPage()
		await agent.signIn(consent)
		await consent.close()
		await page.goto("/b/manage/events")
		const agentsButton = page.getByRole("button", { name: "Agents", exact: true })
		await expect(agentsButton).toBeVisible()

		// Opening the dialog asks again. That answer is read now, and handed over after the disconnect.
		const lateAnswer = Promise.withResolvers<void>()
		const answerRead = Promise.withResolvers<void>()
		await page.route(AGENT_ACCESS, async (route) => {
			const response = await route.fetch()
			answerRead.resolve()
			await lateAnswer.promise
			await route.fulfill({ response })
		})
		await agentsButton.click()
		await answerRead.promise

		await disconnectButton(page).press("Enter", { delay: HOLD_MS })
		await expect(agentRow(page)).toBeHidden()

		const landed = page.waitForResponse(AGENT_ACCESS)
		lateAnswer.resolve()
		await (await landed).finished()
		await expect(agentRow(page)).toBeHidden()
		await page.keyboard.press("Escape")
		await expect(connectButton(page)).toBeVisible()
	})

	test("gives a view-only agent no tool that changes anything", async ({ page, context }) => {
		await openSteps(page)
		const editUrl = await serverUrl(page)
		await dialog(page).getByRole("radio", { name: "View only" }).click()
		await expect.poll(() => serverUrl(page)).not.toBe(editUrl)
		const viewUrl = await serverUrl(page)

		await agent.signIn(await context.newPage())

		const editing = await agent.listTools(editUrl)
		const viewing = await agent.listTools(viewUrl)
		expect(editing.tools).toContain("manage_event")
		expect(viewing.tools).toContain("get_event_view")
		expect(viewing.tools).not.toContain("manage_event")
	})

	test("notices a sign-in when the check before it failed", async ({ page, context }) => {
		await page.goto("/b/manage/events")
		const opened = page.waitForResponse(AGENT_ACCESS)
		await connectButton(page).click()
		await (await opened).finished()

		await page.route(AGENT_ACCESS, (route) => route.abort(), { times: 1 })
		const failed = page.waitForEvent("requestfailed", (request) =>
			request.url().includes("get_agent_access"),
		)
		// Held until the agent is in, so no check can land between the failed one and the sign-in.
		const signedIn = Promise.withResolvers<void>()
		await dialog(page).getByRole("button", { name: "Another agent" }).click()
		await failed
		await page.route(AGENT_ACCESS, async (route) => {
			await signedIn.promise
			await route.continue()
		})
		const consent = await context.newPage()
		await agent.signIn(consent)
		await consent.close()
		signedIn.resolve()

		await expect(dialog(page).getByRole("status")).toContainText(AGENT)
	})
})
