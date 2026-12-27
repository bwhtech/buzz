// A team page: Upcoming / Past tabs, and with events, the map, country chips and calendar.
// The country chips and the calendar both narrow the list; applyFilters shows the result of the two.
import { MonthCalendar } from "./team_page/calendar"
import { wireCardLayout } from "./team_page/card_layout"
import { wireFollowRow } from "./team_page/follow_row"
import { TeamMap } from "./team_page/map"
import { EASE_OUT, readPageData, reducedMotion } from "./team_page/page_data"
import { activePanel, showPanel, wireTabs } from "./team_page/timeline"

wireCardLayout()
wireFollowRow()

const data = readPageData()
const mapElement = document.querySelector<HTMLElement>("[data-map]")
const map = data && mapElement ? new TeamMap(mapElement, data.upcoming) : null
const visitorTimeZone = Intl.DateTimeFormat().resolvedOptions().timeZone
const visitorCountry = data?.time_zone_countries[visitorTimeZone] || ""
const countryChips = [...document.querySelectorAll<HTMLButtonElement>("[data-country-filter]")]
const nearbyButton = document.querySelector<HTMLButtonElement>('[data-zoom-to="nearby"]')
const worldButton = document.querySelector<HTMLButtonElement>('[data-zoom-to="world"]')

const calendarElement = document.querySelector<HTMLElement>("[data-calendar]")
const calendar =
	data && calendarElement ? new MonthCalendar(calendarElement, data, toggleDate) : null

let country = ""
let date = ""
let tabBeforeDate = ""

function hasVisibleEvents(scope: Element): boolean {
	return Boolean(scope.querySelector("[data-event-card]:not([hidden])"))
}

function cardsOn(day: string): HTMLElement[] {
	return [...document.querySelectorAll<HTMLElement>(`[data-day="${day}"] [data-event-card]`)]
}

function isInCountry(card: HTMLElement): boolean {
	return !country || card.dataset.country === country
}

// Hides what the country and the date leave out. Cards fade in only for a pointer.
function applyFilters(withPointer = false) {
	for (const chip of countryChips) {
		chip.setAttribute("aria-pressed", String(chip.dataset.countryFilter === country))
	}
	nearbyButton?.setAttribute("aria-pressed", String(Boolean(country) && country === visitorCountry))
	worldButton?.setAttribute("aria-pressed", String(!country))
	for (const group of document.querySelectorAll<HTMLElement>("[data-day-group]")) {
		const offDate = Boolean(date) && group.dataset.day !== date
		for (const card of group.querySelectorAll<HTMLElement>("[data-event-card]")) {
			card.hidden = offDate || !isInCountry(card)
		}
		group.hidden = !hasVisibleEvents(group)
	}
	// A panel with no events at all already says so; this note is for one the filter emptied.
	for (const note of document.querySelectorAll<HTMLElement>("[data-filter-empty]")) {
		const panel = note.parentElement!
		note.hidden = !country || hasVisibleEvents(panel) || !panel.querySelector("[data-event-card]")
	}
	map?.filterByCountry(country)
	calendar?.showPicked(date)
	showDayChip()
	if (withPointer) fadeInCards()
}

function fadeInCards() {
	const from = { opacity: 0, transform: reducedMotion.matches ? "none" : "translateY(4px)" }
	for (const card of document.querySelectorAll(
		"[data-panel]:not([hidden]) [data-event-card]:not([hidden])",
	)) {
		// A big community has hundreds; only the ones on screen are worth animating
		if (card.getBoundingClientRect().top > innerHeight) break
		card.animate([from, { opacity: 1, transform: "none" }], { duration: 180, easing: EASE_OUT })
	}
}

// Today can have events under both tabs; Upcoming wins when it has any.
function showTabWithEvents() {
	const shown = ["upcoming", "past"].find((name) =>
		hasVisibleEvents(document.querySelector(`[data-panel="${name}"]`)!),
	)
	if (shown) showPanel(shown)
}

function filterByCountry(next: string, withPointer = false) {
	country = next
	if (!date) return applyFilters(withPointer)
	if (!cardsOn(date).some(isInCountry)) return clearDate(withPointer)
	applyFilters(withPointer)
	if (!hasVisibleEvents(document.querySelector(`[data-panel="${activePanel()}"]`)!)) {
		showTabWithEvents()
	}
}

function toggleDate(day: string, withPointer: boolean) {
	if (day === date) return clearDate(withPointer)
	if (!date) tabBeforeDate = activePanel()
	date = day
	if (!cardsOn(day).some(isInCountry)) country = ""
	applyFilters()
	showTabWithEvents()
	if (withPointer) fadeInCards()
	scrollToList(withPointer)
}

// `restoreTab` is false when the viewer is choosing a tab themselves.
function clearDate(withPointer: boolean, restoreTab = true) {
	if (!date) return
	date = ""
	if (restoreTab) showPanel(tabBeforeDate)
	applyFilters(withPointer)
}

// Made here, so pages without a calendar do not carry it.
const dayChip = document.createElement("button")

function addDayChip() {
	Object.assign(dayChip, { type: "button", className: "es-button timeline-day-chip", hidden: true })
	dayChip.dataset.variant = "subtle"
	dayChip.dataset.size = "md"
	document.querySelector(".timeline-controls")?.after(dayChip)
	dayChip.addEventListener("click", (event) => {
		clearDate(event.detail > 0)
		calendar?.focusDay()
	})
}

function showDayChip() {
	dayChip.hidden = !date
	if (!date) return
	// The list's own wording for the day, so the two never disagree
	const heading = document.querySelector(`[data-day="${date}"] .team-day-heading`)!
	const label = heading.firstChild!.textContent!
	const cross = Object.assign(document.createElement("span"), { textContent: "✕" })
	cross.setAttribute("aria-hidden", "true")
	dayChip.replaceChildren(label, cross)
	dayChip.setAttribute("aria-label", calendarElement!.dataset.clear!.replace("{0}", label))
}

// On a phone the calendar sits above the list. The /community preview must stay put.
function scrollToList(withPointer: boolean) {
	if (calendarElement!.closest(".preview-window")) return
	const { top } = dayChip.getBoundingClientRect()
	const covered = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0
	if (top >= covered && top < innerHeight - 120) return
	const smooth = withPointer && !reducedMotion.matches
	dayChip.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "start" })
}

function closeOnEscape(event: KeyboardEvent) {
	if (event.key !== "Escape" || !date) return
	const fromChip = event.currentTarget === dayChip
	clearDate(false)
	if (fromChip) calendar?.focusDay()
}

wireTabs(() => clearDate(false, false))
for (const chip of countryChips) {
	chip.addEventListener("click", (event) =>
		filterByCountry(chip.dataset.countryFilter || "", event.detail > 0),
	)
}
for (const [button, target] of [
	[nearbyButton, visitorCountry],
	[worldButton, ""],
] as const) {
	button?.addEventListener("click", (event) => filterByCountry(target, event.detail > 0))
}
if (nearbyButton) nearbyButton.disabled = !visitorCountry
for (const card of document.querySelectorAll<HTMLElement>("[data-event-card]")) {
	card.addEventListener("pointerenter", () => map?.highlightEvent(card.dataset.eventRoute || null))
	card.addEventListener("pointerleave", () => map?.highlightEvent(null))
}
// Capture, so a card the date hid is back before its pin looks for it.
mapElement?.addEventListener(
	"click",
	(event) => {
		if (!date || !(event.target as Element).closest(".team-map-pin")) return
		clearDate(false, false)
		// Pins are upcoming events only
		showPanel("upcoming")
	},
	true,
)
if (calendar) {
	addDayChip()
	calendar.render()
	for (const element of [calendarElement!, dayChip]) {
		element.addEventListener("keydown", closeOnEscape)
	}
}
if (data && countryChips.length) filterByCountry(visitorCountry)
