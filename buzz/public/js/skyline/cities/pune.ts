import type { CityArt, Drawing } from "../drawing"

const city: CityArt = {
	// Shaniwar Wada
	city: "Pune",
	aliases: ["Poona"],
	width: 145,
	height: 82,
	draw(d) {
		d.wall(0, 0, 145, 2)
		d.wall(0, 2, 141, 28, 0.92)
		battlements(d, 0, 30, 141)
		d.wall(0, 2, 53, 44)
		d.wall(0, 6, 33, 34, 0.82, { edge: true })
		d.rule(0, 39, 33)
		d.hollow(0, 2, 21, 32)
		// The studded doors
		d.row(4, 4, (x) => {
			for (let y = 6; y < 22; y += 4) d.put(x, y, 0.75)
		})
		d.ledge(0, 45, 55, 2)
		// The wooden gallery over the gate
		d.wall(0, 47, 45, 10)
		d.row(5, 8, (x) => d.hollow(x, 48, 5, 8, "round"))
		for (let i = 0; i < 6; i++) d.wall(0, 57 + i, 51 - i * 4, 1, 0.9 - i * 0.05)
		d.rule(0, 57, 53)
		d.pair(40, (x) => {
			d.drum(x, 2, 31, 40)
			d.ledge(x, 38, 33, 2)
			battlements(d, x, 42, 31, true)
			d.row(3, 8, (dx) => d.hollow(x + dx, 26, 1, 6, "flat"))
		})
		d.post(0, 63, 17)
		d.each(
			5,
			73,
			9,
			6,
			(x, y, dx, row) => Math.abs(row - 2.5) < 3 - Math.max(dx, 0) * 0.5 && d.dot(x, y),
		)
	},
}

export default city

function battlements(d: Drawing, middle: number, y: number, width: number, isRound = false) {
	d.each(middle, y, width, 4, (x, py, dx, row) => {
		if ((((dx + 200) % 6) + 6) % 6 > (row > 2 ? 2 : 3)) return
		d.put(x, py, isRound ? 0.95 - ((dx + width / 2) / width) * 0.7 : 0.95)
	})
}
