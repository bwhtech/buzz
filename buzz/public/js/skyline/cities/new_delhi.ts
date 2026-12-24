import type { CityArt, Drawing } from "../drawing"

const city: CityArt = {
	// India Gate
	city: "New Delhi",
	aliases: ["Delhi"],
	width: 71,
	height: 98,
	draw(d) {
		d.wall(0, 0, 71, 2)
		d.rule(0, 2, 65)
		d.wall(0, 2, 65, 3)
		d.wall(0, 5, 57, 68)
		d.rule(0, 5, 57)
		// Shallow panels either side of the arch
		d.pair(20, (x) => {
			d.wall(x, 12, 9, 34, 0.67, { edge: true })
			d.rule(x, 12, 9)
			d.rule(x, 45, 9)
		})
		d.ledge(0, 54, 61, 2)
		d.gate(0, 6, 23, 56, "round", 4)
		d.wall(0, 62, 57, 11)
		inscribe(d, -9, 65)
		d.ledge(0, 73, 65, 3)
		d.wall(0, 76, 51, 4)
		d.ledge(0, 80, 55, 3)
		d.wall(0, 83, 39, 3)
		d.ledge(0, 86, 43, 3)
		d.dome(0, 89, 25, 7)
	},
}

export default city

const INDIA = [
	"###.#..#.##..###..#.",
	".#..##.#.#.#..#..#.#",
	".#..#.##.#.#..#..###",
	"###.#..#.##..###.#.#",
]

function inscribe(d: Drawing, left: number, y: number) {
	INDIA.forEach((line, row) => {
		;[...line].forEach((pixel, i) => pixel === "#" && d.dot(left + i, y + 3 - row))
	})
}
