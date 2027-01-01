import type { CityArt, Drawing } from "../drawing"

const TIERS = [55, 49, 43, 39, 35, 31, 29]
const TIER = 9

const city: CityArt = {
	// Kapaleeshwarar Temple
	city: "Chennai",
	aliases: ["Madras"],
	width: 73,
	height: 106,
	draw(d) {
		d.wall(0, 0, 73, 2)
		d.wall(0, 2, 65, 20)
		d.pair(21, (x) => d.row(3, 7, (dx) => d.hollow(x + dx, 7, 3, 9, "round")))
		d.wall(0, 2, 19, 20, 1, { edge: true })
		d.hollow(0, 2, 11, 17, "flat")
		d.ledge(0, 21, 69, 2)
		TIERS.forEach((width, i) => tier(d, width, 23 + i * TIER))
		const top = 23 + TIERS.length * TIER
		d.wall(0, top, 25, 3)
		d.dome(0, top + 3, 31, 11)
		d.hollow(0, top + 3, 5, 5, "round")
		d.row(7, 4, (x) => d.post(x, top + 2 + Math.round(11 * Math.sqrt(1 - (x / 15.5) ** 2)), 5))
	},
}

export default city

/** A storey of niches with a figure in each, and a door in the middle. */
function tier(d: Drawing, width: number, y: number) {
	d.wall(0, y, width, TIER)
	const niches = Math.floor((width - 11) / 10)
	for (let i = 0; i < niches; i++) {
		d.pair(8 + i * 5, (x) => {
			d.hollow(x, y + 1, 3, 5, "round")
			d.put(x, y + 1, 1)
			d.put(x, y + 2, 1)
		})
	}
	d.hollow(0, y + 1, 5, 6, "round")
	d.ledge(0, y + TIER - 2, width + 3, 2)
}
