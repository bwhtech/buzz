// Turns a drawing's light into five flat inks, from 0 (the ground's own colour) to STRONGEST.
import { CUT, type Drawing, DRAWN, EDGE, HOLE } from "./drawing"

export const STRONGEST = 4
/** Nothing here: whatever is behind shows. */
export const CLEAR = 255
/** Rubs out what is behind. */
export const SKY = 254

/** Ink numbers, row by row from the top left. */
export interface Sprite {
	width: number
	height: number
	pixels: Uint8Array
}

const BAYER_4 = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]
const BAYER_2 = [0, 2, 3, 1]
const at4 = (x: number, y: number) => BAYER_4[(y & 3) * 4 + (x & 3)]

/** Ordered dither thresholds, between 0 and 1. */
export const bayer4 = (x: number, y: number) => (at4(x, y) + 0.5) / 16
export const bayer8 = (x: number, y: number) =>
	(at4(x, y) * 4 + BAYER_2[((y >> 2) & 1) * 2 + ((x >> 2) & 1)] + 0.5) / 64

/** A city, shaded with dither. */
export function shadedSprite(drawing: Drawing, onDark: boolean): Sprite {
	return cutHoles(drawing, diffuse(inkStrengths(drawing, onDark), drawing.width))
}

/** A small prop in flat inks, with a rim of ground colour so it stands clear of the wall it passes. */
export function flatSprite(drawing: Drawing, onDark: boolean): Sprite {
	const flat = Uint8Array.from(inkStrengths(drawing, onDark), (strength) =>
		strength < 0 ? CLEAR : Math.round(strength),
	)
	return withRim(cutHoles(drawing, flat))
}

/** How strong the ink is at each pixel, or -1 where the sky shows. */
function inkStrengths({ light, ink }: Drawing, onDark: boolean): Float32Array {
	return Float32Array.from(light, (value, i) => {
		if (value < 0) return -1
		if (ink[i] === DRAWN) return STRONGEST
		const own = (onDark ? value : 1 - value) * STRONGEST
		// On a dark ground the lit side is the bright one, so lines cut into it go dark instead
		if (ink[i] === CUT) return onDark ? 0 : STRONGEST
		if (ink[i] === EDGE) return onDark ? Math.max(own, 1) : STRONGEST
		return own
	})
}

/** Atkinson's error diffusion, the look of early Macintosh pictures. */
function diffuse(strengths: Float32Array, width: number): Uint8Array {
	const rest = Float32Array.from(strengths)
	const pixels = new Uint8Array(strengths.length).fill(CLEAR)
	const share = (i: number, dx: number, dy: number, amount: number) => {
		const x = (i % width) + dx
		const to = i + dy * width + dx
		if (x >= 0 && x < width && to < rest.length) rest[to] += amount
	}
	for (let i = 0; i < rest.length; i++) {
		if (strengths[i] < 0) continue
		const value = Math.min(Math.max(Math.round(rest[i]), 0), STRONGEST)
		pixels[i] = value
		const amount = (rest[i] - value) / 8
		share(i, 1, 0, amount)
		share(i, 2, 0, amount)
		share(i, -1, 1, amount)
		share(i, 0, 1, amount)
		share(i, 1, 1, amount)
		share(i, 0, 2, amount)
	}
	return pixels
}

function cutHoles({ width, height, ink }: Drawing, pixels: Uint8Array): Sprite {
	ink.forEach((kind, i) => {
		if (kind === HOLE && pixels[i] === CLEAR) pixels[i] = SKY
	})
	return { width, height, pixels }
}

function withRim({ width, height, pixels }: Sprite): Sprite {
	const isSolid = (x: number, y: number) =>
		x >= 0 && x < width && y >= 0 && y < height && pixels[y * width + x] !== CLEAR
	const rimmed = pixels.map((value, i) => {
		if (value !== CLEAR) return value
		const [x, y] = [i % width, Math.floor(i / width)]
		return isSolid(x - 1, y) || isSolid(x + 1, y) || isSolid(x, y - 1) || isSolid(x, y + 1)
			? 0
			: CLEAR
	})
	return { width, height, pixels: rimmed }
}
