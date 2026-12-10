import { type Background, mountBackground } from "./backgrounds/catalog"
import {
	type PageInks,
	applyReadability,
	cellsUnder,
	chooseReadability,
	clearReadability,
	startingOpacity,
} from "./backgrounds/readability"
import { type Colours, type Mode, RESTYLE_PAUSE_MS, context2d } from "./backgrounds/runtime"

interface ThemeDesign {
	family: string
	style: string
	palette: string | null
	fonts_url: string | null
}

const SAMPLE_COLUMNS = 16
const SAMPLE_ROWS = 10
const MEASURE_DELAY = 380

/** Resolves CSS colours (light-dark(), oklch, var()) to #rrggbb through a probe and a 1px canvas. */
class TokenReader {
	private readonly probe = document.createElement("span")
	private readonly pixel = context2d(
		Object.assign(document.createElement("canvas"), { width: 1, height: 1 }),
		{
			willReadFrequently: true,
		},
	)

	constructor() {
		this.probe.hidden = true
		document.body.append(this.probe)
	}

	read(token: string): string {
		this.probe.style.color = `var(--${token})`
		this.pixel.clearRect(0, 0, 1, 1)
		this.pixel.fillStyle = getComputedStyle(this.probe).color
		this.pixel.fillRect(0, 0, 1, 1)
		const [r, g, b] = this.pixel.getImageData(0, 0, 1, 1).data
		return "#" + [r, g, b].map((value) => value.toString(16).padStart(2, "0")).join("")
	}

	colours(): Colours {
		return {
			bg: this.read("page-bg"),
			surface: this.read("surface"),
			accent: this.read("accent"),
			ink: this.read("ink-strong"),
		}
	}

	inks(): PageInks {
		return {
			pageBg: this.read("page-bg"),
			title: this.read("ink-title"),
			strong: this.read("ink-strong"),
			body: this.read("ink-body"),
			muted: this.read("ink-muted"),
		}
	}
}

const pageMode = (root: HTMLElement): Mode => (root.dataset.mode === "light" ? "light" : "dark")

/** Draws the theme's page background behind the event page and keeps the text on it readable. */
export function mountEventDesign() {
	const script = document.getElementById("buzz-theme-design")
	const stage = document.querySelector<HTMLElement>(".buzz-stage-root")
	if (!script || !stage) return
	const design: ThemeDesign = JSON.parse(script.textContent || "{}")
	const root = document.documentElement
	const content = document.querySelector(".event-content") ?? document.body
	const tokens = new TokenReader()
	const isPlain = design.family === "minimal"
	root.toggleAttribute("data-bg-active", !isPlain)
	let opacity = isPlain ? 1 : startingOpacity(design.family)
	root.style.setProperty("--bg-opacity", String(opacity))

	const background: Background = mountBackground(stage, design.family, design.style, {
		colors: tokens.colours(),
		mode: pageMode(root),
		seed: location.pathname,
	})

	const measure = () => {
		const cells = cellsUnder(
			background.sampleColours(SAMPLE_COLUMNS, SAMPLE_ROWS),
			SAMPLE_COLUMNS,
			SAMPLE_ROWS,
			content.getBoundingClientRect(),
		)
		if (!cells.length) return
		clearReadability(root)
		const readability = chooseReadability(
			cells,
			tokens.inks(),
			pageMode(root),
			design.family,
			opacity,
		)
		opacity = readability.opacity
		applyReadability(root, readability)
	}
	let timer = 0
	const scheduleMeasure = () => {
		clearTimeout(timer)
		timer = window.setTimeout(measure, MEASURE_DELAY)
	}

	// The page's mode toggle flips data-mode; light-dark() tokens follow, so the stage re-reads them.
	// The art holds still while the page restyles, then picks up where it stopped.
	let resumeTimer = 0
	new MutationObserver(() => {
		clearReadability(root)
		background.update({ colors: tokens.colours(), mode: pageMode(root), crossfade: true, paused: true })
		clearTimeout(resumeTimer)
		resumeTimer = window.setTimeout(() => background.update({ paused: false }), RESTYLE_PAUSE_MS)
		scheduleMeasure()
	}).observe(root, { attributes: true, attributeFilter: ["data-mode"] })

	addEventListener("scroll", scheduleMeasure, { passive: true })
	addEventListener("resize", scheduleMeasure, { passive: true })
	document.fonts.ready.then(() => {
		background.update({})
		scheduleMeasure()
	})
	scheduleMeasure()
}
