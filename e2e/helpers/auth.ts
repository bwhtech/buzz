import * as fs from "fs"
import * as path from "path"

import { APIRequestContext, request as playwrightRequest } from "@playwright/test"

import { createDoc, updateDoc, userId } from "./frappe"

const STORAGE_STATE_PATH = "e2e/.auth/user.json"

/**
 * Login via Frappe API (faster than UI login).
 * Sets cookies on the request context for subsequent API calls.
 */
export async function loginViaAPI(
	request: APIRequestContext,
	email = "Administrator",
	password = "admin",
): Promise<void> {
	const response = await request.post("/api/method/login", {
		form: {
			usr: email,
			pwd: password,
		},
	})

	if (!response.ok()) {
		throw new Error(`Login failed: ${response.status()} ${await response.text()}`)
	}
}

/**
 * Create a user holding the given roles, or top up the roles if they already exist.
 * The user counts as onboarded unless `onboarding` says otherwise: another project may turn
 * onboarding on mid-run, and a pending user is sent to it instead of the dashboard.
 * Returns the user's ID, which is not their email for users made since Frappe v17.
 */
export async function createUserWithRoles(
	request: APIRequestContext,
	options: {
		email: string
		firstName: string
		password: string
		roles: string[]
		userType?: "System User" | "Website User"
		onboarding?: "Completed" | "Pending"
	},
): Promise<string> {
	const { email, firstName, password, roles, userType = "System User" } = options
	const onboarding = { buzz_onboarding_status: options.onboarding ?? "Completed" }
	const doc = {
		first_name: firstName,
		new_password: password,
		send_welcome_email: 0,
		enabled: 1,
		roles: roles.map((role) => ({ role })),
	}

	const existing = await userId(request, email)
	if (existing) {
		await updateDoc(request, "User", existing, { ...doc, ...onboarding })
		return existing
	}

	const { name } = await createDoc<{ name: string }>(request, "User", {
		email,
		user_type: userType,
		...doc,
	})
	// Set after the insert: the signup hook marks new users pending while onboarding is on.
	await updateDoc(request, "User", name, onboarding)
	return name
}

/**
 * Log in as the given user in a throwaway context and persist the session to `statePath`,
 * so a Playwright project can run under an identity other than the shared one.
 */
export async function saveLoginState(
	baseURL: string,
	options: { email: string; password: string; statePath: string },
): Promise<void> {
	const context = await playwrightRequest.newContext({ baseURL })
	try {
		await loginViaAPI(context, options.email, options.password)
		fs.mkdirSync(path.dirname(options.statePath), { recursive: true })
		await context.storageState({ path: options.statePath })
	} finally {
		await context.dispose()
	}
}

/**
 * API context under a saved session. Lets a spec running as one user read or assert as
 * another — the shared Administrator state by default.
 */
export async function newApiContext(
	baseURL: string,
	statePath: string = STORAGE_STATE_PATH,
): Promise<APIRequestContext> {
	return playwrightRequest.newContext({ baseURL, storageState: statePath })
}
