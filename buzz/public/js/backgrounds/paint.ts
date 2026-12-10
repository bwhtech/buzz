// Painting helpers for page backgrounds. Scenes draw in CSS pixels (the frame's transform holds
// the device ratio) and are pure functions of time, so thumbnails and live frames share code.

import {
	type Colours,
	type Mode,
	type PointerState,
	type Random,
	context2d,
	hexToRgb,
	mixHex,
	rgba,
	toHex,
} from "./runtime"

export { mixHex, rgba }

export interface Frame {
	ctx: CanvasRenderingContext2D
	/** Device pixels. */
	w: number
	h: number
	/** CSS pixels. */
	W: number
	H: number
	ratio: number
	t: number
	colors: Colours
	mode: Mode
	pointer: PointerState
	interactive: boolean
	reduced: boolean
}

export type Draw = (frame: Frame) => void
export type Scene = (random: Random) => Draw

export const isDark = (frame: Frame) => frame.mode !== "light"
export const clamp01 = (value: number) => Math.min(1, Math.max(0, value))
export const wrap = (value: number, size = 1) => ((value % size) + size) % size

function toHsl(hex: string): [number, number, number] {
	const [r, g, b] = hexToRgb(hex).map((value) => value / 255)
	const max = Math.max(r, g, b)
	const min = Math.min(r, g, b)
	const lightness = (max + min) / 2
	if (max === min) return [0, 0, lightness]
	const delta = max - min
	const saturation = lightness > 0.5 ? delta / (2 - max - min) : delta / (max + min)
	let hue = (r - g) / delta + 4
	if (max === r) hue = (g - b) / delta + (g < b ? 6 : 0)
	else if (max === g) hue = (b - r) / delta + 2
	return [hue * 60, saturation, lightness]
}

function fromHsl(hue: number, saturation: number, lightness: number): string {
	const chroma = (1 - Math.abs(2 * lightness - 1)) * saturation
	const part = chroma * (1 - Math.abs(((hue / 60) % 2) - 1))
	const base = lightness - chroma / 2
	const sector = Math.floor(wrap(hue, 360) / 60)
	const sectors = [
		[chroma, part, 0],
		[part, chroma, 0],
		[0, chroma, part],
		[0, part, chroma],
		[part, 0, chroma],
		[chroma, 0, part],
	]
	return toHex(sectors[sector].map((value) => (value + base) * 255))
}

/** The colour rotated round the hue wheel; a near-grey accent gets a gentle blue-violet cast. */
export function hueShift(hex: string, degrees: number, lightness: number | null = null): string {
	const [hue, saturation, ownLightness] = toHsl(hex)
	const isGrey = saturation < 0.12
	return fromHsl(
		wrap((isGrey ? 235 : hue) + degrees, 360),
		isGrey ? 0.35 : saturation,
		lightness ?? ownLightness,
	)
}

export function paintFill(
	ctx: CanvasRenderingContext2D,
	width: number,
	height: number,
	colour: string,
) {
	ctx.fillStyle = colour
	ctx.fillRect(0, 0, width, height)
}

/** A soft radial light; `falloff` moves the half-strength point outward. */
export function paintGlow(
	ctx: CanvasRenderingContext2D,
	x: number,
	y: number,
	radius: number,
	colour: string,
	alpha = 1,
	falloff = 0.45,
) {
	if (radius <= 0) return
	const gradient = ctx.createRadialGradient(x, y, 0, x, y, radius)
	gradient.addColorStop(0, rgba(colour, alpha))
	gradient.addColorStop(falloff, rgba(colour, alpha * 0.4))
	gradient.addColorStop(1, rgba(colour, 0))
	ctx.fillStyle = gradient
	ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2)
}

export type Backdrop = (frame: Frame, paint: (ctx: CanvasRenderingContext2D) => void) => void

/** Keeps a scene's static layers in one offscreen copy, repainted on resize, colour or mode change. */
export function backdropCache(): Backdrop {
	const canvas = document.createElement("canvas")
	const context = context2d(canvas, { alpha: false })
	let current = ""
	return (frame, paint) => {
		const { ctx, w, h, ratio, mode, colors } = frame
		const key = [w, h, ratio, mode, colors.bg, colors.surface, colors.accent, colors.ink].join()
		if (key !== current) {
			current = key
			Object.assign(canvas, { width: w, height: h })
			context.setTransform(ratio, 0, 0, ratio, 0, 0)
			paint(context)
		}
		ctx.save()
		ctx.setTransform(1, 0, 0, 1, 0, 0)
		ctx.drawImage(canvas, 0, 0)
		ctx.restore()
	}
}

export type SpritePainter = (ctx: CanvasRenderingContext2D, width: number, height: number) => void
export type Sprites = (
	key: string,
	width: number,
	height: number,
	paint: SpritePainter,
) => HTMLCanvasElement

/** Caches small pre-rendered sprites (glyph atlases, leaves, emoji) per colour and ratio. */
export function spriteCache(): Sprites {
	const sprites = new Map<string, HTMLCanvasElement>()
	return (key, width, height, paint) => {
		const cached = sprites.get(key)
		if (cached) return cached
		if (sprites.size > 48) sprites.clear()
		const sprite = Object.assign(document.createElement("canvas"), {
			width: Math.max(1, Math.ceil(width)),
			height: Math.max(1, Math.ceil(height)),
		})
		paint(context2d(sprite), sprite.width, sprite.height)
		sprites.set(key, sprite)
		return sprite
	}
}
