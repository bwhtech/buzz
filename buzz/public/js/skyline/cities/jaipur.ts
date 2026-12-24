import type { CityArt, Drawing } from "../drawing"

const BAY = 13
const STOREY = 17

const city: CityArt = {
	// Hawa Mahal
	city: "Jaipur",
	width: 125,
	height: 98,
	draw(d) {
		d.wall(0, 0, 125, 2)
		d.wall(0, 2, 119, 18)
		d.row(9, BAY, (x) => d.hollow(x, 3, 7, 12))
		d.ledge(0, 19, 123, 2)
		// Each storey is the same bay repeated, two fewer every time. Top first, so lower domes stand in front.
		for (const [bays, floor] of [
			[3, 3],
			[5, 2],
			[7, 1],
			[9, 0],
		])
			storey(d, bays, 21 + floor * STOREY, floor)
	},
}

export default city

function storey(d: Drawing, bays: number, y: number, floor: number) {
	const width = bays * BAY + 2
	const hidden = floor ? 8 : 0
	d.wall(0, y - hidden, width, 12 + hidden, 0.67)
	d.row(bays, BAY, (x) => {
		d.drum(x, y, 11, 10)
		d.row(3, 3, (dx) => d.hollow(x + dx, y + 3, 1, 5, "flat"))
		d.rule(x, y + 1, 11)
		d.ledge(x, y + 9, 13, 1)
		d.dome(x, y + 10, 11, 5)
		d.post(x, y + 15, 3)
	})
}
