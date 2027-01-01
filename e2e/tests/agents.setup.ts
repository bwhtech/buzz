import { test as setup } from "@playwright/test"

import { AGENT_OWNER_EMAIL, AGENT_OWNER_PASSWORD, AGENT_OWNER_STATE_PATH } from "../data/agents"
import { saveLoginState } from "../helpers/auth"
import { ensureTeamMembership, ensureTestTeam, userId } from "../helpers/frappe"

setup("seed the agent owner", async ({ request, baseURL }) => {
	const team = await ensureTestTeam(request)
	const user = (await userId(request, AGENT_OWNER_EMAIL))!

	// The manager shell, and the sidebar in it, is gated on team membership.
	await ensureTeamMembership(request, team, user, "Manager")

	await saveLoginState(baseURL!, {
		email: AGENT_OWNER_EMAIL,
		password: AGENT_OWNER_PASSWORD,
		statePath: AGENT_OWNER_STATE_PATH,
	})
})
