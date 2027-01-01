import type { Random } from "./random"
import { CLEAR, type Sprite } from "./sprite"

export const BLOCKS_WIDTH = 520
const [LOWEST, HIGHEST] = [16, 44]
const HEIGHT = HIGHEST + 8

/** A far row of plain buildings with lit windows, in the lightest ink. It repeats without a seam. */
export function drawBlocks(random: Random): Sprite {
	const pixels = new Uint8Array(BLOCKS_WIDTH * HEIGHT).fill(CLEAR)
	const fill = (left: number, bottom: number, width: number, height: number, ink: number) => {
		for (let y = bottom; y < bottom + height; y++) {
			const start = (HEIGHT - 1 - y) * BLOCKS_WIDTH + left
			pixels.fill(ink, start, start + width)
		}
	}
	for (let left = 0; left < BLOCKS_WIDTH;) {
		const room = BLOCKS_WIDTH - left
		const width = room < 36 ? room : 14 + Math.floor(random() * 6) * 3
		const height = Math.round(LOWEST + random() ** 1.5 * (HIGHEST - LOWEST))
		fill(left, 0, width - 1, height, 1)
		const roof = Math.floor(random() * 4)
		if (roof === 1) fill(left + 3, height, width - 7, 3, 1)
		if (roof === 2) fill(left + (width >> 1), height, 1, 8, 1)
		if (roof === 3) fill(left + 3, height, 5, 4, 1)
		for (let y = 6; y < height - 4; y += 6) {
			for (let x = 3; x < width - 4; x += 4) if (random() < 0.62) fill(left + x, y, 2, 2, 0)
		}
		left += width
	}
	return { width: BLOCKS_WIDTH, height: HEIGHT, pixels }
}
