import { test as setup } from "@playwright/test"

import { SETTINGS_EMAIL, SETTINGS_PASSWORD, SETTINGS_STATE_PATH } from "../data/user-settings"
import { saveLoginState } from "../helpers/auth"
import { ensureTeamMembership, ensureTestTeam, updateDoc, userId } from "../helpers/frappe"

setup("seed the settings user", async ({ request, baseURL }) => {
	const team = await ensureTestTeam(request)

	const id = (await userId(request, SETTINGS_EMAIL))!

	// The spec edits the name and bio, so every run starts them blank.
	await updateDoc(request, "User", id, { last_name: "", bio: "" })

	// The manager shell is gated on team membership, which is what get_my_teams reads.
	await ensureTeamMembership(request, team, id, "Manager")

	await saveLoginState(baseURL!, {
		email: SETTINGS_EMAIL,
		password: SETTINGS_PASSWORD,
		statePath: SETTINGS_STATE_PATH,
	})

	console.log(`Settings user ready: ${SETTINGS_EMAIL} on team ${team}`)
})
