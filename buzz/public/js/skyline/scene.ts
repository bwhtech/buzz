import { inkColours } from "./colours"
import { type CityArt, drawArt } from "./drawing"
import { FLOOR, Frame, type Standing } from "./frame"
import { gapsBetween, type Place, placeCities } from "./row"
import { Scenery } from "./scenery"
import { shadedSprite, type Sprite } from "./sprite"

const TALLEST = 106
const SKY_ROOM = 56
const HEIGHT = SKY_ROOM + TALLEST + FLOOR
const STEPS_PER_SECOND = 12
const LONGEST_STEP = 0.05
const DIM_SECONDS = 0.14
const ENTER = { seconds: 0.5, stagger: 0.06, last: 8 }
const ENTERED = ENTER.seconds + ENTER.stagger * ENTER.last
// The clock starts here, and stays here when motion is reduced
const START = 3
// How much of the picture has to be on screen before it plays
const VISIBLE_SHARE = 0.3

const clamp = (value: number) => Math.min(Math.max(value, 0), 1)

interface Look {
	colours: Uint32Array
	cities: Sprite[]
	scenery: Scenery
}

/** Paints the cities on a canvas, one art pixel per canvas pixel, only while it can be seen. */
export class Scene {
	places: Place[] = []
	/** Screen size of one art pixel: always a whole number of device pixels, so edges stay crisp. */
	cell = 1
	private readonly context: CanvasRenderingContext2D
	private readonly prefersStill = matchMedia("(prefers-reduced-motion: reduce)")
	private arts: CityArt[] = []
	private frame = new Frame(1, HEIGHT)
	private look: Look | null = null
	private dims: number[] = []
	private pointedAt: number | null = null
	private time = START
	private entered = 0
	private last = 0
	private request = 0
	private isVisible = false
	private painted = ""

	constructor(private readonly canvas: HTMLCanvasElement) {
		this.context = canvas.getContext("2d")!
		new IntersectionObserver(
			([entry]) => {
				this.isVisible = entry.isIntersecting
				this.wake()
			},
			{ threshold: VISIBLE_SHARE },
		).observe(canvas)
		this.prefersStill.addEventListener("change", () => this.wake())
	}

	get height(): number {
		return HEIGHT * this.cell
	}

	/** Stand as many of these cities as fit across the width, first ones first. */
	show(arts: CityArt[], width: number) {
		const ratio = devicePixelRatio || 1
		const devicePixels = Math.max(Math.round(ratio), 1)
		this.cell = devicePixels / ratio
		this.frame = new Frame(Math.max(Math.ceil((width * ratio) / devicePixels), 1), HEIGHT)
		this.places = placeCities(
			arts.map((art) => art.width),
			this.frame.width,
		)
		this.arts = arts.slice(0, this.places.length)
		this.dims = this.places.map(() => 0)
		this.pointedAt = null
		this.canvas.width = this.frame.width
		this.canvas.height = HEIGHT
		this.canvas.style.width = `${this.frame.width * this.cell}px`
		this.look = null
		this.refresh()
	}

	/** Take the page's colours again after its theme changed. */
	recolour() {
		this.look = null
		this.refresh()
	}

	/** Fade every city but this one; null brings them all back. */
	pointAt(index: number | null) {
		this.pointedAt = index
		this.wake()
	}

	private refresh() {
		this.painted = ""
		// Resizing empties a canvas, so paint before the browser shows the empty one
		if (this.isVisible) this.paint()
		this.wake()
	}

	private wake() {
		if (this.request || !this.isVisible) return
		this.last = performance.now()
		this.request = requestAnimationFrame((now) => this.tick(now))
	}

	private tick(now: number) {
		this.request = 0
		if (!this.isVisible) return
		this.advance(Math.min((now - this.last) / 1000, LONGEST_STEP))
		this.last = now
		this.paint()
		if (this.isBusy) this.request = requestAnimationFrame((next) => this.tick(next))
	}

	private get isBusy(): boolean {
		return !this.prefersStill.matches || this.dims.some((dim, i) => dim !== this.wantedDim(i))
	}

	private wantedDim(index: number): number {
		return this.pointedAt === null || this.pointedAt === index ? 0 : 1
	}

	private advance(seconds: number) {
		const isStill = this.prefersStill.matches
		this.time = isStill ? START : this.time + seconds
		this.entered = isStill ? ENTERED : Math.min(this.entered + seconds, ENTERED)
		const step = isStill ? 1 : seconds / DIM_SECONDS
		this.dims = this.dims.map((dim, i) =>
			this.wantedDim(i) ? Math.min(dim + step, 1) : Math.max(dim - step, 0),
		)
	}

	private paint() {
		const beat = Math.floor(this.time * STEPS_PER_SECOND)
		const state = [beat, this.entered, ...this.dims].join()
		if (state === this.painted) return
		this.painted = state
		this.look ??= this.prepare()
		this.draw(this.look, beat / STEPS_PER_SECOND)
	}

	/** Drawn on first sight, not on load: most visitors never reach the footer. */
	private prepare(): Look {
		const { colours, onDark } = inkColours(this.canvas.parentElement!)
		const cities = this.arts.map((art) => shadedSprite(drawArt(art), onDark))
		return { colours, cities, scenery: new Scenery(onDark) }
	}

	private draw({ colours, cities, scenery }: Look, time: number) {
		const { frame, places, dims } = this
		const faint = Math.max(...dims)
		frame.wipe()
		frame.hills()
		scenery.drawSky(frame, time)
		scenery.drawBlocks(frame, this.arrival(0))
		places.forEach(({ left }, i) => {
			frame.stand(cities[i], left, frame.horizon, { ...this.arrival(i), faint: dims[i] })
		})
		const gaps = gapsBetween(places, frame.width)
		scenery.drawStreet(frame, gaps, { ...this.arrival(2), faint })
		scenery.drawTraffic(frame, time, { faint })
		frame.water(time)
		scenery.drawBoats(frame, time)
		frame.paint(this.context, colours)
	}

	/** Cities rise out of the ground one after the other. */
	private arrival(order: number): Standing {
		const since = this.entered - Math.min(order, ENTER.last) * ENTER.stagger
		return { sunk: (1 - clamp(since / ENTER.seconds)) ** 4 }
	}
}
