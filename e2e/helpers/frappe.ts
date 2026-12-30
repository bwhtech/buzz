import * as fs from "fs"

import { APIRequestContext, APIResponse } from "@playwright/test"

/**
 * Frappe API response wrapper.
 */
export interface FrappeResponse<T = unknown> {
	message?: T
	exc?: string
	exc_type?: string
	_server_messages?: string
}

// Path to CSRF token file saved by auth.setup.ts
const CSRF_FILE = "e2e/.auth/csrf.json"

// Cache for CSRF token (read from file once)
let csrfTokenCache: string | null = null

/**
 * Get CSRF token from the file saved during auth setup.
 * The token is extracted from window.frappe.csrf_token after login.
 */
function getCsrfToken(): string {
	// Return cached token if available
	if (csrfTokenCache !== null) {
		return csrfTokenCache
	}

	// Read token from file
	try {
		if (fs.existsSync(CSRF_FILE)) {
			const data = JSON.parse(fs.readFileSync(CSRF_FILE, "utf-8"))
			csrfTokenCache = data.csrf_token || ""
			return csrfTokenCache
		}
	} catch (error) {
		console.warn("Failed to read CSRF token file:", error)
	}

	csrfTokenCache = ""
	return ""
}

const DEADLOCK_ATTEMPTS = 5

/**
 * Send a write, repeating it while MariaDB reports a deadlock (1213) or a snapshot
 * conflict (1020). Frappe raises both as QueryDeadlockError and rolls the whole request
 * back, so a repeat is safe. Parallel setup projects hit these on shared tables.
 */
async function sendWrite(send: () => Promise<APIResponse>): Promise<APIResponse> {
	for (let attempt = 1; ; attempt++) {
		const response = await send()
		if (response.ok() || attempt === DEADLOCK_ATTEMPTS) return response
		if (!(await response.text()).includes("QueryDeadlockError")) return response
		await new Promise((resolve) => setTimeout(resolve, attempt * 250 * (1 + Math.random())))
	}
}

/**
 * Create a new document via Frappe REST API.
 */
export async function createDoc<T = Record<string, unknown>>(
	request: APIRequestContext,
	doctype: string,
	doc: Record<string, unknown>,
): Promise<T> {
	const csrfToken = getCsrfToken()

	const response = await sendWrite(() =>
		request.post(`/api/resource/${doctype}`, {
			data: doc,
			headers: {
				"Content-Type": "application/json",
				...(csrfToken ? { "X-Frappe-CSRF-Token": csrfToken } : {}),
			},
		}),
	)

	if (!response.ok()) {
		const error = await response.text()
		throw new Error(`Failed to create ${doctype}: ${error}`)
	}

	const result = await response.json()
	return result.data as T
}

/**
 * Get a document by name via Frappe REST API.
 */
export async function getDoc<T = Record<string, unknown>>(
	request: APIRequestContext,
	doctype: string,
	name: string,
): Promise<T> {
	const response = await request.get(`/api/resource/${doctype}/${encodeURIComponent(name)}`)

	if (!response.ok()) {
		const error = await response.text()
		throw new Error(`Failed to get ${doctype}/${name}: ${error}`)
	}

	const result = await response.json()
	return result.data as T
}

/**
 * Update a document via Frappe REST API.
 */
export async function updateDoc<T = Record<string, unknown>>(
	request: APIRequestContext,
	doctype: string,
	name: string,
	updates: Record<string, unknown>,
): Promise<T> {
	const csrfToken = getCsrfToken()

	const response = await sendWrite(() =>
		request.put(`/api/resource/${doctype}/${encodeURIComponent(name)}`, {
			data: updates,
			headers: {
				"Content-Type": "application/json",
				...(csrfToken ? { "X-Frappe-CSRF-Token": csrfToken } : {}),
			},
		}),
	)

	if (!response.ok()) {
		const error = await response.text()
		throw new Error(`Failed to update ${doctype}/${name}: ${error}`)
	}

	const result = await response.json()
	return result.data as T
}

/**
 * Delete a document via Frappe REST API.
 */
export async function deleteDoc(
	request: APIRequestContext,
	doctype: string,
	name: string,
): Promise<void> {
	const csrfToken = getCsrfToken()

	const response = await sendWrite(() =>
		request.delete(`/api/resource/${doctype}/${encodeURIComponent(name)}`, {
			headers: csrfToken ? { "X-Frappe-CSRF-Token": csrfToken } : {},
		}),
	)

	if (!response.ok()) {
		const error = await response.text()
		throw new Error(`Failed to delete ${doctype}/${name}: ${error}`)
	}
}

/**
 * Call a Frappe whitelisted method.
 */
export async function callMethod<T = unknown>(
	request: APIRequestContext,
	method: string,
	args: Record<string, unknown> = {},
): Promise<T> {
	const csrfToken = getCsrfToken()

	const response = await sendWrite(() =>
		request.post(`/api/method/${method}`, {
			data: args,
			headers: {
				"Content-Type": "application/json",
				...(csrfToken ? { "X-Frappe-CSRF-Token": csrfToken } : {}),
			},
		}),
	)

	if (!response.ok()) {
		const error = await response.text()
		throw new Error(`Failed to call ${method}: ${error}`)
	}

	const result: FrappeResponse<T> = await response.json()
	return result.message as T
}

/**
 * Get a list of documents via Frappe REST API.
 */
export async function getList<T = Record<string, unknown>>(
	request: APIRequestContext,
	doctype: string,
	options: {
		fields?: string[]
		filters?: Record<string, unknown>
		limit?: number
		orderBy?: string
	} = {},
): Promise<T[]> {
	const params = new URLSearchParams()

	if (options.fields) {
		params.set("fields", JSON.stringify(options.fields))
	}
	if (options.filters) {
		params.set("filters", JSON.stringify(options.filters))
	}
	if (options.limit) {
		params.set("limit_page_length", options.limit.toString())
	}
	if (options.orderBy) {
		params.set("order_by", options.orderBy)
	}

	const response = await request.get(`/api/resource/${doctype}?${params.toString()}`)

	if (!response.ok()) {
		const error = await response.text()
		throw new Error(`Failed to get list of ${doctype}: ${error}`)
	}

	const result = await response.json()
	return result.data as T[]
}

/**
 * The ID of the user with this email, or undefined. Frappe v17 names new users by a random
 * hash, so an email is never a User docname to pass to getDoc, updateDoc or a User link.
 */
export async function userId(
	request: APIRequestContext,
	email: string,
): Promise<string | undefined> {
	const [user] = await getList<{ name: string }>(request, "User", {
		filters: { email: ["=", email.toLowerCase()] },
		limit: 1,
	})
	return user?.name
}

/**
 * Check if a document exists.
 */
export async function docExists(
	request: APIRequestContext,
	doctype: string,
	name: string,
): Promise<boolean> {
	try {
		await getDoc(request, doctype, name)
		return true
	} catch {
		return false
	}
}

const TEST_TEAM_NAME = "E2E Team"

/**
 * Create a document unless it exists. Setups that run in parallel can create the same
 * one, so a failed insert is fine as long as the document is there afterwards.
 */
export async function ensureDoc(
	request: APIRequestContext,
	doctype: string,
	values: Record<string, unknown> & { name: string },
): Promise<void> {
	if (await docExists(request, doctype, values.name)) return
	try {
		await createDoc(request, doctype, values)
	} catch (error) {
		if (!(await docExists(request, doctype, values.name))) throw error
	}
}

/**
 * Return the team every fixture stamps its documents with, creating it on first run.
 *
 * Team-direct doctypes (Buzz Event, Event Host, ...) make `team` mandatory and only fill
 * it in when the acting user has exactly one membership. A dev site can hand the test user
 * any number of teams, so fixtures name the team rather than relying on that inference.
 *
 * The list is already scoped to the acting user's teams, so a same-named team belonging to
 * somebody else is invisible here and a membership comes free with the insert.
 */
export async function ensureTestTeam(request: APIRequestContext): Promise<string> {
	const [existing] = await getList<{ name: string }>(request, "Buzz Team", {
		fields: ["name"],
		filters: { team_name: TEST_TEAM_NAME },
		limit: 1,
	})

	const team =
		existing ??
		(await createDoc<{ name: string }>(request, "Buzz Team", { team_name: TEST_TEAM_NAME }))
	return team.name
}

/** Put a user on a team, unless they are on it already. Manager and front-desk pages need it. */
export async function ensureTeamMembership(
	request: APIRequestContext,
	team: string,
	user: string,
	teamRole: string,
): Promise<void> {
	const [membership] = await getList(request, "Buzz Team Membership", {
		filters: { team: ["=", team], user: ["=", user] },
		limit: 1,
	})
	if (membership) return
	await createDoc(request, "Buzz Team Membership", { team, user, team_role: teamRole, enabled: 1 })
}

/**
 * Return the Event Host a fixture links its event to, creating it on first run.
 *
 * Event Host autonames to a hash, so `host_name` is the label and the only stable key a
 * fixture can look it up by. Names are not unique across teams, and Administrator reads
 * every team, so the team is part of the key.
 */
export async function ensureEventHost(
	request: APIRequestContext,
	hostName: string,
	team: string,
): Promise<string> {
	const [existing] = await getList<{ name: string }>(request, "Event Host", {
		fields: ["name"],
		filters: { host_name: hostName, team },
		limit: 1,
	})

	if (existing) {
		return existing.name
	}

	const host = await createDoc<{ name: string }>(request, "Event Host", {
		host_name: hostName,
		team,
	})
	return host.name
}

// New events start with registrations closed.
export async function openRegistrations(request: APIRequestContext, event: string): Promise<void> {
	await callMethod(request, "buzz.api.events.set_registration_state", {
		// Buzz Event names are integers; the API is typed `str`.
		event: String(event),
		closed: false,
	})
}
