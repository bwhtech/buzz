// The card a map pin opens: one row per event at that spot, with the listing's date badge.
// Hover opens it after a short pause; once open, the next pin swaps it in place.
import { type CityEvent, dayNumber, escapeHtml, monthLabel, whenLabel } from "./format"

const OPEN_DELAY = 150
const CLOSE_DELAY = 120
const MAX_ROWS = 3
const PLACE_ICON =
	'<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/></svg>'

export const hovering = matchMedia("(hover: hover) and (pointer: fine)")

function badge(event: CityEvent): string {
	return `<span class="date-badge" data-size="sm" aria-hidden="true"><span class="date-badge-month">${monthLabel(event.date)}</span><span class="date-badge-day">${dayNumber(event.date)}</span></span>`
}

function row(event: CityEvent): string {
	const live = event.is_live
		? '<span class="event-card-live"><span class="live-dot"></span>Live</span>'
		: ""
	const when = `<span class="city-pin-card-meta">${live}<span>${escapeHtml(whenLabel(event))}</span></span>`
	const place = event.place
		? `<span class="city-pin-card-meta">${PLACE_ICON}<span dir="auto">${escapeHtml(event.place)}</span></span>`
		: ""
	const title = escapeHtml(event.place ? `${event.title} · ${event.place}` : event.title)
	return `<a class="city-pin-card-row" href="${escapeHtml(event.url)}" title="${title}">${badge(event)}<span class="city-pin-card-body"><span class="city-pin-card-title" dir="auto">${escapeHtml(event.title)}</span>${when}${place}</span></a>`
}

function markup(events: CityEvent[]): string {
	const more = events.length - MAX_ROWS
	const rest =
		more > 0 ? `<span class="city-pin-card-more">${escapeHtml(`+${more} more`)}</span>` : ""
	return events.slice(0, MAX_ROWS).map(row).join("") + rest
}

export class PinCard {
	private activePin: HTMLElement | null = null
	private openTimer = 0
	private closeTimer = 0

	constructor(private readonly card: HTMLElement) {
		card.addEventListener("pointerenter", () => clearTimeout(this.closeTimer))
		card.addEventListener("pointerleave", () => hovering.matches && this.closeSoon())
		card.addEventListener("focusout", (event) => {
			const next = event.relatedTarget as Element | null
			if (!next?.closest(".city-map-pin, [data-pin-card]")) this.close()
		})
		document.addEventListener("keydown", (event) => event.key === "Escape" && this.close())
		document.addEventListener("click", (event) => {
			const target = event.target as Element
			if (!hovering.matches && !target.closest(".city-map-pin, [data-pin-card]")) this.close()
		})
		addEventListener("resize", () => this.close())
	}

	get isOpen(): boolean {
		return this.card.hasAttribute("data-open")
	}

	isShowing(pin: HTMLElement): boolean {
		return this.activePin === pin
	}

	// After a pause on the first hover; at once when another card is already open
	openSoon(pin: HTMLElement, events: CityEvent[]) {
		clearTimeout(this.closeTimer)
		clearTimeout(this.openTimer)
		if (this.isOpen) this.open(pin, events)
		else this.openTimer = window.setTimeout(() => this.open(pin, events), OPEN_DELAY)
	}

	open(pin: HTMLElement, events: CityEvent[]) {
		clearTimeout(this.closeTimer)
		const instant = this.isOpen
		this.card.innerHTML = markup(events)
		this.card.toggleAttribute("data-instant", instant)
		this.card.inert = false
		this.setActivePin(pin)
		this.place(pin)
		if (instant) this.card.toggleAttribute("data-open", true)
		else
			requestAnimationFrame(() =>
				requestAnimationFrame(() => this.card.toggleAttribute("data-open", true)),
			)
	}

	close() {
		clearTimeout(this.openTimer)
		this.card.removeAttribute("data-instant")
		this.card.removeAttribute("data-open")
		this.card.inert = true
		this.setActivePin(null)
	}

	closeSoon() {
		clearTimeout(this.openTimer)
		clearTimeout(this.closeTimer)
		this.closeTimer = window.setTimeout(() => this.close(), CLOSE_DELAY)
	}

	private setActivePin(pin: HTMLElement | null) {
		this.activePin?.removeAttribute("data-active")
		this.activePin = pin
		pin?.setAttribute("data-active", "")
	}

	// Above the pin unless that runs off the top and there is more room below; never past the sides
	private place(pin: HTMLElement) {
		const parent = this.card.offsetParent as HTMLElement
		const box = parent.getBoundingClientRect()
		const dot = (pin.firstElementChild as HTMLElement).getBoundingClientRect()
		const x = dot.left + dot.width / 2 - box.left
		const y = dot.top + dot.height / 2 - box.top
		const gap = dot.height / 2 + 12
		const { offsetWidth: width, offsetHeight: height } = this.card
		const side = y - gap - height >= 8 || y > box.height / 2 ? "top" : "bottom"
		const left = Math.max(8, Math.min(x - width / 2, box.width - width - 8))
		this.card.dataset.side = side
		this.card.style.left = `${left}px`
		this.card.style.top = `${side === "top" ? y - gap - height : y + gap}px`
		this.card.style.setProperty("--arrow-x", `${x - left}px`)
	}
}
