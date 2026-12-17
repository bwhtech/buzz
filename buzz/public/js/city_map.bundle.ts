// The city page's hero map. Split from city_page.bundle.ts and loaded at low priority: MapLibre is
// most of the page's weight, and the map is a picture that fades in when its tiles arrive.
import { type CityEvent } from "./city_page/format"
import { CityMap } from "./city_page/map"
import { PinCard } from "./city_page/pin_card"
import { readPageData } from "./team_page/page_data"

export function wireCityMap(): CityMap | null {
	const { center } = JSON.parse(document.getElementById("city-page-data")?.textContent || "{}")
	const mapElement = document.querySelector<HTMLElement>("[data-city-map]")
	const cardElement = document.querySelector<HTMLElement>("[data-pin-card]")
	if (!center || !mapElement || !cardElement) return null
	const events = (readPageData()?.upcoming || []) as CityEvent[]
	return new CityMap(mapElement, center, events, new PinCard(cardElement))
}

wireCityMap()
