// Search over the upcoming list: it joins the timeline's control row, filters cards and their day
// groups as you type, and hides a pin once none of its events match. ⌘K focuses it, Escape clears it.
const cards = () => [
	...document.querySelectorAll<HTMLElement>('[data-panel="upcoming"] [data-event-card]'),
]

class CitySearch {
	private readonly box = document.querySelector<HTMLElement>("[data-search-box]")!
	private readonly input = this.box.querySelector<HTMLInputElement>("input")!
	private readonly empty = document.querySelector<HTMLElement>("[data-search-empty]")!

	constructor(private readonly pins: Map<string, HTMLElement>) {
		const controls = document.querySelector(".timeline-controls")
		if (!cards().length) {
			this.box.hidden = true
			return
		}
		controls?.prepend(this.box)
		this.input.addEventListener("input", () => this.filter())
		document.addEventListener("keydown", (event) => this.onKey(event))
	}

	private filter() {
		const query = this.input.value.trim().toLowerCase()
		for (const card of cards()) card.hidden = !card.textContent?.toLowerCase().includes(query)
		for (const group of document.querySelectorAll<HTMLElement>(
			'[data-panel="upcoming"] [data-day-group]',
		)) {
			group.hidden = !group.querySelector("[data-event-card]:not([hidden])")
		}
		this.hideUnmatchedPins()
		this.empty.hidden = cards().some((card) => !card.hidden)
	}

	private hideUnmatchedPins() {
		const visible = new Set(
			cards()
				.filter((card) => !card.hidden)
				.map((card) => card.dataset.eventRoute),
		)
		const pins = new Set(this.pins.values())
		for (const pin of pins) pin.hidden = true
		for (const [route, pin] of this.pins) if (visible.has(route)) pin.hidden = false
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

export function wireSearch(pins: Map<string, HTMLElement>): CitySearch {
	return new CitySearch(pins)
}
