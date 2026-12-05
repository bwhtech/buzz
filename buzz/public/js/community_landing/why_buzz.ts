// The "Built on Buzz" cards: the grid fades in once, and each card plays its demo on hover,
// or once in view where there is no hover.
export class WhyBuzz {
	static mount(section: HTMLElement) {
		new WhyBuzz(section).start()
	}

	private canHover = window.matchMedia("(hover: hover) and (pointer: fine)").matches

	constructor(private section: HTMLElement) {}

	start() {
		this.section.dataset.entrance = "waiting"
		this.onceInView(this.section, 0.15, () => (this.section.dataset.entrance = "entered"))
		for (const card of this.section.querySelectorAll<HTMLElement>("[data-feature-card]")) {
			if (this.canHover) this.playOnHover(card)
			else this.onceInView(card, 0.6, () => card.setAttribute("data-play", ""))
		}
	}

	private playOnHover(card: HTMLElement) {
		card.addEventListener("pointerenter", () => card.setAttribute("data-play", ""))
		card.addEventListener("pointerleave", () => card.removeAttribute("data-play"))
	}

	private onceInView(element: Element, threshold: number, callback: () => void) {
		const observer = new IntersectionObserver(
			([entry]) => {
				if (!entry.isIntersecting) return
				observer.disconnect()
				callback()
			},
			{ threshold },
		)
		observer.observe(element)
	}
}
