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

// Inline markup rather than an <img>, so no host image policy can hide it.
function logoMark(): HTMLElement {
	const mark = h("span", { class: "logo", "aria-hidden": "true" })
	mark.innerHTML = logo // the bundled logo file, never tool data
	return mark
}

// The small source line on top of every card, with the status on the right.
export function caption(label: string, statusBadge?: Child): HTMLElement {
	return h(
		"header",
		{ class: "caption" },
		logoMark(),
		h("span", {}, `Buzz · ${label}`),
		statusBadge && h("span", { class: "status" }, statusBadge),
	)
}

// A coloured dot and a word; tone is ok, warn, info or muted.
export function status(label: string, tone = "muted"): HTMLElement {
	return h("span", { class: `dot ${tone}` }, label)
}

export function span(className: string, ...children: Child[]): HTMLElement {
	return h("span", { class: className }, ...children)
}

export function title(text: string): HTMLElement {
	return h("h2", {}, text)
}

// Label–value pairs; pairs with no value are left out.
export function fields(pairs: [string, Child | Child[]][]): HTMLElement {
	const dl = h("dl", { class: "fields" })
	for (const [label, value] of pairs)
		if (value) dl.append(h("dt", {}, label), h("dd", {}, ...[value].flat()))
	return dl
}

// One list row: what it is on the left, its numbers or status on the right.
export function item(start: Child | Child[], ...end: Child[]): HTMLElement {
	const head = h("span", {}, ...[start].flat())
	return h("div", { class: "item" }, head, h("span", { class: "end" }, ...end))
}

export function list(items: HTMLElement[]): HTMLElement | null {
	staggerAll(items)
	return items.length ? h("div", { class: "list" }, ...items) : null
}

export function meter(part: number, whole: number): HTMLElement {
	const width = whole ? Math.max(0, Math.min(100, (part / whole) * 100)) : 0
	return h("span", { class: "meter" }, h("i", { style: `width:${width}%` }))
}

// Entrance order for a card's parts; the delays are uneven on purpose.
export function stagger<T extends Element>(element: T, delay: number): T {
	element.setAttribute("data-stagger", "")
	;(element as unknown as HTMLElement).style.setProperty("--d", `${delay}ms`)
	return element
}

export function staggerAll(elements: (Element | null)[], start = 40, step = 25) {
	elements.forEach((element, index) => element && stagger(element, start + index * step))
}

export function footer(note: string, ...actions: Child[]): HTMLElement | null {
	if (!note && !actions.some(Boolean)) return null
	return h("footer", { class: "actions" }, h("span", { class: "note" }, note), ...actions)
}

export function mount(head: HTMLElement, ...children: Child[]) {
	const root = document.getElementById("app") as HTMLElement
	root.replaceChildren(h("article", { class: "card" }, head, ...children))
}

export function showLoading(label: string) {
	mount(caption("Events"), h("div", { class: "loading" }, h("span", { class: "spinner" }), label))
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
	mount(caption("Events", status("Error", "warn")), h("div", { class: "error" }, message))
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
