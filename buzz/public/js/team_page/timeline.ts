import { reducedMotion } from "./page_data"

const pills = [...document.querySelectorAll<HTMLButtonElement>("[data-tab-buttons] .es-pill")]

export function activePanel(): string {
	return pills.find((pill) => pill.dataset.state === "active")?.dataset.tab || "upcoming"
}

export function showPanel(name: string) {
	for (const pill of pills) {
		const active = pill.dataset.tab === name
		pill.dataset.state = active ? "active" : "inactive"
		pill.setAttribute("aria-checked", String(active))
		pill.tabIndex = active ? 0 : -1
	}
	for (const panel of document.querySelectorAll<HTMLElement>("[data-panel]")) {
		panel.hidden = panel.dataset.panel !== name
	}
}

// Arrow keys move within the group they started in, as a radiogroup expects.
function moveFocus(from: HTMLButtonElement, offset: number) {
	const group = pills.filter((pill) => pill.parentElement === from.parentElement)
	const next = group[(group.indexOf(from) + offset + group.length) % group.length]
	showPanel(next.dataset.tab || "")
	next.focus()
}

// `onChoose` runs only when the viewer picks a tab, not when the page switches one itself.
export function wireTabs(onChoose?: () => void) {
	for (const pill of pills) {
		pill.addEventListener("click", () => {
			showPanel(pill.dataset.tab || "")
			onChoose?.()
		})
		pill.addEventListener("keydown", (event) => {
			if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return
			moveFocus(pill, event.key === "ArrowRight" ? 1 : -1)
			onChoose?.()
		})
	}
}

export function findEventCard(route: string): HTMLElement | null {
	return document.querySelector<HTMLElement>(`[data-event-route="${CSS.escape(route)}"]`)
}

// A brief ring, so the eye lands on what a pin pointed at.
export function scrollAndHighlight(element: HTMLElement) {
	element.scrollIntoView({ behavior: reducedMotion.matches ? "auto" : "smooth", block: "center" })
	element.classList.remove("is-highlighted")
	// Reading a size flushes styles, so adding the class again restarts the ring.
	void element.offsetWidth
	element.classList.add("is-highlighted")
}
