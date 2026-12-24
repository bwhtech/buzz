import { cityRow, type RowCity } from "./cities"
import { Scene } from "./scene"

const LIST_LIMIT = 12

/**
 * Draws every city that has a drawing as a skyline. The root holds a canvas and one `a[data-city]`
 * per city to link to, busiest first. The links of cities that fit move over their drawings; the
 * rest stay a list below, folded behind a `button[data-more]` when it is long.
 */
export class Skyline {
	private readonly scene: Scene
	private readonly links: HTMLAnchorElement[]
	private readonly more: HTMLButtonElement | null
	private readonly row: RowCity[]
	private isOpen = false
	private width = 0

	constructor(private readonly root: HTMLElement) {
		this.scene = new Scene(root.querySelector("canvas")!)
		this.links = [...root.querySelectorAll<HTMLAnchorElement>("a[data-city]")]
		this.more = root.querySelector("button[data-more]")
		this.row = cityRow(this.links.map((link) => link.dataset.city ?? ""))
	}

	start() {
		this.more?.addEventListener("click", () => this.toggle())
		this.links.forEach((link, index) => this.watch(link, index))
		new ResizeObserver(() => this.resize()).observe(this.root)
		new MutationObserver(() => this.scene.recolour()).observe(document.documentElement, {
			attributeFilter: ["data-mode"],
		})
	}

	private resize() {
		if (this.width === this.root.clientWidth) return
		this.width = this.root.clientWidth
		this.scene.show(
			this.row.map(({ art }) => art),
			this.width,
		)
		this.root.style.setProperty("--skyline-height", `${this.scene.height}px`)
		this.placeLinks()
		this.fold()
	}

	private placeLinks() {
		const { places, cell } = this.scene
		this.links.forEach((link, i) => {
			const place = places[this.spotOf(i)]
			link.toggleAttribute("data-drawn", Boolean(place))
			link.style.left = place ? `${place.left * cell}px` : ""
			link.style.width = place ? `${place.width * cell}px` : ""
		})
	}

	/** Where a link's city stands in the row, whether or not that spot fits on the screen. */
	private spotOf(index: number): number {
		return this.row.findIndex((city) => city.index === index)
	}

	private fold() {
		const rest = this.links.filter((link) => !link.hasAttribute("data-drawn"))
		// One name behind a button would take as much room as the button
		const isLong = this.more !== null && rest.length > LIST_LIMIT + 1
		const folded = isLong && !this.isOpen ? rest.slice(LIST_LIMIT) : []
		for (const link of this.links) link.hidden = folded.includes(link)
		if (!this.more) return
		this.more.hidden = !isLong
		this.more.setAttribute("aria-expanded", String(this.isOpen))
		const { more = "", fewer = "" } = this.more.dataset
		this.more.textContent = this.isOpen
			? fewer
			: more.replace("{0}", String(rest.length - LIST_LIMIT))
	}

	private toggle() {
		this.isOpen = !this.isOpen
		this.fold()
	}

	/** Point the scene at a city while its link is hovered or reached by keyboard. */
	private watch(link: HTMLAnchorElement, index: number) {
		const point = () => link.hasAttribute("data-drawn") && this.scene.pointAt(this.spotOf(index))
		const leave = () => this.scene.pointAt(null)
		link.addEventListener("pointerenter", (event) => event.pointerType === "mouse" && point())
		link.addEventListener("pointerleave", leave)
		link.addEventListener("focus", () => link.matches(":focus-visible") && point())
		link.addEventListener("blur", leave)
	}
}
