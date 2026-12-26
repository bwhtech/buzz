import type { AgentLogoId } from "./agentLogos"

export type AgentId =
	| "claude"
	| "chatgpt"
	| "claudecode"
	| "codex"
	| "cursor"
	| "vscode"
	| "gemini"
	| "other"

export interface AgentOption {
	id: AgentId
	name: string
	where: string
	logo: AgentLogoId
	// Runs commands itself, so it can also be handed a prompt that does the setup.
	takesPrompt: boolean
}

export interface GuideStep {
	title: string
	body?: string
	code?: string
	link?: { label: string; href: string }
}

export const agentOptions = (): AgentOption[] => [
	{
		id: "claude",
		name: "Claude",
		where: __("Web, desktop and phone"),
		logo: "claude",
		takesPrompt: false,
	},
	{
		id: "chatgpt",
		name: "ChatGPT",
		where: __("Web"),
		logo: "openai",
		takesPrompt: false,
	},
	{
		id: "claudecode",
		name: "Claude Code",
		where: __("Terminal"),
		logo: "claudecode",
		takesPrompt: true,
	},
	{
		id: "codex",
		name: "Codex",
		where: __("Terminal and editor"),
		logo: "openai",
		takesPrompt: true,
	},
	{ id: "cursor", name: "Cursor", where: __("Editor"), logo: "cursor", takesPrompt: true },
	{
		id: "vscode",
		name: "VS Code",
		where: __("Editor, with Copilot"),
		logo: "vscode",
		takesPrompt: true,
	},
	{ id: "gemini", name: "Gemini CLI", where: __("Terminal"), logo: "gemini", takesPrompt: true },
	{
		id: "other",
		name: __("Another agent"),
		where: __("Any app that supports MCP"),
		logo: "mcp",
		takesPrompt: true,
	},
]

// Most specific first: "Claude Code (buzz)" is not "Claude".
const LOGO_BY_NAME: [RegExp, AgentLogoId][] = [
	[/^claude code\b/i, "claudecode"],
	[/^claude\b/i, "claude"],
	[/^(chatgpt|openai|codex)\b/i, "openai"],
	[/^cursor\b/i, "cursor"],
	[/^(visual studio code|vs ?code)\b/i, "vscode"],
	[/^gemini\b/i, "gemini"],
]

/** The mark for the name an app registered under, or the plain MCP one when it is not known. */
export function logoForName(name: string): AgentLogoId {
	return LOGO_BY_NAME.find(([pattern]) => pattern.test(name))?.[1] ?? "mcp"
}

export const agentServerUrl = (url: string, readOnly: boolean) =>
	readOnly ? `${url}?read_only=true` : url

export const connectPrompt = (url: string) =>
	__(
		'Connect yourself to my Buzz account so you can help run my events. Add a remote MCP server named "buzz" over HTTP at {0} and sign in with OAuth in my browser. Then list my upcoming events to check that it works.',
		[url],
	)

export const samplePrompts = () => [
	__("Which of my events are coming up?"),
	__("Who is waiting for approval on my next event?"),
	__("Draft an announcement for my guests"),
]

/** Steps to add the server at `url`. Commands quote it, as shells expand the "?" of a view-only URL. */
export function guideSteps(id: AgentId, url: string): GuideStep[] {
	const allow = __("Then allow access on the Buzz page that opens.")

	switch (id) {
		case "claude":
			return [
				{ title: __("Copy the server URL"), code: url },
				{
					title: __("Add Buzz to Claude"),
					body: __(
						"In Connectors, choose Add custom connector and paste the URL. On a Team or Enterprise plan, an owner adds it in the organization settings first.",
					),
					link: { label: __("Open Claude"), href: "https://claude.ai/customize/connectors" },
				},
				signIn(__("Choose Connect.") + " " + allow),
			]
		case "chatgpt":
			return [
				{ title: __("Copy the server URL"), code: url },
				{
					title: __("Add Buzz to ChatGPT"),
					body: __(
						"In Plugins, choose the plus button, then Add custom MCP server. Name it Buzz, paste the URL and pick OAuth. This needs a Business, Enterprise or Edu plan.",
					),
					link: { label: __("Open ChatGPT"), href: "https://chatgpt.com" },
				},
				signIn(__("Install the plugin.") + " " + allow),
			]
		case "claudecode":
			return [
				{
					title: __("Run this in your terminal"),
					code: `claude mcp add --transport http buzz "${url}"`,
				},
				{
					...signIn(__("Start Claude Code, run this command and pick buzz.") + " " + allow),
					code: "/mcp",
				},
			]
		case "codex":
			return [
				{ title: __("Run this in your terminal"), code: `codex mcp add buzz --url "${url}"` },
				{
					...signIn(__("Your browser opens by itself. If it does not, run this command.")),
					code: "codex mcp login buzz",
				},
			]
		case "cursor":
			return [
				{
					title: __("Add Buzz to Cursor"),
					body: __("Cursor opens and asks to install the server."),
					link: { label: __("Add to Cursor"), href: cursorInstallLink(url) },
				},
				signIn(__("In Cursor's MCP settings, choose the login button beside buzz.") + " " + allow),
			]
		case "vscode":
			return [
				{
					title: __("Add Buzz to VS Code"),
					body: __("VS Code opens and asks to install the server."),
					link: { label: __("Add to VS Code"), href: vscodeInstallLink(url) },
				},
				signIn(__("Run “MCP: List Servers”, pick buzz and start it.") + " " + allow),
			]
		case "gemini":
			return [
				{
					title: __("Run this in your terminal"),
					code: `gemini mcp add --transport http buzz "${url}"`,
				},
				{
					...signIn(__("Start Gemini CLI and run this command.") + " " + allow),
					code: "/mcp auth buzz",
				},
			]
		case "other":
			return [
				{ title: __("Copy the server URL"), code: url },
				{
					title: __("Add it to your agent"),
					body: __(
						"Add it as a remote MCP server. Pick Streamable HTTP as the transport and OAuth for sign-in.",
					),
				},
				signIn(__("Your agent opens a Buzz page. Allow access there.")),
			]
	}
}

const signIn = (body: string): GuideStep => ({ title: __("Sign in to Buzz"), body })

function cursorInstallLink(url: string) {
	const config = encodeURIComponent(btoa(JSON.stringify({ url })))
	return `cursor://anysphere.cursor-deeplink/mcp/install?name=buzz&config=${config}`
}

function vscodeInstallLink(url: string) {
	return `vscode:mcp/install?${encodeURIComponent(JSON.stringify({ name: "buzz", type: "http", url }))}`
}
