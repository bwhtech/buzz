import { test as setup } from "@playwright/test"

import { AGENT_OWNER_EMAIL, AGENT_OWNER_PASSWORD, AGENT_OWNER_STATE_PATH } from "../data/agents"
import { saveLoginState } from "../helpers/auth"
import { createDoc, ensureTestTeam, getList, userId } from "../helpers/frappe"

setup("seed the agent owner", async ({ request, baseURL }) => {
	const team = await ensureTestTeam(request)
	const user = (await userId(request, AGENT_OWNER_EMAIL))!

	// The manager shell, and the sidebar in it, is gated on team membership.
	const [membership] = await getList(request, "Buzz Team Membership", {
		filters: { team: ["=", team], user: ["=", user] },
		limit: 1,
	})
	if (!membership) {
		await createDoc(request, "Buzz Team Membership", {
			team,
			user,
			team_role: "Manager",
			enabled: 1,
		})
	}

	await saveLoginState(baseURL!, {
		email: AGENT_OWNER_EMAIL,
		password: AGENT_OWNER_PASSWORD,
		statePath: AGENT_OWNER_STATE_PATH,
	})
})
