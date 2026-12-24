import type { CityArt } from "../drawing"
import { madeUpCity } from "../made_up_city"
import bengaluru from "./bengaluru"
import chennai from "./chennai"
import hyderabad from "./hyderabad"
import jaipur from "./jaipur"
import kochi from "./kochi"
import kolkata from "./kolkata"
import mumbai from "./mumbai"
import newDelhi from "./new_delhi"
import pune from "./pune"

// To add a city: one file next to these, and one line here.
const DRAWN: CityArt[] = [
	bengaluru,
	chennai,
	hyderabad,
	jaipur,
	kochi,
	kolkata,
	mumbai,
	newDelhi,
	pune,
]

const key = (name: string) => name.normalize("NFKC").trim().toLowerCase()
const BY_NAME = new Map(
	DRAWN.flatMap((art) => [art.city, ...(art.aliases ?? [])].map((name) => [key(name), art])),
)

export interface RowCity {
	art: CityArt
	/** Where the city is in the list of names, or -1 for a drawn city the list does not name. */
	index: number
}

/**
 * Every drawn city, the named ones first, then a made-up skyline for each named city nobody has
 * drawn. A second spelling of a drawn city gets no place, so no monument stands twice.
 */
export function cityRow(names: string[]): RowCity[] {
	const drawn = new Map<CityArt, number>()
	const madeUp: RowCity[] = []
	names.map(key).forEach((name, index) => {
		const art = BY_NAME.get(name)
		if (!art) madeUp.push({ art: madeUpCity(name), index })
		else if (!drawn.has(art)) drawn.set(art, index)
	})
	for (const art of DRAWN) if (!drawn.has(art)) drawn.set(art, -1)
	return [...Array.from(drawn, ([art, index]) => ({ art, index })), ...madeUp]
}
