import type { CityArt, Drawing } from "../drawing"

const city: CityArt = {
	// Vidhana Soudha
	city: "Bengaluru",
	aliases: ["Bangalore"],
	width: 175,
	height: 86,
	draw(d) {
		d.wall(0, 0, 175, 2)
		d.wall(0, 2, 169, 4)
		d.rule(0, 2, 171)
		d.wall(0, 6, 163, 34)
		// The long colonnade
		d.pair(49, (x) => {
			d.row(5, 7, (dx) => d.hollow(x + dx, 9, 5, 18, "round"))
			d.row(5, 7, (dx) => d.hollow(x + dx, 32, 3, 4, "flat"))
		})
		d.ledge(0, 29, 165, 1)
		d.ledge(0, 39, 167, 3)
		d.pair(76, (x) => {
			d.wall(x, 6, 13, 38, 1, { edge: true })
			d.hollow(x, 12, 5, 13, "round")
			d.hollow(x, 32, 3, 5, "flat")
			d.ledge(x, 43, 17, 2)
			pavilion(d, x, 45, 11)
		})
		// The porch, its columns and the steps up to it
		d.wall(0, 6, 57, 42, 1, { edge: true })
		d.row(7, 7, (x) => d.hollow(x, 10, 5, 28, "flat"))
		d.ledge(0, 40, 61, 3)
		d.wall(0, 43, 53, 5)
		d.row(12, 4, (x) => d.dot(x, 45))
		d.ledge(0, 47, 57, 3)
		for (let step = 0; step < 4; step++) {
			d.wall(0, step * 2, 65 - step * 4, 2)
			// The lowest step meets the ground, which has a line of its own
			if (step) d.rule(0, step * 2, 65 - step * 4)
		}
		d.pair(22, (x) => pavilion(d, x, 50, 7))
		d.wall(0, 50, 31, 3)
		d.drum(0, 53, 25, 7)
		d.row(5, 5, (x) => d.hollow(x, 54, 3, 4, "flat"))
		d.ledge(0, 60, 29, 1)
		d.dome(0, 61, 27, 15)
		d.drum(0, 76, 5, 3)
		d.post(0, 79, 6)
	},
}

export default city

function pavilion(d: Drawing, x: number, y: number, width: number) {
	d.wall(x, y, width, 4)
	d.row(Math.floor(width / 4), 4, (dx) => d.hollow(x + dx, y, 1, 3, "flat"))
	d.ledge(x, y + 4, width + 2, 1)
	d.dome(x, y + 5, width, Math.round(width * 0.6))
	d.post(x, y + 5 + Math.round(width * 0.6), 3)
}
