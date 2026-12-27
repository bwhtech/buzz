import { EASE_OUT, type PageData, reducedMotion } from "./page_data"

// 1 January 2023 was a Sunday, the first column.
const WEEK = Array.from({ length: 7 }, (_, day) => new Date(2023, 0, 1 + day))
const weekdayFormat = new Intl.DateTimeFormat(undefined, { weekday: "narrow" })
const monthFormat = new Intl.DateTimeFormat(undefined, { month: "long", year: "numeric" })
const spokenFormat = new Intl.DateTimeFormat(undefined, {
	weekday: "long",
	month: "long",
	day: "numeric",
})

// Swedish dates are written YYYY-MM-DD, the form the page data uses.
const isoDateFormat = new Intl.DateTimeFormat("sv-SE")

const DAY_STEPS: Record<string, number> = {
	ArrowLeft: -1,
	ArrowRight: 1,
	ArrowUp: -7,
	ArrowDown: 7,
}
const MONTH_STEPS: Record<string, number> = { PageUp: -1, PageDown: 1 }

const parse = (date: string) => new Date(`${date}T00:00`)
const firstOfMonth = (date: Date) => new Date(date.getFullYear(), date.getMonth(), 1)

function addDays(date: string, days: number): string {
	const next = parse(date)
	next.setDate(next.getDate() + days)
	return isoDateFormat.format(next)
}

// The same day of another month, or that month's last day when it is shorter.
function addMonths(date: string, months: number): string {
	const from = parse(date)
	const last = new Date(from.getFullYear(), from.getMonth() + months + 1, 0).getDate()
	const day = Math.min(from.getDate(), last)
	return isoDateFormat.format(new Date(from.getFullYear(), from.getMonth() + months, day))
}

/** A month grid with a bar under each day that has an event; picking one filters the list. */
export class MonthCalendar {
	private month: Date
	private eventCounts = new Map<string, number>()
	private picked = ""
	// The day the arrow keys are on: the grid's single tab stop.
	private focused = ""
	private grid: HTMLElement
	private todayButton: HTMLButtonElement

	constructor(
		private root: HTMLElement,
		private data: PageData,
		private onPick: (date: string, withPointer: boolean) => void,
	) {
		this.month = firstOfMonth(parse(data.today))
		for (const { date } of [...data.upcoming, ...data.past]) {
			this.eventCounts.set(date, (this.eventCounts.get(date) || 0) + 1)
		}
		this.grid = root.querySelector<HTMLElement>("[data-calendar-grid]")!
		this.todayButton = root.querySelector<HTMLButtonElement>("[data-calendar-today]")!
		for (const button of root.querySelectorAll<HTMLButtonElement>("[data-calendar-step]")) {
			button.addEventListener("click", (event) => {
				const months = Number(button.dataset.calendarStep)
				const month = new Date(this.month.getFullYear(), this.month.getMonth() + months, 1)
				this.showMonth(month, event.detail > 0 ? months : 0)
			})
		}
		this.todayButton.addEventListener("click", (event) => this.showToday(event.detail > 0))
		this.grid.addEventListener("click", (event) => this.pick(event))
		this.grid.addEventListener("keydown", (event) => this.moveFocus(event))
	}

	showPicked(date: string) {
		this.picked = date
		if (date) this.focused = date
		this.paint()
	}

	// Where focus returns after the date is cleared from outside the grid.
	focusDay() {
		this.grid.querySelector<HTMLElement>('[tabindex="0"]')?.focus({ preventScroll: true })
	}

	render() {
		this.root.querySelector("[data-calendar-title]")!.textContent = monthFormat.format(this.month)
		this.grid.replaceChildren(
			...WEEK.map((day) => this.weekday(day)),
			...this.emptyCells(),
			...this.dayCells(),
		)
		this.todayButton.hidden =
			this.month.getTime() === firstOfMonth(parse(this.data.today)).getTime()
		this.paint()
	}

	// Arabic and Persian read the grid from right to left.
	private get inlineSign(): number {
		return getComputedStyle(this.grid).direction === "rtl" ? -1 : 1
	}

	// The sign of `direction` slides the new month in from that side; 0, for keyboard moves, does not.
	private showMonth(month: Date, direction: number) {
		this.month = month
		this.render()
		if (!direction) return
		const shift = reducedMotion.matches ? 0 : Math.sign(direction) * 12 * this.inlineSign
		this.grid.animate(
			[
				{ opacity: 0, transform: `translateX(${shift}px)` },
				{ opacity: 1, transform: "none" },
			],
			{ duration: 180, easing: EASE_OUT },
		)
	}

	private showToday(withPointer: boolean) {
		const month = firstOfMonth(parse(this.data.today))
		this.focused = this.data.today
		this.showMonth(month, withPointer ? month.getTime() - this.month.getTime() : 0)
		// The button hides itself, so focus needs somewhere to go.
		this.focusDay()
	}

	private pick(event: MouseEvent) {
		const cell = (event.target as Element).closest<HTMLElement>("[data-date]")
		if (!cell || cell.hasAttribute("aria-disabled")) return
		this.focused = cell.dataset.date!
		this.onPick(this.focused, event.detail > 0)
	}

	private moveFocus(event: KeyboardEvent) {
		// With a modifier these are the browser's own shortcuts
		if (event.altKey || event.ctrlKey || event.metaKey) return
		const from = (event.target as HTMLElement).dataset.date
		const sideways = event.key === "ArrowLeft" || event.key === "ArrowRight"
		const days = DAY_STEPS[event.key] * (sideways ? this.inlineSign : 1)
		const months = MONTH_STEPS[event.key]
		if (!from || (!days && !months)) return
		event.preventDefault()
		this.focused = days ? addDays(from, days) : addMonths(from, months)
		const month = firstOfMonth(parse(this.focused))
		if (month.getTime() !== this.month.getTime()) this.showMonth(month, 0)
		else this.paint()
		this.focusDay()
	}

	private paint() {
		const cells = [...this.grid.querySelectorAll<HTMLElement>("[data-date]")]
		const byDate = (date: string) => cells.find((cell) => cell.dataset.date === date)
		const tabStop =
			byDate(this.focused) ||
			byDate(this.picked) ||
			byDate(this.data.today) ||
			cells.find((cell) => !cell.hasAttribute("aria-disabled")) ||
			cells[0]
		for (const cell of cells) {
			cell.tabIndex = cell === tabStop ? 0 : -1
			if (cell.hasAttribute("aria-disabled")) continue
			cell.setAttribute("aria-pressed", String(cell.dataset.date === this.picked))
		}
	}

	private weekday(day: Date): HTMLElement {
		const cell = document.createElement("span")
		cell.className = "calendar-weekday"
		cell.textContent = weekdayFormat.format(day)
		return cell
	}

	private emptyCells(): HTMLElement[] {
		return Array.from({ length: this.month.getDay() }, () => document.createElement("span"))
	}

	private dayCells(): HTMLElement[] {
		const count = new Date(this.month.getFullYear(), this.month.getMonth() + 1, 0).getDate()
		return Array.from({ length: count }, (_, index) => this.dayCell(index + 1))
	}

	private dayCell(number: number): HTMLElement {
		const date = isoDateFormat.format(
			new Date(this.month.getFullYear(), this.month.getMonth(), number),
		)
		const count = this.eventCounts.get(date) || 0
		const cell = Object.assign(document.createElement("button"), {
			type: "button",
			className: "calendar-day",
			textContent: String(number),
		})
		cell.dataset.date = date
		cell.toggleAttribute("data-today", date === this.data.today)
		cell.toggleAttribute("data-past", date < this.data.today)
		cell.setAttribute("aria-label", this.dayLabel(spokenFormat.format(parse(date)), count))
		if (count) {
			cell.append(Object.assign(document.createElement("span"), { className: "calendar-bar" }))
		} else cell.setAttribute("aria-disabled", "true")
		return cell
	}

	// The wording is translated by the server and carried on the calendar's data attributes.
	private dayLabel(day: string, count: number): string {
		const { dayNone, dayOne, dayMany } = this.root.dataset
		const template = count === 0 ? dayNone! : count === 1 ? dayOne! : dayMany!
		return template.replace("{0}", day).replace("{1}", String(count))
	}
}
