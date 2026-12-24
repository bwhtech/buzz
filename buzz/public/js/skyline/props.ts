import type { Art, Drawing } from "./drawing"

// Small things that fill a street, drawn with the same kit as the cities. Everything faces right.
function wheel(d: Drawing, x: number) {
	d.each(x, 0, 3, 3, (px, y) => d.put(px, y, 0))
	d.put(x, 1, 0.8)
}

function crown(d: Drawing, x: number, y: number, width: number, height: number) {
	d.each(x, y, width, height, (px, py, dx, row) => {
		const [across, up] = [dx / (width / 2), (row - (height - 1) / 2) / (height / 2)]
		const far = Math.hypot(across, up)
		if (far > 1) return
		// Notches break the edge, so a crown reads as leaves and not as a ball
		if (far > 0.8 && (px * 3 + py * 5) % 7 === 0) return
		d.put(px, py, 0.6 - across * 0.3 + up * 0.3)
	})
}

function autorickshaw(d: Drawing) {
	d.wall(-1, 2, 15, 4, 0.55)
	d.wall(-2, 6, 11, 5, 0.95)
	d.each(0, 6, 3, 4, (x, y) => d.put(x, y, 0.1))
	d.each(-5, 6, 3, 4, (x, y) => d.put(x, y, 0.1))
	d.wall(-1, 11, 13, 2, 0.3)
	d.line(5, 10, 7, 6)
	wheel(d, -5)
	wheel(d, 6)
}

function bus(d: Drawing) {
	d.wall(0, 2, 33, 19, 0.9)
	for (const y of [5, 14]) d.row(6, 5, (x) => d.each(x, y, 3, 4, (px, py) => d.put(px, py, 0.12)))
	d.wall(0, 10, 33, 3, 0.4)
	d.each(15, 3, 1, 6, (x, y) => d.put(x, y, 0.12))
	d.wall(0, 21, 31, 1, 0.6)
	wheel(d, -10)
	wheel(d, 10)
}

function scooter(d: Drawing) {
	d.each(0, 2, 9, 2, (x, y) => d.put(x, y, 0.4))
	d.post(4, 3, 5)
	d.each(-2, 4, 3, 5, (x, y) => d.put(x, y, 0.55))
	d.line(-1, 7, 3, 7)
	d.each(-2, 9, 3, 3, (x, y) => d.put(x, y, 0.1))
	wheel(d, -4)
	wheel(d, 4)
}

function walker(stride: number) {
	return (d: Drawing) => {
		d.pair(stride, (x) => d.post(x, 0, 4))
		d.each(0, 3, 3, 5, (x, y) => d.put(x, y, 0.55))
		d.each(0, 8, 3, 3, (x, y) => d.put(x, y, 0.1))
	}
}

function stall(d: Drawing) {
	d.wall(0, 0, 17, 7, 0.75, { edge: true })
	d.rule(0, 6, 19)
	d.pair(7, (x) => d.post(x, 7, 7))
	d.each(0, 13, 21, 4, (x, y, dx, row) => {
		if (Math.abs(dx) > 10 - Math.max(row - 1, 0) * 2) return
		d.put(x, y, Math.floor((dx + 30) / 3) % 2 ? 1 : 0.3)
	})
	d.rule(0, 17, 13)
	d.dome(-4, 7, 5, 3)
	d.post(3, 7, 3)
}

function lamp(d: Drawing) {
	d.post(0, 0, 16)
	d.rule(0, 0, 3)
	d.wall(0, 16, 5, 5, 1, { edge: true })
	d.rule(0, 16, 5)
	d.rule(0, 21, 3)
}

function banyan(d: Drawing) {
	d.wall(0, 0, 3, 9, 0.2)
	crown(d, 0, 6, 21, 15)
}

function neem(d: Drawing) {
	d.wall(0, 0, 1, 8, 0.1)
	crown(d, 0, 6, 13, 15)
}

function shrub(d: Drawing) {
	crown(d, 0, -2, 11, 9)
}

function palm(d: Drawing) {
	for (let y = 0; y < 22; y++) d.put(Math.round((y / 22) ** 2 * 3), y, 0.25)
	const shapes = [
		[9, 3, 7],
		[8, 5, 1],
		[5, 6, -3],
	]
	d.fronds(3, 22, shapes, (x, y, _side, along) => {
		d.put(x, y, 0.3)
		if (along < 0.8) d.put(x, y - 1, 0.6)
	})
}

function dhow(d: Drawing) {
	for (let i = 0; i < 5; i++) d.wall(0, i, 19 + i * 2, 1, 0.25)
	d.rule(0, 4, 29)
	d.post(0, 5, 21)
	for (let y = 0; y < 18; y++) {
		for (let x = 1; x < 13 * (1 - y / 18); x++) d.put(x + 1, 7 + y, x < 5 ? 1 : 0.7)
		for (let x = 1; x < 8 * (1 - y / 18); x++) d.put(-x - 1, 7 + y, 0.95)
	}
}

function rowboat(d: Drawing) {
	for (let i = 0; i < 3; i++) d.wall(0, i, 15 + i * 2, 1, 0.3)
	d.each(-2, 3, 3, 4, (x, y) => d.put(x, y, 0.4))
	d.each(-2, 7, 2, 2, (x, y) => d.put(Math.floor(x), y, 0.1))
	d.line(0, 5, 7, 0)
}

function bird(isUp: boolean) {
	return (d: Drawing) => {
		d.dot(0, 1)
		for (const i of [1, 2, 3])
			d.pair(i, (x) => d.dot(x, isUp ? 1 + i - (i > 2 ? 1 : 0) : Math.max(1 - (i > 1 ? 1 : 0), 0)))
	}
}

const prop = (width: number, height: number, draw: Art["draw"]): Art => ({ width, height, draw })

export const PROPS = {
	autorickshaw: prop(17, 14, autorickshaw),
	bus: prop(35, 23, bus),
	scooter: prop(13, 13, scooter),
	walkerApart: prop(5, 12, walker(1)),
	walkerTogether: prop(5, 12, walker(0)),
	stall: prop(23, 19, stall),
	lamp: prop(11, 22, lamp),
	banyan: prop(23, 22, banyan),
	neem: prop(15, 22, neem),
	shrub: prop(13, 8, shrub),
	palm: prop(25, 30, palm),
	dhow: prop(31, 27, dhow),
	rowboat: prop(21, 10, rowboat),
	birdUp: prop(9, 5, bird(true)),
	birdDown: prop(9, 5, bird(false)),
}

export type PropName = keyof typeof PROPS
