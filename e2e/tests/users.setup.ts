import { test as setup } from "@playwright/test"

import { AGENT_OWNER_EMAIL, AGENT_OWNER_PASSWORD } from "../data/agents"
import {
	FRONTDESK_EMAIL,
	FRONTDESK_PASSWORD,
	NO_ROLE_EMAIL,
	NO_ROLE_PASSWORD,
} from "../data/check-in"
import * as customForms from "../data/custom-forms"
import { ONBOARDING_PASSWORD, ONBOARDING_USERS } from "../data/onboarding"
import { REQUESTER, REQUESTER_PASSWORD } from "../data/registration-requests"
import * as tickets from "../data/tickets"
import { SETTINGS_EMAIL, SETTINGS_FIRST_NAME, SETTINGS_PASSWORD } from "../data/user-settings"
import { createUserWithRoles } from "../helpers/auth"

type SeedUser = Parameters<typeof createUserWithRoles>[1]

const BUZZ_USER = ["Buzz User"]

const USERS: SeedUser[] = [
	{
		email: FRONTDESK_EMAIL,
		firstName: "Frontdesk",
		password: FRONTDESK_PASSWORD,
		roles: ["Buzz User", "Frontdesk Manager"],
	},
	{ email: NO_ROLE_EMAIL, firstName: "No Frontdesk", password: NO_ROLE_PASSWORD, roles: BUZZ_USER },
	{
		email: customForms.ATTENDEE_EMAIL,
		firstName: "Attendee",
		password: customForms.ATTENDEE_PASSWORD,
		roles: BUZZ_USER,
		userType: "Website User",
	},
	{
		email: tickets.ATTENDEE_EMAIL,
		firstName: "Tickets Attendee",
		password: tickets.ATTENDEE_PASSWORD,
		roles: BUZZ_USER,
	},
	{
		email: REQUESTER.email,
		firstName: REQUESTER.name,
		password: REQUESTER_PASSWORD,
		roles: BUZZ_USER,
	},
	{
		email: SETTINGS_EMAIL,
		firstName: SETTINGS_FIRST_NAME,
		password: SETTINGS_PASSWORD,
		roles: BUZZ_USER,
	},
	{
		email: AGENT_OWNER_EMAIL,
		firstName: "Agent Owner",
		password: AGENT_OWNER_PASSWORD,
		roles: BUZZ_USER,
	},
	...Object.values(ONBOARDING_USERS).map((user): SeedUser => ({
		email: user.email,
		firstName: user.firstName,
		password: ONBOARDING_PASSWORD,
		roles: BUZZ_USER,
		userType: "Website User",
		onboarding: "Pending",
	})),
]

// Creating users in parallel setups deadlocks on the User and Buzz Team tables, so every
// seeded user is made here, one at a time, before any other setup project starts.
setup("seed the e2e users", async ({ request }) => {
	for (const user of USERS) {
		await createUserWithRoles(request, user)
	}
})
