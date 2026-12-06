// Opens a venue's locations in a sheet beside an interactive map. The map's bundle loads on
// the first open, so pages that never open it never pay for it. A single venue's small map
// loads the same bundle once it nears the viewport.

export interface LocationsMapView {
	resize(): void
}

type MountLocationsMap = (dialog: HTMLDialogElement) => LocationsMapView
type MountVenuePinMap = (element: HTMLElement) => void

declare global {
	interface Window {
		mountLocationsMap?: MountLocationsMap
		mountVenuePinMap?: MountVenuePinMap
	}
}

function load(element: HTMLScriptElement | HTMLLinkElement): Promise<void> {
	return new Promise((resolve, reject) => {
		element.addEventListener("load", () => resolve())
		element.addEventListener("error", () => reject(new Error("The map failed to load")))
		document.head.append(element)
	})
}

let mapBundle: Promise<void> | null = null

// The script and style URLs ride on the element as data-map-script and data-map-style.
function loadMapBundle(element: HTMLElement): Promise<void> {
	if (mapBundle) return mapBundle
	const script = Object.assign(document.createElement("script"), { src: element.dataset.mapScript })
	const style = Object.assign(document.createElement("link"), {
		rel: "stylesheet",
		href: element.dataset.mapStyle,
	})
	mapBundle = Promise.all([load(script), load(style)]).then(() => undefined)
	mapBundle.catch(() => {
		mapBundle = null
	})
	return mapBundle
}

// Emails and the dashboard link here to open the locations straight away.
const LOCATIONS_HASH = "#locations"

class VenueMapDialog {
	private view: LocationsMapView | null = null

	constructor(
		private readonly dialog: HTMLDialogElement,
		triggers: HTMLElement[],
	) {
		for (const trigger of triggers) trigger.addEventListener("click", () => this.open())
		// A click on the backdrop lands on the dialog itself, outside the sheet.
		this.dialog.addEventListener("click", (click) => {
			if (click.target === this.dialog) this.dialog.close()
		})
		window.addEventListener("hashchange", () => this.openFromHash())
		this.openFromHash()
	}

	openFromHash() {
		if (window.location.hash === LOCATIONS_HASH && !this.dialog.open) this.open()
	}

	open() {
		this.dialog.showModal()
		if (this.view) {
			this.view.resize()
			return
		}
		// A venue with no coordinates has no map; its list stands on its own.
		if (!this.dialog.dataset.mapScript) return
		// Without the map (offline, or no WebGL) the list of locations still stands on its own.
		loadMapBundle(this.dialog)
			.then(() => {
				this.view = (window.mountLocationsMap as MountLocationsMap)(this.dialog)
			})
			.catch(() =>
				this.dialog.querySelector("[data-venue-map-canvas]")?.toggleAttribute("data-failed", true),
			)
	}
}

export function mountVenueMaps(): VenueMapDialog | null {
	const dialog = document.querySelector<HTMLDialogElement>("#venue-locations")
	if (!dialog) return null
	return new VenueMapDialog(dialog, [...document.querySelectorAll<HTMLElement>("[data-venue-map]")])
}

// Like the iframe it stands in for, the map waits until it is about to scroll into view.
export function mountVenuePinMap(): IntersectionObserver | null {
	const element = document.querySelector<HTMLElement>("[data-venue-pin]")
	if (!element) return null
	const observer = new IntersectionObserver(
		(entries) => {
			if (!entries.some((entry) => entry.isIntersecting)) return
			observer.disconnect()
			// Without the map (offline, or no WebGL) the venue's name and address still stand.
			loadMapBundle(element)
				.then(() => window.mountVenuePinMap?.(element))
				.catch(() => element.toggleAttribute("data-failed", true))
		},
		{ rootMargin: "200px" },
	)
	observer.observe(element)
	return observer
}
