import { bayer4, bayer8, CLEAR, SKY, type Sprite, STRONGEST } from "./sprite"

const WATER_DEPTH = 34
/** Rows under the horizon: the ground line and the water. */
export const FLOOR = WATER_DEPTH + 4
const HILL_HEIGHT = 34
// Where each puff of a cloud sits, how wide it reaches and how high it lifts, as shares of the cloud
const PUFFS = [
	[0.2, 0.17, 0.4],
	[0.42, 0.24, 0.85],
	[0.66, 0.2, 0.62],
	[0.84, 0.15, 0.3],
]

export interface Standing {
	/** How far it is still below the ground, from 0 to 1. */
	sunk?: number
	/** How far it has dithered down to the lightest ink, from 0 to 1. */
	faint?: number
	flip?: boolean
}

/** One picture in ink numbers. Everything lands on whole pixels. */
export class Frame {
	private readonly pixels: Uint8Array
	private readonly image: ImageData
	private readonly words: Uint32Array

	constructor(
		readonly width: number,
		readonly height: number,
	) {
		this.pixels = new Uint8Array(width * height)
		this.image = new ImageData(width, height)
		this.words = new Uint32Array(this.image.data.buffer)
	}

	get horizon(): number {
		return this.height - FLOOR
	}

	wipe() {
		this.pixels.fill(CLEAR)
	}

	private put(x: number, y: number, ink: number) {
		if (x >= 0 && x < this.width && y >= 0 && y < this.height) this.pixels[y * this.width + x] = ink
	}

	/** Stand a sprite on a base line; whatever sinks below the line is hidden. */
	stand(
		sprite: Sprite,
		left: number,
		base: number,
		{ sunk = 0, faint = 0, flip = false }: Standing = {},
	) {
		const { width, height, pixels } = sprite
		const top = base - height + Math.round(sunk * height)
		for (let y = Math.max(top, 0); y < Math.min(top + height, base, this.height); y++) {
			const row = y - top
			for (let column = 0; column < width; column++) {
				const x = left + column
				const value = pixels[row * width + (flip ? width - 1 - column : column)]
				if (value === CLEAR || x < 0 || x >= this.width) continue
				const ink = value === SKY ? CLEAR : bayer8(column, row) < faint ? Math.min(value, 1) : value
				this.pixels[y * this.width + x] = ink
			}
		}
	}

	/** Low hills in the lightest ink, thinning towards the ground. */
	hills() {
		for (let x = 0; x < this.width; x++) {
			const wave =
				Math.sin(x * 0.021 + 1) * 0.5 + Math.sin(x * 0.047 + 4) * 0.3 + Math.sin(x * 0.11) * 0.08
			const top = Math.round(HILL_HEIGHT * (0.62 + wave * 0.4))
			for (let up = 0; up < top; up++) {
				if (bayer8(x, this.horizon - up) < 0.12 + 0.6 * (up / top))
					this.put(x, this.horizon - 1 - up, 1)
			}
		}
	}

	/** Puffs on a flat base: a crisp rim, and an inside that fills in towards the bottom. */
	cloud(left: number, base: number, width: number) {
		const height = Math.round(width * 0.34)
		const isInside = (dx: number, up: number) =>
			up >= 0 &&
			PUFFS.some(
				([middle, reach, lift]) =>
					((dx / width - middle) / reach) ** 2 + (up / (height * lift + 1)) ** 2 < 1,
			)
		for (let dx = 0; dx < width; dx++) {
			for (let up = 0; up < height; up++) {
				if (!isInside(dx, up)) continue
				const isRim = !isInside(dx - 1, up) || !isInside(dx + 1, up) || !isInside(dx, up + 1)
				const isInked = isRim || bayer8(dx, up) < 0.5 - (up / height) * 0.55
				this.put(Math.round(left) + dx, base - up, isInked ? 1 : 0)
			}
		}
	}

	/** Mirror what stands above the horizon, breaking up and swaying more the further down it goes. */
	water(time: number) {
		const { horizon, width, pixels } = this
		pixels.fill(STRONGEST, horizon * width, (horizon + 1) * width)
		for (let depth = 0; depth < WATER_DEPTH; depth++) {
			const from = (horizon - 1 - depth * 2) * width
			const to = (horizon + 2 + depth) * width
			const sway = Math.round(Math.sin(depth * 0.8 + time * 1.8) * (0.4 + depth * 0.09))
			const kept = 0.8 * (1 - depth / WATER_DEPTH) ** 1.2
			for (let x = 0; x < width; x++) {
				const ink = pixels[from + Math.min(Math.max(x + sway, 0), width - 1)]
				if (ink !== CLEAR && ink > 0 && bayer4(x, depth) < kept)
					pixels[to + x] = Math.max(ink - 1, 1)
			}
		}
	}

	paint(context: CanvasRenderingContext2D, colours: Uint32Array) {
		for (let i = 0; i < this.pixels.length; i++) this.words[i] = colours[this.pixels[i]]
		context.putImageData(this.image, 0, 0)
	}
}
