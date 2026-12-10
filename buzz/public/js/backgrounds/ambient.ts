import {
	type Frame,
	type Scene,
	type Sprites,
	backdropCache,
	clamp01,
	hueShift,
	isDark,
	mixHex,
	paintFill,
	paintGlow,
	spriteCache,
} from "./paint"
import { context2d } from "./runtime"

const ASCII_RAMP = " .,:;-=+*#%@"

type Cell = { width: number; height: number }

/** Glyphs rendered once into an atlas, one row per colour, at device resolution. */
function glyphAtlas(
	sprites: Sprites,
	glyphs: string,
	cell: Cell,
	ratio: number,
	colours: string[],
	font: string,
	alpha: (index: number) => number = () => 1,
) {
	const key = `${glyphs.length}:${colours.join()}:${ratio}:${cell.width}:${alpha(1)}:${document.fonts.check(font)}`
	const width = glyphs.length * cell.width * ratio
	return sprites(key, width, colours.length * cell.height * ratio, (ctx) => {
		ctx.scale(ratio, ratio)
		ctx.font = font
		ctx.textAlign = "center"
		ctx.textBaseline = "middle"
		colours.forEach((colour, row) => {
			ctx.fillStyle = colour
			;[...glyphs].forEach((glyph, index) => {
				ctx.globalAlpha = alpha(index)
				ctx.fillText(glyph, (index + 0.5) * cell.width, (row + 0.5) * cell.height + 0.5)
			})
		})
	})
}

/** Draws atlas glyph `index` from colour row `row` into the cell at (x, y). */
function drawGlyph(
	frame: Frame,
	atlas: HTMLCanvasElement,
	cell: Cell,
	index: number,
	row: number,
	x: number,
	y: number,
) {
	const sourceWidth = cell.width * frame.ratio
	const sourceHeight = cell.height * frame.ratio
	frame.ctx.drawImage(
		atlas,
		index * sourceWidth,
		row * sourceHeight,
		sourceWidth,
		sourceHeight,
		x,
		y,
		cell.width,
		cell.height,
	)
}

/** Flowing sine bands plus the pointer ripple; `row` and `column` are the one-axis terms. */
function asciiDensity(
	frame: Frame,
	x: number,
	y: number,
	seeds: [number, number],
	row: number,
	column: number,
) {
	const { t, pointer, W, H } = frame
	const u = x * 0.0052 + seeds[0]
	const v = y * 0.0075 + seeds[1]
	let n = Math.sin(u * 1.6 + t * 0.32 + row * 1.7) * 0.5
	n += Math.sin(v * 2.0 - t * 0.26 + column * 1.5) * 0.34
	n += Math.sin((u - v) * 3.1 + t * 0.55) * 0.16
	n = n * 0.5 + 0.5
	if (frame.interactive && pointer.inside) {
		const distance = Math.hypot(x - pointer.x * W, y - pointer.y * H)
		n += 0.34 * Math.sin(distance * 0.05 - t * 3.4) * Math.exp(-distance / 220)
	}
	return clamp01(n) ** 1.45
}

/** Density-mapped ASCII field: flowing sine bands with a pointer ripple. */
export const ascii: Scene = (random) => {
	const sprites = spriteCache()
	const seeds: [number, number] = [random() * 40, random() * 40]
	const backdrop = backdropCache()
	// Well under body text size, so the field reads as texture behind the page, not as more text.
	const cell = { width: 7, height: 10 }
	// Glyphs persist between frames on their own layer; only cells whose glyph changed are redrawn.
	const layer = context2d(document.createElement("canvas"))
	let codes = new Int8Array(0)
	let drawnWith: HTMLCanvasElement | null = null
	return (frame) => {
		const { W, H, colors } = frame
		const dark = isDark(frame)
		const bg = dark ? mixHex(colors.bg, "#0c0c0e", 0.5) : mixHex(colors.bg, "#f3ead7", 0.62)
		backdrop(frame, (base) => {
			const reach = Math.max(W, H)
			paintFill(base, W, H, bg)
			paintGlow(base, W * 0.82, H * 0.12, reach * 0.6, colors.accent, dark ? 0.16 : 0.1, 0.35)
			const second = hueShift(colors.accent, -40)
			paintGlow(base, W * 0.08, H * 0.95, reach * 0.45, second, dark ? 0.1 : 0.06, 0.35)
		})
		const ink = dark ? mixHex(bg, "#f4f1ea", 0.7) : mixHex(bg, colors.ink, 0.62)
		const accent = dark
			? mixHex(colors.accent, "#ffffff", 0.15)
			: mixHex(colors.accent, colors.ink, 0.25)
		const font = `500 8.5px "JetBrains Mono", ui-monospace, monospace`
		const top = ASCII_RAMP.length - 1
		// Alpha follows density, so it is baked per glyph and the loop never changes canvas state.
		const alpha = (index: number) => (dark ? 0.16 : 0.2) + (index / top) * 0.62
		const atlas = glyphAtlas(sprites, ASCII_RAMP, cell, frame.ratio, [ink, accent], font, alpha)
		const { t, w, h, ratio } = frame
		if (layer.canvas.width !== w || layer.canvas.height !== h || drawnWith !== atlas) {
			Object.assign(layer.canvas, { width: w, height: h })
			layer.setTransform(ratio, 0, 0, ratio, 0, 0)
			codes = new Int8Array(Math.ceil(W / cell.width) * Math.ceil(H / cell.height))
			drawnWith = atlas
		}
		const target = { ...frame, ctx: layer }
		const columns: number[] = []
		for (let x = 0; x < W; x += cell.width)
			columns.push(Math.sin((x * 0.0052 + seeds[0]) * 0.85 + t * 0.14))
		let slot = 0
		for (let y = 0; y < H; y += cell.height) {
			const row = Math.sin((y * 0.0075 + seeds[1]) * 1.25 - t * 0.21)
			for (let x = 0, column = 0; x < W; x += cell.width, column++, slot++) {
				const n = asciiDensity(frame, x, y, seeds, row, columns[column])
				const index = Math.round(n * top)
				const accentRow = n > 0.7 ? 1 : 0
				const code = index ? index * 2 + accentRow : 0
				if (code === codes[slot]) continue
				codes[slot] = code
				layer.clearRect(x, y, cell.width, cell.height)
				if (index) drawGlyph(target, atlas, cell, index, accentRow, x, y)
			}
		}
		frame.ctx.save()
		frame.ctx.setTransform(1, 0, 0, 1, 0, 0)
		frame.ctx.drawImage(layer.canvas, 0, 0)
		frame.ctx.restore()
	}
}
