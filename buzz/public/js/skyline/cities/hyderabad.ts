import type { CityArt, Drawing } from "../drawing"

const city: CityArt = {
	// Charminar
	city: "Hyderabad",
	width: 79,
	height: 108,
	draw(d) {
		d.pair(13, (x) => minaret(d, x, 62, 7, 20))
		d.wall(0, 0, 79, 2)
		d.wall(0, 2, 53, 62)
		d.gate(0, 2, 25, 35, "pointed", 4)
		// The clock over the arch
		d.roundel(0, 40, 7)
		d.ledge(0, 47, 57, 2)
		d.row(7, 7, (x) => d.hollow(x, 50, 5, 8))
		d.ledge(0, 59, 57, 2)
		d.row(13, 4, (x) => d.hollow(x, 62, 3, 4, "round"))
		d.wall(0, 66, 53, 2)
		d.row(14, 4, (x) => d.dot(x, 68))
		d.pair(31, (x) => minaret(d, x, 2, 11, 80))
	},
}

export default city

function minaret(d: Drawing, x: number, y: number, width: number, height: number) {
	d.drum(x, y, width - 2, height)
	for (let ring = y + height - 18; ring > y + 8; ring -= 16) d.ledge(x, ring, width, 2)
	d.ledge(x, y + height, width + 2, 2)
	d.drum(x, y + height + 2, width - 4, 5)
	d.dome(x, y + height + 7, width - 2, width - 2, "onion")
	d.post(x, y + height + width + 4, 5)
}
