import type { CityArt, Drawing } from "../drawing"

const city: CityArt = {
	// Gateway of India
	city: "Mumbai",
	aliases: ["Bombay"],
	width: 117,
	height: 88,
	draw(d) {
		d.wall(0, 0, 117, 2)
		d.wall(0, 2, 109, 50)
		d.rule(0, 2, 113)
		d.pair(35, (x) => {
			d.gate(x, 3, 15, 31, "pointed", 3)
			d.row(5, 4, (dx) => d.hollow(x + dx, 39, 1, 4, "flat"))
		})
		d.ledge(0, 47, 113, 3)
		d.row(27, 4, (x) => d.dot(x, 50))
		d.wall(0, 2, 45, 58, 1, { edge: true })
		d.gate(0, 3, 25, 42, "pointed", 4)
		d.ledge(0, 50, 47, 2)
		d.row(9, 4, (x) => d.hollow(x, 54, 1, 3, "flat"))
		d.ledge(0, 58, 49, 3)
		// The two turrets at the back stand lower and closer in
		d.pair(10, (x) => turret(d, x, 61, 7, 8))
		d.wall(0, 61, 13, 3)
		d.pair(20, (x) => turret(d, x, 61, 9, 11))
		d.pair(53, (x) => {
			d.drum(x, 49, 5, 6)
			d.dome(x, 55, 5, 4, "onion")
			d.post(x, 59, 2)
		})
	},
}

export default city

function turret(d: Drawing, x: number, y: number, width: number, height: number) {
	d.drum(x, y, width - 2, height)
	d.hollow(x, y + 2, 3, height - 4, "round")
	d.ledge(x, y + height, width, 1)
	d.dome(x, y + height + 1, width, width - 1, "onion")
	d.post(x, y + height + width, 4)
}
