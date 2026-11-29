// A city page: the hero map with its pin cards, the local clock, and search over the upcoming list.
import { type CityEvent } from "./city_page/format"
import { CityMap } from "./city_page/map"
import { PinCard } from "./city_page/pin_card"
import { wireSearch } from "./city_page/search"
import { wireCardLayout } from "./team_page/card_layout"
import { readPageData } from "./team_page/page_data"

interface CityData {
	center: [number, number] | null
	time_zone: string
}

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

wireCardLayout("cover")
const city: CityData = JSON.parse(document.getElementById("city-page-data")?.textContent || "{}")
const events = (readPageData()?.upcoming || []) as CityEvent[]
const mapElement = document.querySelector<HTMLElement>("[data-city-map]")
const cardElement = document.querySelector<HTMLElement>("[data-pin-card]")
const map =
	city.center && mapElement && cardElement
		? new CityMap(mapElement, city.center, events, new PinCard(cardElement))
		: null
wireSearch(map?.pins || new Map())
startClock(city.time_zone)
