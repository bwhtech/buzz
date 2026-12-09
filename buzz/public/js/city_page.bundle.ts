// A city page: the local clock, the card layout switch and search over the upcoming list.
// The hero map is its own bundle (city_map.bundle.ts), so these never wait on MapLibre.
import { wireSearch } from "./city_page/search"
import { wireCardLayout } from "./team_page/card_layout"
import { wireTabs } from "./team_page/timeline"

const CLOCK_INTERVAL = 15_000

function startClock(timeZone: string) {
	const clock = new Intl.DateTimeFormat(undefined, {
		timeZone,
		hour: "numeric",
		minute: "2-digit",
		timeZoneName: "short",
	})
	const tick = () => {
		for (const element of document.querySelectorAll("[data-local-time]"))
			element.textContent = clock.format(new Date())
	}
	tick()
	setInterval(tick, CLOCK_INTERVAL)
}

const city = JSON.parse(document.getElementById("city-page-data")?.textContent || "{}")
wireCardLayout("cover")
wireTabs()
wireSearch()
startClock(city.time_zone)
