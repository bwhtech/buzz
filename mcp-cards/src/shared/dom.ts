import { type Json, type ToolResult } from "./bridge"
import logo from "./buzz-logo.svg?raw"

type Child = Node | string | null | undefined | false
type Attributes = Record<string, string>

// Text always goes in as text nodes: tool results carry names and answers other people wrote.
export function h(tag: string, attributes: Attributes = {}, ...children: Child[]): HTMLElement {
	const element = document.createElement(tag)
	for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value)
	for (const child of children) if (child) element.append(child)
	return element
}

// Icon paths are separate exports so each card bundles only the ones it draws.
export const ICON_CALENDAR =
	'<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>'
export const ICON_PIN =
	'<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/>'
export const ICON_VIDEO =
	'<path d="m22 8-6 4 6 4V8Z"/><rect x="2" y="6" width="14" height="12" rx="2"/>'
export const ICON_TICKET =
	'<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M13 5v2M13 17v2M13 11v2"/>'
export const ICON_EXTERNAL =
	'<path d="M15 3h6v6M10 14 21 3M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>'
export const ICON_ALERT = '<circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/>'
export const ICON_TAG =
	'<path d="M12.6 2.6A2 2 0 0 0 11.2 2H4a2 2 0 0 0-2 2v7.2a2 2 0 0 0 .6 1.4l8.7 8.7a2.4 2.4 0 0 0 3.4 0l6.6-6.6a2.4 2.4 0 0 0 0-3.4z"/><circle cx="7.5" cy="7.5" r=".5"/>'
export const ICON_USERS =
	'<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>'
export const ICON_TEXT = '<path d="M4 7V4h16v3M9 20h6M12 4v16"/>'
export const ICON_MAIL =
	'<rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-10 6L2 7"/>'
export const ICON_LINK =
	'<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>'
export const ICON_LIST = '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>'
export const ICON_PHONE =
	'<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.7a2 2 0 0 1-.5 2.1L8 9.8a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.7.7a2 2 0 0 1 1.7 2Z"/>'

// `path` is one of the ICON_* constants above, never tool data.
export function icon(path: string): SVGElement {
	const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg")
	svg.setAttribute("viewBox", "0 0 24 24")
	svg.setAttribute("class", "icon")
	svg.setAttribute("aria-hidden", "true")
	svg.innerHTML = path
	return svg as SVGElement
}

// Inline markup rather than an <img>, so no host image policy can hide it.
export function cardHead(): HTMLElement {
	const mark = h("span", { class: "logo", "aria-hidden": "true" })
	mark.innerHTML = logo // the bundled logo file, never tool data
	return h("header", { class: "card-head" }, mark, "Buzz Events")
}

// Entrance order for a card's parts; the delays are uneven on purpose.
export function stagger<T extends Element>(element: T, delay: number): T {
	element.setAttribute("data-stagger", "")
	;(element as unknown as HTMLElement).style.setProperty("--d", `${delay}ms`)
	return element
}

export function staggerAll(elements: (Element | null)[], start = 60, step = 30) {
	elements.forEach((element, index) => element && stagger(element, start + index * step))
}

export function pill(label: string, tone = ""): HTMLElement {
	return h("span", { class: tone ? `pill ${tone}` : "pill" }, label)
}

export function titleBlock(
	title: string,
	badge: HTMLElement | null,
	subtitle?: string | null,
): Child[] {
	return [
		stagger(h("div", { class: "card-title" }, h("h2", {}, title), badge), 0),
		subtitle ? stagger(h("p", { class: "card-sub" }, subtitle), 30) : null,
	]
}

export function footer(note: string, ...actions: Child[]): HTMLElement {
	return h("footer", { class: "card-foot" }, h("span", { class: "note" }, note), ...actions)
}

export function mount(...children: Child[]) {
	const root = document.getElementById("app") as HTMLElement
	root.replaceChildren(h("article", { class: "card" }, cardHead(), ...children))
}

export function showLoading(label: string) {
	mount(h("div", { class: "loading" }, h("span", { class: "spinner" }), label))
}

export function resultText(result: ToolResult): string {
	return result.content?.find((block) => block.type === "text")?.text ?? ""
}

// Tools that return a model rather than a dict arrive wrapped as {"result": ...}.
// Hosts that drop structuredContent still pass the JSON text block.
export function payload(result: ToolResult): Json | undefined {
	const content =
		result.structuredContent ?? (result.isError ? undefined : parseObject(resultText(result)))
	return content && "result" in content ? content.result : content
}

function parseObject(text: string): Json | undefined {
	try {
		const value = JSON.parse(text)
		return value && typeof value === "object" && !Array.isArray(value) ? value : undefined
	} catch {
		return undefined
	}
}

export function showError(result: ToolResult) {
	const message = resultText(result) || "Buzz could not finish this."
	mount(h("div", { class: "error" }, icon(ICON_ALERT), h("span", {}, message)))
}

// Buttons that change data run only on the user's click, then redraw from the tool's result.
export function actionButton(
	label: string,
	busyLabel: string,
	run: () => Promise<ToolResult>,
	done: (data: Json) => void,
): HTMLElement {
	const button = h("button", { class: "btn primary", type: "button" }, label) as HTMLButtonElement
	button.addEventListener("click", async () => {
		button.disabled = true
		button.textContent = busyLabel
		const result = await run()
		const data = payload(result)
		if (result.isError || !data) {
			button.replaceWith(
				h("span", { class: "foot-error" }, resultText(result) || "Buzz could not finish this."),
			)
			return
		}
		done(data)
	})
	return button
}

// Draws the card from a tool result, or its error.
export function onResult(render: (data: Json) => void) {
	return (result: ToolResult) => {
		const data = payload(result)
		if (result.isError || !data) showError(result)
		else render(data)
	}
}
