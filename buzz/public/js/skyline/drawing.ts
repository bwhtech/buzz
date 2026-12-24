// The kit every city and street prop is drawn with. One unit is one pixel of the finished art, so nothing is ever
// resampled. x counts from the middle, y counts up from the ground, and odd widths stay symmetrical.
const SUN = normalise([-0.55, 0.5, 0.67])
const EMPTY = -1

type Shape = "flat" | "round" | "pointed"
type Paint = (x: number, y: number, dx: number, row: number) => void

/** A recipe: how big the drawing is, and how to draw it. */
export interface Art {
	width: number
	height: number
	draw: (d: Drawing) => void
}

export interface CityArt extends Art {
	city: string
	/** Other names people write for the city. */
	aliases?: string[]
}

/** Ink lines: cut into a wall, drawn against the sky, or tracing the outer edge. */
export const CUT = 1
export const DRAWN = 2
export const EDGE = 3
/** A way through a wall. It shows plain sky, never the buildings behind. */
export const HOLE = 4

function normalise(vector: number[]): number[] {
	const length = Math.hypot(...vector)
	return vector.map((part) => part / length)
}

const lightOn = (x: number, y: number, z: number) =>
	0.1 + 0.95 * Math.max(x * SUN[0] + y * SUN[1] + z * SUN[2], 0)
const half = (width: number) => (width - 1) / 2

export class Drawing {
	readonly light: Float32Array
	readonly ink: Uint8Array
	/** How much a flat wall dims towards the right, away from the sun. */
	fade = 0.36

	constructor(
		readonly width: number,
		readonly height: number,
	) {
		this.light = new Float32Array(width * height).fill(EMPTY)
		this.ink = new Uint8Array(width * height)
	}

	private at(x: number, y: number): number {
		const column = Math.round(x) + half(this.width)
		const row = this.height - 1 - Math.round(y)
		const isInside = column >= 0 && column < this.width && row >= 0 && row < this.height
		return isInside ? row * this.width + column : EMPTY
	}

	put(x: number, y: number, light: number) {
		const at = this.at(x, y)
		if (at === EMPTY) return
		this.light[at] = Math.min(Math.max(light, 0), 1)
		this.ink[at] = 0
	}

	dot(x: number, y: number) {
		const at = this.at(x, y)
		if (at === EMPTY) return
		if (this.light[at] === EMPTY) this.ink[at] = DRAWN
		else if (!this.ink[at]) this.ink[at] = CUT
		this.light[at] = Math.max(this.light[at], 0)
	}

	private pierce(x: number, y: number) {
		const at = this.at(x, y)
		if (at === EMPTY) return
		this.light[at] = EMPTY
		this.ink[at] = HOLE
	}

	each(middle: number, y: number, width: number, height: number, paint: Paint) {
		for (let row = 0; row < height; row++) {
			for (let x = -half(width); x <= half(width); x++) paint(middle + x, y + row, x, row)
		}
	}

	/** A flat face. It dims a little towards the right of the whole drawing, away from the sun. */
	wall(middle: number, y: number, width: number, height: number, light = 1, { edge = false } = {}) {
		this.each(middle, y, width, height, (x, py, dx) => {
			const across = (x + half(this.width)) / this.width
			this.put(x, py, light * (1 - this.fade * across ** 2.6))
			if (edge && Math.abs(dx) === half(width)) this.dot(x, py)
		})
	}

	/** A round tower: lit on the left, turning into shade. */
	drum(middle: number, y: number, width: number, height: number) {
		const radius = width / 2
		this.each(middle, y, width, height, (x, py, dx) => {
			const across = dx / radius
			this.put(x, py, lightOn(across, 0.12, Math.sqrt(1 - across * across)) + 0.06)
		})
	}

	/** Half a ball. "onion" swells past its base and comes to a point. */
	dome(
		middle: number,
		y: number,
		width: number,
		height: number,
		shape: "round" | "onion" = "round",
	) {
		const radius = width / 2
		for (let row = 0; row < height; row++) {
			const up = (row + 0.5) / height
			const reach = radius * (shape === "onion" ? onion(up) : Math.sqrt(1 - up * up))
			const span = Math.max(Math.round(reach - 0.5), 0)
			for (let dx = -span; dx <= span; dx++) {
				const across = dx / Math.max(reach, 1)
				const rise = shape === "onion" ? up * 0.8 : up
				const facing = Math.sqrt(Math.max(1 - across * across - rise * rise * 0.8, 0))
				this.put(middle + dx, y + row, lightOn(across, rise, facing))
			}
		}
	}

	/** The shape of an opening: calls paint for each pixel inside it. */
	private opening(
		middle: number,
		y: number,
		width: number,
		height: number,
		shape: Shape,
		paint: (x: number, y: number, dx: number, span: number, row: number) => void,
	) {
		const radius = width / 2
		const rise = shape === "flat" ? 0 : Math.round(shape === "pointed" ? radius * 1.35 : radius)
		for (let row = 0; row < height; row++) {
			const above = row - (height - rise)
			let reach = radius
			if (above >= 0) {
				const up = (above + 0.5) / rise
				reach = radius * (shape === "pointed" ? (1 - up ** 1.9) ** 0.8 : Math.sqrt(1 - up * up))
			}
			const span = Math.max(Math.round(reach - 0.5), 0)
			for (let dx = -span; dx <= span; dx++) paint(middle + dx, y + row, dx, span, row)
		}
	}

	/** A way straight through: the sky shows, and the far jamb catches the sun. */
	gate(
		middle: number,
		y: number,
		width: number,
		height: number,
		shape: Shape = "pointed",
		depth = 3,
	) {
		this.opening(middle, y, width, height, shape, (x, py, dx, span) => {
			if (dx > span - depth) this.put(x, py, 0.42)
			else this.pierce(x, py)
		})
	}

	/** A deep, dark opening, a touch lighter near the floor. */
	hollow(middle: number, y: number, width: number, height: number, shape: Shape = "pointed") {
		this.opening(middle, y, width, height, shape, (x, py, dx, span, row) => {
			this.put(x, py, 0.2 * (1 - row / height) ** 2)
		})
	}

	/** A ledge: a bright lip with an ink line under it and a soft shadow on the wall below. */
	ledge(middle: number, y: number, width: number, height = 2) {
		this.shade(middle, y - 3, width - 4, 3, 0.62)
		this.wall(middle, y, width, height, 1)
		this.rule(middle, y, width)
	}

	private shade(middle: number, y: number, width: number, height: number, amount: number) {
		this.each(middle, y, width, height, (x, py) => {
			const at = this.at(x, py)
			if (at !== EMPTY && this.light[at] !== EMPTY) this.light[at] *= amount
		})
	}

	rule(middle: number, y: number, width: number) {
		this.each(middle, y, width, 1, (x, py) => this.dot(x, py))
	}

	/** A small round face with an ink rim: a clock, a boss, a rose window. */
	roundel(middle: number, y: number, width: number) {
		const radius = width / 2
		this.each(middle, y, width, width, (x, py, dx, row) => {
			const far = Math.hypot(dx, row - half(width))
			if (far > radius) return
			if (far > radius - 1.1) this.dot(x, py)
			else this.put(x, py, 1)
		})
	}

	post(x: number, y: number, height: number) {
		for (let row = 0; row < height; row++) this.dot(x, y + row)
	}

	/** A one-pixel line. */
	line(fromX: number, fromY: number, toX: number, toY: number) {
		const steps = Math.max(Math.abs(toX - fromX), Math.abs(toY - fromY), 1)
		for (let i = 0; i <= steps; i++)
			this.dot(fromX + ((toX - fromX) * i) / steps, fromY + ((toY - fromY) * i) / steps)
	}

	/** A palm's crown: pairs of fronds, each a [reach, rise, drop], that lift from a point and droop. */
	fronds(
		x: number,
		y: number,
		shapes: number[][],
		paint: (x: number, y: number, side: number, along: number) => void,
	) {
		for (const [reach, rise, drop] of shapes) {
			this.pair(1, (side) => {
				for (let i = 0; i <= reach; i++) {
					const along = i / reach
					const lift = rise * Math.sin(along * Math.PI * 0.75) - drop * along * along
					paint(x + side * i, y + Math.round(lift), side, along)
				}
			})
		}
	}

	/** The same thing on both sides. */
	pair(distance: number, paint: (x: number) => void) {
		paint(-distance)
		paint(distance)
	}

	/** Evenly spaced across a width, landing on whole pixels, the same either side of the middle. */
	row(count: number, step: number, paint: (x: number) => void) {
		for (let i = 0; i < count; i++) paint((i - (count - 1) / 2) * step)
	}

	/** Last step: ink every edge that meets the sky. */
	outline() {
		const { width, height, light, ink } = this
		const isSky = (column: number, row: number) =>
			column < 0 ||
			column >= width ||
			row < 0 ||
			(row < height && light[row * width + column] === EMPTY)
		for (let row = 0; row < height; row++) {
			for (let column = 0; column < width; column++) {
				const at = row * width + column
				if (light[at] === EMPTY || ink[at] === DRAWN) continue
				if (isSky(column - 1, row) || isSky(column + 1, row) || isSky(column, row - 1))
					ink[at] = EDGE
			}
		}
		return this
	}
}

function onion(up: number): number {
	return up < 0.38
		? 0.86 + 0.14 * Math.sin((up / 0.38) * (Math.PI / 2))
		: Math.max(Math.cos(((up - 0.38) / 0.62) * (Math.PI / 2)) ** 0.85, 0)
}

export function drawArt({ width, height, draw }: Art): Drawing {
	const drawing = new Drawing(width, height)
	draw(drawing)
	return drawing.outline()
}
