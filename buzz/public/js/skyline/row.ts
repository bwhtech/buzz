// Where the cities stand along the ground, in art pixels.
const GAP = 10
// How much wider a gap may grow to fill a wide screen
const SPREAD = 14
const MARGIN = 8

export interface Place {
	left: number
	width: number
}

export interface Gap {
	from: number
	to: number
	/** Follows the city to the right of the gap, so its trees stay the same on every screen. */
	seed: number
}

const lengthOf = (widths: number[]) => widths.reduce((total, width) => total + width + GAP, -GAP)

/** As many whole cities as fit, spread around the middle. At least one, however narrow it gets. */
export function placeCities(widths: number[], available: number): Place[] {
	let fits = 0
	while (fits < widths.length && lengthOf(widths.slice(0, fits + 1)) <= available - MARGIN) fits++
	const shown = widths.slice(0, Math.max(fits, 1))
	const spare = Math.max(available - lengthOf(shown), 0)
	const extra = Math.min(Math.floor(spare / (shown.length + 1)), SPREAD)
	let left = Math.round((available - lengthOf(shown) - extra * (shown.length - 1)) / 2)
	return shown.map((width) => {
		const place = { left, width }
		left += width + GAP + extra
		return place
	})
}

/** The stretches of ground no city stands on, both ends included. */
export function gapsBetween(places: Place[], available: number): Gap[] {
	const gaps: Gap[] = []
	let from = 0
	places.forEach(({ left, width }, index) => {
		gaps.push({ from, to: left, seed: index + 3 })
		from = left + width
	})
	gaps.push({ from, to: available, seed: 1 })
	return gaps.filter((gap) => gap.to > gap.from)
}
