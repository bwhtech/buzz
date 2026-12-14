// The MCP Apps view side of the host connection: JSON-RPC 2.0 over postMessage.
// Spec: io.modelcontextprotocol/ui, 2026-01-26.

import { showLoading } from "./dom"

const PROTOCOL_VERSION = "2026-01-26"

export type Json = Record<string, any>

export interface ToolResult {
	content?: { type: string; text?: string }[]
	structuredContent?: Json
	isError?: boolean
}

export interface HostContext {
	theme?: "light" | "dark"
	styles?: { variables?: Record<string, string | undefined>; css?: { fonts?: string } }
	toolInfo?: { tool?: { name?: string } }
}

export interface CardHandlers {
	onInput?(args: Json): void
	onResult(result: ToolResult): void
}

type Pending = { resolve(value: any): void; reject(error: Error): void }

const pending = new Map<number, Pending>()
let hostContext: HostContext = {}
let nextId = 1
let sizeObserver: ResizeObserver | undefined

function post(message: Json) {
	window.parent.postMessage({ jsonrpc: "2.0", ...message }, "*")
}

function request(method: string, params: Json): Promise<any> {
	const id = nextId++
	post({ id, method, params })
	return new Promise((resolve, reject) => pending.set(id, { resolve, reject }))
}

function settle(message: Json) {
	const call = pending.get(message.id)
	pending.delete(message.id)
	if (message.error) call?.reject(new Error(message.error.message))
	else call?.resolve(message.result)
}

// Cards keep Buzz's colours but take the host's fonts: the host's sandbox serves them,
// while a font inlined in the card would need a font-src the default policy lacks.
function applyTheme(context?: HostContext) {
	const root = document.documentElement
	if (context?.theme) root.dataset.theme = context.theme
	for (const [name, value] of Object.entries(context?.styles?.variables ?? {})) {
		if (name.startsWith("--font-") && value) root.style.setProperty(name, value)
	}
	const fonts = context?.styles?.css?.fonts
	if (!fonts) return
	const style = document.getElementById("host-fonts")
	if (style) style.textContent = fonts
	else
		document.head.append(
			Object.assign(document.createElement("style"), { id: "host-fonts", textContent: fonts }),
		)
}

function handle(message: Json, handlers: CardHandlers) {
	const { method, params = {} } = message
	if (method === "ui/notifications/tool-input") handlers.onInput?.(params.arguments ?? {})
	else if (method === "ui/notifications/tool-result") handlers.onResult(params)
	else if (method === "ui/notifications/tool-cancelled") showLoading("Cancelled")
	else if (method === "ui/notifications/host-context-changed") {
		hostContext = { ...hostContext, ...params }
		applyTheme(params)
	} else if (method === "ui/resource-teardown") {
		sizeObserver?.disconnect()
		post({ id: message.id, result: {} })
	} else if ("id" in message)
		post({ id: message.id, error: { code: -32601, message: "Method not found" } })
}

// The body, not the document: the document is at least as tall as the host's frame,
// so measuring it would let a card grow but never shrink.
function reportSize() {
	let height = 0
	sizeObserver = new ResizeObserver(() => {
		const next = Math.ceil(document.body.getBoundingClientRect().height)
		if (next === height) return
		height = next
		post({ method: "ui/notifications/size-changed", params: { height } })
	})
	sizeObserver.observe(document.body)
}

export async function connect(name: string, handlers: CardHandlers): Promise<void> {
	window.addEventListener("message", (event) => {
		const message = event.data
		if (event.source !== window.parent || message?.jsonrpc !== "2.0") return
		if ("method" in message) handle(message, handlers)
		else settle(message)
	})
	const result = await request("ui/initialize", {
		appInfo: { name, version: "1.0.0" },
		appCapabilities: { availableDisplayModes: ["inline"] },
		protocolVersion: PROTOCOL_VERSION,
	})
	hostContext = result?.hostContext ?? {}
	applyTheme(hostContext)
	post({ method: "ui/notifications/initialized", params: {} })
	reportSize()
}

// The tool whose call opened this card, when the host says.
export function toolName(): string | undefined {
	return hostContext.toolInfo?.tool?.name
}

// A refused or failed call comes back as an error result, so cards handle one shape.
export async function callTool(name: string, args: Json): Promise<ToolResult> {
	try {
		return await request("tools/call", { name, arguments: args })
	} catch (error) {
		return { isError: true, content: [{ type: "text", text: (error as Error).message }] }
	}
}

// A host may decline to open the link; the card has nothing to do then.
export function openLink(url: string): Promise<unknown> {
	return request("ui/open-link", { url }).catch(() => undefined)
}
