import { ascii } from "./ambient"
import { createCanvasRenderer, createPainter } from "./canvasEngine"
import { type Scene, hueShift, mixHex, paintFill, rgba } from "./paint"
import {
	type Colours,
	FrameLoop,
	type Mode,
	PointerInput,
	prefersReducedMotion,
	randomFrom,
} from "./runtime"

export interface BackgroundStyle {
	id: string
	name: string
	/** Canvas 2D scene: thumbnails, readability samples and the live frame. */
	scene: Scene
	/** Frame budget while animating; 0 draws one still frame. */
	fps: number
	/** Highest device pixel ratio the backing store follows. */
	maxRatio: number
}

export interface BackgroundFamily {
	id: string
	name: string
	styles: BackgroundStyle[]
}

const STILL_TIME = 6

const solid: Scene =
	() =>
	({ ctx, W, H, colors }) =>
		paintFill(ctx, W, H, colors.bg)

export const FAMILIES: BackgroundFamily[] = [
	{
		id: "minimal",
		name: "Minimal",
		styles: [{ id: "solid", name: "Solid", scene: solid, fps: 0, maxRatio: 1.5 }],
	},
	{
		id: "ambient",
		name: "Ambient",
		styles: [{ id: "ascii", name: "ASCII", scene: ascii, fps: 24, maxRatio: 1.5 }],
	},
]

export const STYLES_BY_FAMILY: Record<string, BackgroundStyle[]> = Object.fromEntries(
	FAMILIES.map((family) => [family.id, family.styles]),
)

/** The family and style for a pair of ids; unknown ids are a caller bug, so they throw. */
export function getStyle(familyId: string, styleId: string) {
	const family = FAMILIES.find((entry) => entry.id === familyId)
	const found = family?.styles.find((entry) => entry.id === styleId)
	if (!family || !found) throw new Error(`Unknown page background ${familyId}/${styleId}`)
	return { family, style: found }
}

/** Fades an element out over the content beneath it, then removes it. */
function fadeOut(element: HTMLElement, reduced: boolean) {
	element.style.transition = `opacity ${reduced ? 120 : 260}ms cubic-bezier(0.23, 1, 0.32, 1)`
	requestAnimationFrame(() => (element.style.opacity = "0"))
	setTimeout(() => element.remove(), reduced ? 180 : 320)
}

export interface BackgroundOptions {
	colors: Colours
	mode: Mode
	/** null follows prefers-reduced-motion. */
	reducedMotion: boolean | null
	interactive: boolean
	seed: string
	/** Holds the current frame instead of animating. */
	paused: boolean
}

export interface Background {
	/** The background's canvas element. */
	canvas: HTMLElement
	family: BackgroundFamily
	style: BackgroundStyle
	update(next: Partial<BackgroundOptions> & { crossfade?: boolean }): void
	destroy(options?: { fade?: boolean }): void
	sampleColours(columns?: number, rows?: number): string[]
}

/** Mounts a page background into `container`; the controller updates, samples and destroys it. */
export function mountBackground(
	container: HTMLElement,
	familyId: string,
	styleId: string,
	initial: Partial<BackgroundOptions> & Pick<BackgroundOptions, "colors">,
): Background {
	const { family, style: entry } = getStyle(familyId, styleId)
	let options: BackgroundOptions = {
		mode: "dark",
		reducedMotion: null,
		interactive: true,
		paused: false,
		seed: "buzz",
		...initial,
	}
	const renderer = createCanvasRenderer(entry.scene, `${options.seed}:${entry.id}`, entry)
	const element = renderer.element
	element.classList.add("buzz-stage-canvas")
	element.dataset.background = `${family.id}/${entry.id}`
	element.setAttribute("aria-hidden", "true")
	container.prepend(element)

	const isReduced = () => options.reducedMotion ?? prefersReducedMotion()
	const isStill = () => isReduced() || !renderer.fps
	const isInteractive = () => options.interactive && !isStill()
	const pointer = new PointerInput(container, isInteractive())

	const render = (seconds: number, delta: number) => {
		pointer.step(delta || 1 / 60)
		const interactive = isInteractive()
		renderer.render({
			t: seconds,
			colors: options.colors,
			mode: options.mode,
			pointer: interactive
				? { x: pointer.x.value, y: pointer.y.value, inside: pointer.inside }
				: { x: 0.5, y: 0.5, inside: 0 },
			interactive,
			reduced: isReduced(),
		})
	}
	/** Lays a still copy of the current look on top and fades it out, for cross-fades. */
	const fadeSnapshot = () => {
		const copy = renderer.snapshot()
		copy.className = element.className
		copy.setAttribute("aria-hidden", "true")
		container.append(copy)
		fadeOut(copy, isReduced())
	}
	const loop = new FrameLoop(container, render, isStill, renderer.fps || 1)
	loop.isPaused = options.paused
	const resize = new ResizeObserver(() => loop.redraw())
	resize.observe(element)
	loop.sync()

	return {
		canvas: element,
		family,
		style: entry,
		update(next) {
			if (next.crossfade) fadeSnapshot()
			options = { ...options, ...next }
			pointer.setEnabled(isInteractive())
			loop.isPaused = options.paused
			loop.sync()
			loop.redraw()
		},
		destroy({ fade = false } = {}) {
			loop.destroy()
			resize.disconnect()
			pointer.destroy()
			if (fade) fadeSnapshot()
			renderer.destroy()
		},
		sampleColours: (columns = 16, rows = 10) => renderer.sample(columns, rows),
	}
}

function roundedRect(
	ctx: CanvasRenderingContext2D,
	x: number,
	y: number,
	width: number,
	height: number,
	radius: number,
	fill?: string | CanvasGradient,
	stroke?: string,
) {
	ctx.beginPath()
	ctx.roundRect(x, y, width, height, radius)
	if (fill) {
		ctx.fillStyle = fill
		ctx.fill()
	}
	if (stroke) {
		ctx.strokeStyle = stroke
		ctx.stroke()
	}
}

/** Buzz's event page in miniature, straight on the canvas: banner, text column and ticket card. */
function paintSilhouette(ctx: CanvasRenderingContext2D, W: number, H: number, colors: Colours) {
	const pageX = W * 0.22
	const pageWidth = W * 0.56
	const pad = pageWidth * 0.045
	const left = (pageWidth - pad * 3) * 0.7
	const right = (pageWidth - pad * 3) * 0.3
	ctx.lineWidth = 1
	const bannerX = pageX + pad
	const bannerY = H * 0.16 + pad
	const banner = ctx.createLinearGradient(bannerX, bannerY, bannerX + left, bannerY + left / 2)
	banner.addColorStop(0, mixHex(colors.accent, colors.surface, 0.15))
	banner.addColorStop(1, mixHex(hueShift(colors.accent, 50), colors.surface, 0.35))
	roundedRect(ctx, bannerX, bannerY, left, left / 2, W * 0.014, banner)
	const textY = bannerY + left / 2 + pad
	roundedRect(ctx, bannerX, textY, left * 0.72, H * 0.05, 3, rgba(colors.ink, 0.82))
	for (let line = 0; line < 4; line++) {
		roundedRect(
			ctx,
			bannerX,
			textY + H * (0.1 + line * 0.055),
			left * (line === 3 ? 0.55 : 0.92),
			H * 0.022,
			2,
			rgba(colors.ink, 0.22),
		)
	}
	const cardX = bannerX + left + pad
	roundedRect(
		ctx,
		cardX,
		bannerY,
		right,
		left * 0.44,
		W * 0.012,
		rgba(colors.surface, 0.74),
		rgba(colors.ink, 0.14),
	)
	roundedRect(
		ctx,
		cardX + right * 0.12,
		bannerY + left * 0.3,
		right * 0.76,
		left * 0.08,
		left * 0.04,
		colors.accent,
	)
	roundedRect(
		ctx,
		cardX + right * 0.12,
		bannerY + right * 0.16,
		right * 0.6,
		H * 0.03,
		2,
		rgba(colors.ink, 0.6),
	)
}

export interface ThumbOptions {
	colors: Colours
	mode?: Mode
	/** CSS pixels of the page the thumbnail shows. */
	span?: number
	silhouette?: boolean
	t?: number
}

/** Paints one still frame of a style into `canvas`, which the caller sizes in device pixels. */
export function renderStyleThumb(
	canvas: HTMLCanvasElement,
	familyId: string,
	styleId: string,
	{ colors, mode = "dark", span = 240, silhouette = false, t = STILL_TIME }: ThumbOptions,
) {
	const { style: entry } = getStyle(familyId, styleId)
	const pointer = { x: 0.5, y: 0.5, inside: 0 }
	const frame = createPainter(canvas)(canvas.width / span, {
		t,
		colors,
		mode,
		pointer,
		interactive: false,
		reduced: true,
	})
	entry.scene(randomFrom(`thumb:${entry.id}`))(frame)
	if (silhouette) paintSilhouette(frame.ctx, frame.W, frame.H, colors)
}
