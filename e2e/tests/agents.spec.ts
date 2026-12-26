import { expect, type Page, test } from "@playwright/test"

import { AGENT_OWNER_EMAIL } from "../data/agents"
import { newApiContext } from "../helpers/auth"
import { deleteDoc, getList, userId } from "../helpers/frappe"
import { McpAgent } from "../helpers/mcp-agent"

const AGENT = "E2E Agent"

const dialog = (page: Page) => page.getByRole("dialog")
const connectButton = (page: Page) => page.getByRole("button", { name: "Connect your agent" })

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

test.describe("Connect your agent", () => {
	let agent: McpAgent

	// Each test starts signed out of every agent, whatever an earlier run left behind.
	test.beforeEach(async ({ baseURL }) => {
		const admin = await newApiContext(baseURL!)
		const user = await userId(admin, AGENT_OWNER_EMAIL)
		const signIns = await getList<{ name: string }>(admin, "OAuth Bearer Token", {
			filters: { user: ["=", user!] },
			limit: 100,
		})
		for (const { name } of signIns) await deleteDoc(admin, "OAuth Bearer Token", name)
		await admin.dispose()
		agent = await McpAgent.register(baseURL!, AGENT)
	})

	test.afterEach(() => agent.dispose())

	test("lists an agent once it signs in, and shuts it out when disconnected", async ({
		page,
		context,
	}) => {
		await openSteps(page)
		const url = await serverUrl(page)

		const consent = await context.newPage()
		await agent.signIn(consent)
		await consent.close()

		await expect(dialog(page).getByRole("status")).toContainText(AGENT)
		expect((await agent.listTools(url)).status).toBe(200)

		await page.reload()
		await page.getByRole("button", { name: "Agents", exact: true }).click()
		await dialog(page).getByRole("button", { name: `Disconnect ${AGENT}` }).click()
		await dialog(page).getByRole("button", { name: "Disconnect", exact: true }).click()
		await expect(dialog(page).getByRole("listitem")).toHaveCount(0)

		expect((await agent.listTools(url)).status).toBe(401)
		await page.reload()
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
})
