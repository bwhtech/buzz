import type { Frame, Scene } from "./paint"
import {
	type RenderInput,
	type Renderer,
	context2d,
	fitCanvas,
	pixelRatio,
	randomFrom,
} from "./runtime"

/** A frame builder for `canvas`: draws in CSS pixels, so scenes ignore the device ratio. */
export function createPainter(canvas: HTMLCanvasElement) {
	const ctx = context2d(canvas, { alpha: false })
	return (ratio: number, values: RenderInput): Frame => {
		const { width: w, height: h } = canvas
		ctx.setTransform(ratio, 0, 0, ratio, 0, 0)
		ctx.globalAlpha = 1
		ctx.globalCompositeOperation = "source-over"
		return { ctx, w, h, W: w / ratio, H: h / ratio, ratio, ...values }
	}
}

let sampler: CanvasRenderingContext2D | null = null

/** Average colours of a columns x rows grid over `source`, as hex strings. */
export function sampleCanvas(source: HTMLCanvasElement, columns: number, rows: number): string[] {
	sampler ??= context2d(document.createElement("canvas"), { willReadFrequently: true })
	Object.assign(sampler.canvas, { width: columns, height: rows })
	sampler.imageSmoothingQuality = "low"
	sampler.drawImage(source, 0, 0, columns, rows)
	const { data } = sampler.getImageData(0, 0, columns, rows)
	const colours: string[] = []
	for (let index = 0; index < data.length; index += 4) {
		colours.push(
			"#" +
				[data[index], data[index + 1], data[index + 2]]
					.map((value) => value.toString(16).padStart(2, "0"))
					.join(""),
		)
	}
	return colours
}

/** A same-size 2D copy of `canvas`, taken in the same task as its last draw. */
export function copyCanvas(canvas: HTMLCanvasElement): HTMLCanvasElement {
	const copy = Object.assign(document.createElement("canvas"), {
		width: canvas.width,
		height: canvas.height,
	})
	context2d(copy).drawImage(canvas, 0, 0)
	return copy
}

/** A Canvas 2D renderer for one scene. */
export function createCanvasRenderer(
	scene: Scene,
	seed: string,
	{ fps, maxRatio }: { fps: number; maxRatio: number },
): Renderer {
	const canvas = document.createElement("canvas")
	canvas.dataset.engine = "canvas"
	const paint = createPainter(canvas)
	const draw = scene(randomFrom(seed))
	return {
		element: canvas,
		fps,
		render(input) {
			const ratio = pixelRatio(maxRatio)
			fitCanvas(canvas, ratio)
			draw(paint(ratio, input))
		},
		snapshot: () => copyCanvas(canvas),
		sample: (columns, rows) => sampleCanvas(canvas, columns, rows),
		destroy: () => canvas.remove(),
	}
}
