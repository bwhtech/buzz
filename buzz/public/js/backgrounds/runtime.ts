// Canvas sizing, a frame loop capped per style that pauses when hidden or offscreen, a still frame
// under reduced motion, smoothed pointer input, and colour helpers shared by every background engine.

const STILL_SECONDS = 6
const MAX_DELTA = 0.1
/** How early the sleep between frames hands back to requestAnimationFrame, so 30fps on a 60Hz
 * screen lands on every second vblank instead of alternating two and three. */
const WAKE_LEAD_MS = 5

export type Mode = "light" | "dark"
export type Random = () => number

export interface Colours {
	bg: string
	surface: string
	accent: string
	ink: string
}

export interface PointerState {
	x: number
	y: number
	inside: number
}

/** What every engine draws from: the same values a canvas scene's frame carries. */
export interface RenderInput {
	t: number
	colors: Colours
	mode: Mode
	pointer: PointerState
	interactive: boolean
	reduced: boolean
}

/** One engine (CSS, WebGL2 or Canvas 2D) drawing a style into its own element. */
export interface Renderer {
	element: HTMLElement
	/** Frame budget for the shared loop; 0 when the element animates itself on the compositor. */
	fps: number
	render(input: RenderInput): void
	/** A static copy of the current look, laid over the live one for cross-fades. */
	snapshot(): HTMLElement
	sample(columns: number, rows: number): string[]
	destroy(): void
}

/** Device pixels per CSS pixel: the screen's ratio up to `cap`. */
export const pixelRatio = (cap: number) => Math.min(devicePixelRatio || 1, cap)

/** A 2D context, which a fresh canvas always has; null means the browser is out of memory. */
export function context2d(
	canvas: HTMLCanvasElement,
	options?: CanvasRenderingContext2DSettings,
): CanvasRenderingContext2D {
	const context = canvas.getContext("2d", options)
	if (!context) throw new Error("Canvas 2D is not available")
	return context
}

/** FNV-1a seed, then xorshift: the same seeding event_banner.ts uses. */
export function randomFrom(seed: string): Random {
	let state = 2166136261
	for (const character of seed || "buzz") {
		state = Math.imul(state ^ character.charCodeAt(0), 16777619)
	}
	return () => {
		state ^= state << 13
		state ^= state >>> 17
		state ^= state << 5
		return (state >>> 0) / 4294967296
	}
}

export function hexToRgb(hex: string): [number, number, number] {
	let value = (hex || "#000").replace("#", "").trim()
	if (value.length === 3) value = [...value].map((character) => character + character).join("")
	const number = parseInt(value.slice(0, 6), 16) || 0
	return [(number >> 16) & 255, (number >> 8) & 255, number & 255]
}

export const toHex = (channels: number[]) =>
	"#" + channels.map((value) => Math.round(value).toString(16).padStart(2, "0")).join("")

export function rgba(hex: string, alpha = 1): string {
	const [r, g, b] = hexToRgb(hex)
	return `rgba(${r},${g},${b},${alpha})`
}

export function mixHex(a: string, b: string, amount: number): string {
	const from = hexToRgb(a)
	const to = hexToRgb(b)
	return toHex(from.map((value, index) => value + (to[index] - value) * amount))
}

export function luminance(hex: string): number {
	const [r, g, b] = hexToRgb(hex).map((value) => {
		const channel = value / 255
		return channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4
	})
	return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** A damped spring stepped in 60Hz units, so 120Hz and 60Hz screens move alike. */
export class Spring {
	value: number
	target: number
	velocity = 0

	constructor(value = 0) {
		this.value = value
		this.target = value
	}

	step(stiffness = 0.06, damping = 0.82, delta = 1 / 60) {
		const steps = Math.max(0.25, Math.min(6, delta * 60))
		this.velocity =
			(this.velocity + (this.target - this.value) * stiffness * steps) * damping ** steps
		this.value += this.velocity * steps
	}
}

const reducedQuery = matchMedia("(prefers-reduced-motion: reduce)")
export const prefersReducedMotion = () => reducedQuery.matches

/** Pointer position in 0..1 of the element box, smoothed by springs. */
export class PointerInput {
	x = new Spring(0.5)
	y = new Spring(0.5)
	inside = 0
	private enabled = false
	private readonly element: Element
	private readonly onMove = (event: PointerEvent) => this.move(event)

	constructor(element: Element, enabled = true) {
		this.element = element
		this.setEnabled(enabled)
	}

	setEnabled(enabled: boolean) {
		if (enabled === this.enabled) return
		this.enabled = enabled
		if (enabled) addEventListener("pointermove", this.onMove, { passive: true })
		else {
			removeEventListener("pointermove", this.onMove)
			this.inside = 0
		}
	}

	move(event: PointerEvent) {
		const box = this.element.getBoundingClientRect()
		const x = (event.clientX - box.left) / Math.max(box.width, 1)
		const y = (event.clientY - box.top) / Math.max(box.height, 1)
		this.inside = x >= 0 && x <= 1 && y >= 0 && y <= 1 ? 1 : 0
		this.x.target = Math.min(1.2, Math.max(-0.2, x))
		this.y.target = Math.min(1.2, Math.max(-0.2, y))
	}

	step(delta = 1 / 60) {
		this.x.step(0.06, 0.82, delta)
		this.y.step(0.06, 0.82, delta)
	}

	destroy() {
		this.setEnabled(false)
	}
}

/** How long the art holds still after the page restyles (mode, colour, font), so the restyle gets the frames. */
export const RESTYLE_PAUSE_MS = 600

/** Runs render(seconds, delta) at most `fps` times a second while visible, or once with a still frame. */
export class FrameLoop {
	private frame = 0
	private timer = 0
	private elapsed = 0
	private last = 0
	private isOnScreen = true
	private isDestroyed = false
	/** Holds the last drawn frame, e.g. while the page restyles around it. */
	isPaused = false
	private readonly intersection: IntersectionObserver
	private readonly minInterval: number

	constructor(
		element: Element,
		private readonly render: (seconds: number, delta: number) => void,
		private readonly isStill: () => boolean,
		fps: number,
	) {
		this.minInterval = 1000 / fps
		document.addEventListener("visibilitychange", this.sync)
		reducedQuery.addEventListener("change", this.sync)
		this.intersection = new IntersectionObserver(([entry]) => {
			this.isOnScreen = entry.isIntersecting
			this.sync()
		})
		this.intersection.observe(element)
	}

	get isRunning() {
		return (
			!this.isDestroyed && !this.isPaused && !document.hidden && this.isOnScreen && !this.isStill()
		)
	}

	get isScheduled() {
		return Boolean(this.frame || this.timer)
	}

	sync = () => {
		if (this.isRunning && !this.isScheduled) {
			this.last = performance.now() - this.minInterval
			this.frame = requestAnimationFrame(this.tick)
		} else if (!this.isRunning) {
			this.cancel()
			this.redraw()
		}
	}

	redraw() {
		if (this.isScheduled || this.isDestroyed) return
		this.render(this.isStill() ? STILL_SECONDS : this.elapsed, 0)
	}

	// The rAF timestamp can trail by a frame after a sleep, so the clock is read directly.
	private tick = () => {
		this.frame = 0
		const now = performance.now()
		const delta = Math.min(MAX_DELTA, (now - this.last) / 1000)
		this.last = now
		this.elapsed += delta
		this.render(this.elapsed, delta)
		// Each requestAnimationFrame runs a full main-frame lifecycle, so sleep through skipped vblanks.
		const spent = performance.now() - now
		this.timer = window.setTimeout(this.wake, this.minInterval - WAKE_LEAD_MS - spent)
	}

	private wake = () => {
		this.timer = 0
		this.frame = requestAnimationFrame(this.tick)
	}

	private cancel() {
		cancelAnimationFrame(this.frame)
		clearTimeout(this.timer)
		this.frame = this.timer = 0
	}

	destroy() {
		this.isDestroyed = true
		this.cancel()
		this.intersection.disconnect()
		document.removeEventListener("visibilitychange", this.sync)
		reducedQuery.removeEventListener("change", this.sync)
	}
}

/** Sizes a canvas to its box at a capped pixel ratio. */
export function fitCanvas(canvas: HTMLCanvasElement, ratio: number) {
	const width = Math.max(1, Math.floor(canvas.clientWidth * ratio))
	const height = Math.max(1, Math.floor(canvas.clientHeight * ratio))
	if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height })
}
