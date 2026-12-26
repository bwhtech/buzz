import { createHash, randomBytes, randomInt } from "crypto"
import { once } from "events"
import { createServer, type Server } from "http"
import type { AddressInfo } from "net"

import { type APIRequestContext, type Page, request as playwrightRequest } from "@playwright/test"

const OAUTH = "/api/method/frappe.integrations.oauth2"

/** An MCP client as Buzz sees one: it registers itself, sends its user to approve, then calls tools. */
export class McpAgent {
	private accessToken = ""

	private constructor(
		private readonly http: APIRequestContext,
		private readonly baseURL: string,
		private readonly clientId: string,
		private readonly callback: Server,
		private readonly redirectUri: string,
	) {}

	static async register(baseURL: string, name: string): Promise<McpAgent> {
		// Buzz hands the code back to a port the agent listens on, as desktop agents do.
		const callback = createServer((_request, response) => response.end("Signed in"))
		callback.listen(0, "127.0.0.1")
		await once(callback, "listening")
		const redirectUri = `http://127.0.0.1:${(callback.address() as AddressInfo).port}/callback`

		// An agent holds none of the browser's cookies, which a new context otherwise inherits
		// from the project. With them, the token would confine the browser's session to MCP.
		const http = await playwrightRequest.newContext({
			baseURL,
			storageState: { cookies: [], origins: [] },
		})
		const response = await http.post(`${OAUTH}.register_client`, {
			// Frappe allows five registrations an address every ten minutes. The dev server ignores
			// this header, so there a second run within that time is refused.
			headers: { "X-Forwarded-For": `10.${randomInt(256)}.${randomInt(256)}.${randomInt(256)}` },
			data: {
				client_name: name,
				redirect_uris: [redirectUri],
				token_endpoint_auth_method: "none",
				grant_types: ["authorization_code", "refresh_token"],
				response_types: ["code"],
			},
		})
		if (!response.ok()) throw new Error(`Registration failed: ${await response.text()}`)
		const { client_id } = await response.json()
		return new McpAgent(http, baseURL, client_id, callback, redirectUri)
	}

	/** Opens Buzz's consent page in the user's browser, allows access there and takes the token. */
	async signIn(browserTab: Page): Promise<void> {
		const verifier = randomBytes(32).toString("hex")
		const query = new URLSearchParams({
			client_id: this.clientId,
			redirect_uri: this.redirectUri,
			response_type: "code",
			scope: "all",
			code_challenge: createHash("sha256").update(verifier).digest("base64url"),
			code_challenge_method: "S256",
		})
		await browserTab.goto(`${this.baseURL}${OAUTH}.authorize?${query}`)
		await browserTab.getByRole("button", { name: "Allow" }).click()
		await browserTab.waitForURL(`${this.redirectUri}**`)

		const response = await this.http.post(`${OAUTH}.get_token`, {
			form: {
				client_id: this.clientId,
				grant_type: "authorization_code",
				code: new URL(browserTab.url()).searchParams.get("code")!,
				redirect_uri: this.redirectUri,
				code_verifier: verifier,
			},
		})
		if (!response.ok()) throw new Error(`Token request failed: ${await response.text()}`)
		this.accessToken = (await response.json()).access_token
	}

	/** The server's answer to `tools/list` at `url`: its status, and the tool names when it let us in. */
	async listTools(url: string): Promise<{ status: number; tools: string[] }> {
		const response = await this.http.post(url, {
			headers: {
				Authorization: `Bearer ${this.accessToken}`,
				Accept: "application/json, text/event-stream",
			},
			data: { jsonrpc: "2.0", id: 1, method: "tools/list", params: {} },
		})
		if (!response.ok()) return { status: response.status(), tools: [] }
		const { result } = await response.json()
		return {
			status: response.status(),
			tools: result.tools.map((tool: { name: string }) => tool.name),
		}
	}

	dispose() {
		this.callback.close()
		return this.http.dispose()
	}
}
