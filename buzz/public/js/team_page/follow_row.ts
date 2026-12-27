// The second row under the site header: the community's name, tabs and Follow button, open while
// the community's own header is scrolled away. team.css draws it from the attributes set here.
import { reducedMotion } from "./page_data"

// The site header's height, and that plus the open row's, as in team.css.
const HEADER_LINE = 64
const ROW_LINE = 112
const PHONE_ROW_LINE = 152
// A scroll this soon after a key press, or after the page loads at a scroll position, gets no motion.
const INSTANT_MS = 500
const IN_USE = ':focus-visible, [aria-expanded="true"]'

// Reports when an element has gone above `line`, and when a fifth of it is back below: the gap
// keeps a page resting on the line from flickering.
function watchPast(element: Element, line: number, report: (past: boolean) => void) {
	const observer = new IntersectionObserver(
		(entries) => {
			const entry = entries[entries.length - 1]
			if (!entry.isIntersecting) report(entry.boundingClientRect.top < line)
			else if (entry.intersectionRatio >= 0.2) report(false)
		},
		{ rootMargin: `-${line}px 0px 0px`, threshold: [0, 0.2] },
	)
	observer.observe(element)
	return observer
}

// A panel picked from the row starts at its top, not at the old panel's scroll position.
function showPanelStart() {
	document
		.querySelector("[data-panel]:not([hidden])")
		?.scrollIntoView({ block: "start", behavior: "instant" })
}

export function wireFollowRow() {
	const row = document.querySelector<HTMLElement>(".follow-row")
	const header = document.querySelector<HTMLElement>(".team-identity")
	if (!row || !header || !document.querySelector(".buzz-navbar")) return

	const root = document.documentElement
	const follow = header.querySelector<HTMLElement>(".team-follow")
	const headerSlot = header.querySelector<HTMLElement>(".team-follow-slot")
	const rowSlot = row.querySelector<HTMLElement>(".team-follow-slot")
	const rowTabs = row.querySelector<HTMLElement>("[data-tab-buttons]")!
	const pageTabs = document.querySelector("main [data-tab-buttons]")
	const phone = matchMedia("(max-width: 640px)")
	let headerPast = false
	let tabsPast = false
	let instantUntil = performance.now() + INSTANT_MS

	const render = () => {
		// Neither the row nor its button moves under the keyboard or an open menu; focusout tries again.
		if (row.querySelector(IN_USE) || follow?.querySelector(IN_USE)) return
		const [from, to] = headerPast ? [headerSlot, rowSlot] : [rowSlot, headerSlot]
		const changes = headerPast === row.inert
		// Read before the writes below, while the layout is still clean
		const width = changes && from?.offsetWidth
		const focused = document.activeElement
		if (performance.now() < instantUntil) {
			root.toggleAttribute("data-follow-row-instant", true)
			setTimeout(() => root.removeAttribute("data-follow-row-instant"), 100)
		}
		root.toggleAttribute("data-follow-row-tabs", tabsPast)
		if (!changes) return
		root.dataset.followRow = headerPast ? "open" : "closed"
		row.inert = !headerPast
		if (!follow || !from || !to) return
		// The slot it leaves keeps its width, so nothing beside it shifts.
		from.style.width = `${width}px`
		to.style.width = ""
		to.append(follow)
		// Moving a node drops its focus, which would send the next Tab to the top of the page
		if (follow.contains(focused)) (focused as HTMLElement).focus({ preventScroll: true })
	}

	root.dataset.followRow = "closed"
	row.hidden = false
	watchPast(header, HEADER_LINE, (past) => {
		headerPast = past
		render()
	})
	if (pageTabs) {
		const watchTabs = () =>
			watchPast(pageTabs, phone.matches ? PHONE_ROW_LINE : ROW_LINE, (past) => {
				tabsPast = past
				render()
			})
		let observer = watchTabs()
		phone.addEventListener("change", () => {
			observer.disconnect()
			observer = watchTabs()
		})
	}
	document.addEventListener("focusout", () => requestAnimationFrame(render))
	// Safari gives a clicked button no focus, so its menu can close without a focusout
	if (follow) {
		const menu = new MutationObserver(() => requestAnimationFrame(render))
		menu.observe(follow, { subtree: true, attributeFilter: ["aria-expanded"] })
	}
	document.addEventListener("keydown", (event) => (instantUntil = event.timeStamp + INSTANT_MS))

	rowTabs.addEventListener("click", (event) => {
		if ((event.target as Element).closest(".es-pill")) showPanelStart()
	})
	rowTabs.addEventListener("keydown", (event) => {
		if (event.key === "ArrowRight" || event.key === "ArrowLeft") showPanelStart()
	})

	row.querySelector(".follow-row-identity")!.addEventListener("click", (event) => {
		const title = header.querySelector("h1")!
		title.tabIndex = -1
		title.focus({ preventScroll: true })
		// detail is 0 for a key press
		const smooth = (event as MouseEvent).detail > 0 && !reducedMotion.matches
		window.scrollTo({ top: 0, behavior: smooth ? "smooth" : "instant" })
	})
}
