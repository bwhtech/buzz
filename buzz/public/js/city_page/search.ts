// Search over the upcoming list: it joins the timeline's control row and filters cards and their day
// groups as you type, then fires "city-search" so the map can hide unlisted pins. ⌘K focuses it,
// Escape clears it.
const activePanel = () => document.querySelector<HTMLElement>("[data-panel]:not([hidden])")
const cards = () => [...(activePanel()?.querySelectorAll<HTMLElement>("[data-event-card]") ?? [])]

class CitySearch {
	private readonly box = document.querySelector<HTMLElement>("[data-search-box]")!
	private readonly input = this.box.querySelector<HTMLInputElement>("input")!
	private readonly empty = document.querySelector<HTMLElement>("[data-search-empty]")!

	constructor() {
		const controls = document.querySelector(".timeline-controls")
		if (!document.querySelector("[data-event-card]")) {
			this.box.hidden = true
			return
		}
		controls?.prepend(this.box)
		this.input.addEventListener("input", () => this.filter())
		for (const button of document.querySelectorAll("[data-tab]")) {
			button.addEventListener("click", () => this.filter())
		}
		document.addEventListener("keydown", (event) => this.onKey(event))
	}

	private filter() {
		const panel = activePanel()
		const visibleCards = cards()
		const query = this.input.value.trim().toLowerCase()
		for (const card of visibleCards) card.hidden = !card.textContent?.toLowerCase().includes(query)
		for (const group of panel?.querySelectorAll<HTMLElement>("[data-day-group]") ?? []) {
			group.hidden = !group.querySelector("[data-event-card]:not([hidden])")
		}
		this.empty.hidden = !query || visibleCards.some((card) => !card.hidden)
		document.dispatchEvent(new Event("city-search"))
	}

	private onKey(event: KeyboardEvent) {
		if ((event.metaKey || event.ctrlKey) && event.key === "k") {
			event.preventDefault()
			this.input.focus()
		}
		if (event.key === "Escape" && document.activeElement === this.input) {
			this.input.value = ""
			this.filter()
			this.input.blur()
		}
	}
}

export function wireSearch(): CitySearch {
	return new CitySearch()
}
