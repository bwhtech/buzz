import type { CityArt, Drawing } from "./drawing"
import { type Random, seeded } from "./random"

const WIDTH = 127
const HEIGHT = 84

/** A quiet, made-up skyline for a city nobody has drawn yet. The same name always gives the same one. */
export function madeUpCity(name: string): CityArt {
	return { city: name, width: WIDTH, height: HEIGHT, draw: (d) => compose(d, seeded(hash(name))) }
}

function hash(text: string): number {
	let value = 2166136261
	for (const character of text) value = Math.imul(value ^ character.codePointAt(0)!, 16777619)
	return value | 0
}

function compose(d: Drawing, random: Random) {
	const between = (low: number, high: number) => Math.round(low + random() * (high - low))
	const odd = (low: number, high: number) => between(low, high) | 1
	// These buildings show a shaded side of their own, so their faces stay flat
	d.fade = 0
	d.wall(0, 0, WIDTH, 2)
	// Tall in the middle, low at the ends, so every one of these reads as a single shape
	const plan = [
		[-42, odd(17, 23), between(20, 30)],
		[42, odd(17, 23), between(18, 30)],
		[-23, odd(17, 23), between(34, 48)],
		[24, odd(17, 23), between(30, 46)],
		[between(-4, 4), odd(19, 25), between(56, 68)],
	]
	const roofs = shuffled(["flat", "step", "dome", "tank", "mast"], random)
	plan.forEach(([x, width, height], i) => building(d, x, width, height, roofs[i], random))
	for (const x of [-55, -31, 33, 54]) tree(d, x + between(-2, 2), odd(9, 15))
}

function shuffled<T>(list: T[], random: Random): T[] {
	return list
		.map((item): [number, T] => [random(), item])
		.toSorted(([a], [b]) => a - b)
		.map(([, item]) => item)
}

function building(
	d: Drawing,
	x: number,
	width: number,
	height: number,
	roof: string,
	random: Random,
) {
	const side = 5
	d.wall(x, 2, width, height, 1, { edge: true })
	d.each(x + (width - 1) / 2 - 2, 2, side, height, (px, py) => d.put(px, py, 0.34))
	const style = Math.floor(random() * 3)
	const face = width - side
	const middle = x - Math.floor(side / 2) - 1
	if (style === 0)
		for (let y = 8; y < height - 3; y += 6) d.wall(middle, y, (face - 4) | 1, 2, 0.12)
	if (style === 1)
		for (let y = 7; y < height - 4; y += 7)
			d.row(Math.floor((face - 2) / 5), 5, (dx) =>
				d.hollow(middle + Math.round(dx), y, 3, 4, "flat"),
			)
	if (style === 2)
		d.row(Math.floor((face - 2) / 4), 4, (dx) =>
			d.hollow(middle + Math.round(dx), 9, 1, height - 14, "flat"),
		)
	const top = height + 2
	d.ledge(x, top, width + 2, 1)
	if (roof === "step") {
		d.wall(x, top + 1, (width - 8) | 1, 5)
		d.ledge(x, top + 6, (width - 6) | 1, 1)
	}
	if (roof === "dome") d.dome(x, top + 1, (width - 6) | 1, 8)
	if (roof === "tank") {
		d.pair(3, (dx) => d.post(x + dx, top + 1, 3))
		d.drum(x, top + 4, 11, 6)
	}
	if (roof === "mast") d.post(x, top + 1, 11)
}

function tree(d: Drawing, x: number, width: number) {
	d.wall(x, 2, 1, 6, 0.2)
	const radius = (width - 1) / 2
	d.each(x, 5, width, width, (px, py, dx, row) => {
		const up = row - radius
		const far = Math.hypot(dx, up) / (radius + 0.4)
		if (far > 1) return
		d.put(px, py, 0.62 - (dx / radius) * 0.28 + (up / radius) * 0.3)
	})
}
