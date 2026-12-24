import type { CityArt, Drawing } from "../drawing"

const PEAK = { x: 38, y: 82 }
const NET = { y: 60, reach: 35, sag: 15 }

const city: CityArt = {
	// Chinese fishing nets
	city: "Kochi",
	aliases: ["Cochin"],
	width: 151,
	height: 92,
	draw(d) {
		palm(d, -56, 60, -1)
		palm(d, -52, 40, 1)
		// The jetty
		for (const x of [-66, -52, -38, -24, -10]) d.wall(x, 0, 3, 12, 0.7)
		d.wall(-38, 12, 65, 3)
		d.rule(-38, 12, 65)
		d.wall(-28, 15, 17, 12, 0.95, { edge: true })
		d.hollow(-28, 15, 5, 8, "flat")
		for (let i = 0; i < 7; i++) d.wall(-28, 27 + i, 23 - i * 3, 1, 0.85 - i * 0.05)
		d.rule(-28, 27, 25)
		// The frame, hinged at the end of the jetty
		for (const offset of [0, 1, 2]) d.line(-7 + offset, 15, PEAK.x - 1 + offset, PEAK.y)
		d.line(-28, 36, PEAK.x, PEAK.y)
		// Stones on ropes balance the net
		for (const [x, y] of [
			[-14, 46],
			[-4, 53],
		]) {
			d.post(x, y - 13, 13)
			d.dome(x, y - 17, 5, 4)
		}
		net(d)
	},
}

export default city

/** Four bowed poles spread from the peak and hold the net by its corners. */
function net(d: Drawing) {
	const { y, reach, sag } = NET
	for (let dx = -reach; dx <= reach; dx++) {
		const out = Math.abs(dx) / reach
		const low = Math.round(sag * (1 - out ** 2))
		const back = Math.round(5 * (1 - out ** 2))
		for (let row = -back; row <= low; row++) {
			if ((dx + row + 240) % 4 === 0 || (dx - row + 240) % 4 === 0) d.dot(PEAK.x + dx, y - row)
		}
		d.dot(PEAK.x + dx, y - low)
	}
	for (const [spread, foot] of [
		[reach, y],
		[Math.round(reach * 0.45), y + 4],
	]) {
		d.pair(1, (side) => {
			let last: [number, number] = [PEAK.x, PEAK.y]
			for (let i = 1; i <= 12; i++) {
				const angle = (i / 12) * (Math.PI / 2)
				const next: [number, number] = [
					PEAK.x + side * Math.round(spread * Math.sin(angle)),
					foot + Math.round((PEAK.y - foot) * Math.cos(angle) ** 0.8),
				]
				d.line(...last, ...next)
				last = next
			}
		})
	}
}

function palm(d: Drawing, x: number, height: number, lean: number) {
	const bend = (y: number) => Math.round(x + lean * 7 * (y / height) ** 2)
	for (let y = 0; y < height; y++)
		d.each(bend(y), y, 3, 1, (px, py, dx) => d.put(px, py, dx < 0 ? 1 : 0.35))
	const shapes = [
		[17, 6, 12],
		[15, 10, 3],
		[9, 12, -4],
	]
	d.fronds(bend(height), height, shapes, (px, y, side, along) => {
		const thick = Math.round(3 * Math.sin(Math.PI * Math.min(along * 0.9 + 0.12, 1)))
		for (let t = 0; t <= thick; t++) d.put(px, y - t, side < 0 ? 0.75 - t * 0.2 : 0.4 - t * 0.12)
	})
}
