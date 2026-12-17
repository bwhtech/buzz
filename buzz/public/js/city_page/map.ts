// The hero map: a static picture of the city, centred on it and zoomed so the venues on every side
// fit, with one pin per venue. It fades out behind the text, so the camera frames the part above.
import maplibregl from "maplibre-gl"

import { findEventCard, scrollAndHighlight } from "../team_page/timeline"
import { type CityEvent, dayLabel, whenLabel } from "./format"
import { type PinCard, hovering } from "./pin_card"

// OpenFreeMap's hosted vector tiles: free, keyless and unmetered.
const MAP_STYLES = {
	dark: "https://tiles.openfreemap.org/styles/dark",
	light: "https://tiles.openfreemap.org/styles/positron",
}
// A venue further out (a ride to Nandi Hills) stays off the frame rather than shrink the city.
const FRAME_RADIUS_METRES = 30_000
const MAX_ZOOM = 12.5
const ZOOM_IN = 0.35
const TEXT_SHARE = 0.5

function mode(): "dark" | "light" {
	return document.documentElement.dataset.mode === "light" ? "light" : "dark"
}

// Events at the same spot share one pin, so none hides under another
function groupByVenue(events: CityEvent[]): CityEvent[][] {
	const groups = new Map<string, CityEvent[]>()
	for (const event of events) {
		if (!event.latitude || !event.longitude) continue
		const key = `${event.latitude.toFixed(4)},${event.longitude.toFixed(4)}`
		groups.set(key, [...(groups.get(key) || []), event])
	}
	return [...groups.values()]
}

// Listed: its card is not hidden by the list search, nor is the day group around it
const isListed = (route: string) => !findEventCard(route)?.closest("[hidden]")

export class CityMap {
	private readonly map: maplibregl.Map
	private readonly center: maplibregl.LngLat
	readonly pins = new Map<string, HTMLButtonElement>()

	constructor(
		private readonly element: HTMLElement,
		center: [number, number],
		private readonly events: CityEvent[],
		private readonly card: PinCard,
	) {
		this.center = new maplibregl.LngLat(...center)
		this.map = new maplibregl.Map({
			container: element,
			style: MAP_STYLES[mode()],
			center,
			zoom: 11,
			interactive: false,
			attributionControl: false,
		})
		// Top corner: the lower part of the map sits under the blurred wash
		this.map.addControl(new maplibregl.AttributionControl({ compact: true }), "top-right")
		this.map.on("style.load", () => this.keepCityLabel())
		this.map.once("load", () => {
			element.toggleAttribute("data-ready", true)
			// A compact credit still opens expanded on wide screens; start it folded to its ⓘ button
			element.querySelector(".maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show")
		})
		groupByVenue(events).forEach((group, index) => this.addPin(group, index))
		this.showListedPins()
		document.addEventListener("city-search", () => this.showListedPins())
		this.frame()
		addEventListener("resize", () => this.frame())
		// The header's theme toggle flips data-mode after load; the tiles follow it
		new MutationObserver(() => this.map.setStyle(MAP_STYLES[mode()], { diff: false })).observe(
			document.documentElement,
			{ attributes: true, attributeFilter: ["data-mode"] },
		)
	}

	// Each pin is mirrored through the centre, so an outlying venue widens the view evenly
	private frame() {
		const bounds = new maplibregl.LngLatBounds(this.center, this.center)
		for (const event of this.events) {
			if (!event.latitude || !event.longitude) continue
			const point = new maplibregl.LngLat(event.longitude, event.latitude)
			if (point.distanceTo(this.center) > FRAME_RADIUS_METRES) continue
			bounds.extend(point)
			bounds.extend([2 * this.center.lng - point.lng, 2 * this.center.lat - point.lat])
		}
		const padding = {
			top: 56,
			bottom: Math.round(this.element.clientHeight * TEXT_SHARE),
			left: 64,
			right: 64,
		}
		const fitted = this.map.cameraForBounds(bounds, { padding, maxZoom: MAX_ZOOM })?.zoom ?? 11
		this.map.jumpTo({ center: this.center, zoom: Math.min(fitted + ZOOM_IN, MAX_ZOOM), padding })
	}

	// The dark tiles drop big-city names past zoom 12, the zoom this map sits at; keep them like the light tiles do
	private keepCityLabel() {
		for (const layer of this.map.getStyle().layers) {
			if (layer.id.startsWith("place_city"))
				this.map.setLayerZoomRange(layer.id, layer.minzoom ?? 0, 24)
		}
	}

	private addPin(events: CityEvent[], index: number) {
		const [first] = events
		const pin = Object.assign(document.createElement("button"), {
			type: "button",
			className: "city-map-pin",
		})
		const label =
			events.length > 1
				? `${events.length} events at ${first.place}`
				: `${first.title}, ${whenLabel(first)}`
		pin.setAttribute("aria-label", label)
		pin.style.setProperty("--pin-index", String(index))
		if (events.length > 1) pin.dataset.count = String(events.length)
		const dot = document.createElement("span")
		dot.textContent = events.length > 1 ? String(events.length) : dayLabel(first.date)
		pin.append(dot)
		this.bindPin(pin, events)
		new maplibregl.Marker({ element: pin })
			.setLngLat([first.longitude!, first.latitude!])
			.addTo(this.map)
		for (const event of events) this.linkListCard(pin, event)
	}

	private bindPin(pin: HTMLButtonElement, events: CityEvent[]) {
		pin.addEventListener("pointerenter", () => hovering.matches && this.card.openSoon(pin, events))
		pin.addEventListener("pointerleave", () => hovering.matches && this.card.closeSoon())
		pin.addEventListener(
			"focus",
			() => pin.matches(":focus-visible") && this.card.open(pin, events),
		)
		// Hover already shows the card, so a click jumps to the event in the list; on touch the first tap shows the card
		pin.addEventListener("click", () => {
			if (!hovering.matches && !this.card.isShowing(pin)) return this.card.open(pin, events)
			this.card.close()
			const listCard = findEventCard(events[0].route)
			if (listCard) scrollAndHighlight(listCard)
		})
	}

	// A pin shows while any of its events is still listed, so it follows the list search
	private showListedPins() {
		for (const pin of new Set(this.pins.values())) pin.hidden = true
		for (const [route, pin] of this.pins) if (isListed(route)) pin.hidden = false
	}

	// Hovering an event in the list lights up its pin
	private linkListCard(pin: HTMLButtonElement, event: CityEvent) {
		this.pins.set(event.route, pin)
		const listCard = findEventCard(event.route)
		listCard?.addEventListener("pointerenter", () => pin.toggleAttribute("data-active", true))
		listCard?.addEventListener("pointerleave", () => pin.removeAttribute("data-active"))
	}
}
