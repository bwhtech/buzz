import { bannerPattern } from "./event_banner"
import { EventCountdown } from "./event_countdown"
import { mountHostCards } from "./event_host_card"
import { mountEventMobile } from "./event_mobile"
import { EventSchedule } from "./event_schedule"
import { mountVenueMaps, mountVenuePinMap } from "./venue_map"

// The public page's theme tokens, so each theme colours the same rings its own way.
const PAGE_COLOURS = { line: "var(--border)", surface: "var(--surface)" }

class EventBanner extends HTMLElement {
	static observedAttributes = ["seed"]

	connectedCallback() {
		this.draw()
	}

	attributeChangedCallback() {
		this.draw()
	}

	draw() {
		this.style.backgroundImage = bannerPattern(
			this.getAttribute("seed") || "Untitled",
			PAGE_COLOURS,
		)
	}
}

if (!customElements.get("event-banner")) customElements.define("event-banner", EventBanner)
if (!customElements.get("event-countdown")) customElements.define("event-countdown", EventCountdown)
if (!customElements.get("event-schedule")) customElements.define("event-schedule", EventSchedule)

mountVenueMaps()
mountVenuePinMap()
mountEventMobile()
mountHostCards()

// Tabs follow the URL hash, so #speakers links straight to that tab.
const tabs = [...document.querySelectorAll<HTMLInputElement>('input.tab-input[name="tab"]')]
const syncTabFromHash = () => {
	const key = location.hash.slice(1)
	const linkedTab = tabs.find((tab) => tab.id === `tab-${key}`)
	if (linkedTab) linkedTab.checked = true
}
syncTabFromHash()
addEventListener("hashchange", syncTabFromHash)
for (const tab of tabs) {
	tab.addEventListener("change", () => {
		history.replaceState(
			null,
			"",
			tab === tabs[0] ? location.pathname + location.search : `#${tab.id.slice(4)}`,
		)
	})
}
