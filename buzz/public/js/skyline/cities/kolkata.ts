import type { CityArt, Drawing } from "../drawing"

const TOWER = 62
const DECK = 17

/** Height of the top chord: up to each tower, down between them, low at both ends. */
function chord(x: number) {
	const out = Math.abs(x)
	if (out > TOWER) return DECK + 5 + 48 * (1 - (out - TOWER) / 47) ** 1.25
	return DECK + 20 + 33 * (out / TOWER) ** 1.35
}

const city: CityArt = {
	// Howrah Bridge
	city: "Kolkata",
	aliases: ["Calcutta"],
	width: 219,
	height: 78,
	draw(d) {
		for (let x = -108; x < 108; x += 12) brace(d, x, x + 12)
		for (let x = -108; x <= 108; x++) {
			const top = Math.round(chord(x))
			d.dot(x, top + 2)
			d.put(x, top + 1, 1)
			d.put(x, top, 0.67)
			d.dot(x, top - 1)
		}
		d.wall(0, DECK, 219, 4)
		d.rule(0, DECK, 219)
		d.rule(0, DECK + 3, 219)
		d.pair(TOWER, (x) => {
			d.wall(x, 0, 15, 5)
			d.rule(x, 5, 15)
			d.wall(x, 6, 9, 11)
			d.wall(x, DECK, 7, 54)
			d.ledge(x, 71, 11, 3)
			d.ledge(x, DECK, 11, 4)
		})
		d.pair(106, (x) => d.wall(x, 0, 7, DECK))
	},
}

export default city

/** One bay: a post, and two diagonals that meet halfway up the post nearer the tower. */
function brace(d: Drawing, from: number, to: number) {
	const isTowerRight = from < -TOWER || (from >= 0 && to <= TOWER)
	const [far, near] = isTowerRight ? [from, to] : [to, from]
	const waist = Math.round((DECK + chord(near)) / 2)
	d.line(far, DECK + 3, near, waist)
	d.line(far, Math.round(chord(far)), near, waist)
	d.line(from, DECK + 3, from, Math.round(chord(from)))
}
