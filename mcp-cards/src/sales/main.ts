import { connect, type Json } from "../shared/bridge"
import {
	footer,
	h,
	mount,
	onResult,
	pill,
	showLoading,
	stagger,
	staggerAll,
	titleBlock,
} from "../shared/dom"
import { formatCount, formatMoney, plural } from "../shared/format"

const CHART_DAYS = 30

function stat(label: string, figure: string): HTMLElement {
	return h(
		"div",
		{ class: "stat" },
		h("div", { class: "meta" }, label),
		h("div", { class: "figure" }, figure),
	)
}

// Daily bars, newest on the right; values are already summed per day.
function chart(values: number[]): SVGElement | null {
	if (!values.some((value) => value > 0)) return null
	const max = Math.max(...values)
	const width = 300
	const height = 72
	const slot = width / values.length
	const bars = values
		.map((value, index) => {
			const barHeight = value ? Math.max(2, (value / max) * height) : 0
			return `<rect x="${(index * slot + 1).toFixed(1)}" y="${(height - barHeight).toFixed(1)}" width="${Math.max(1, slot - 2).toFixed(1)}" height="${barHeight.toFixed(1)}" rx="1.5"/>`
		})
		.join("")
	const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg")
	svg.setAttribute("viewBox", `0 0 ${width} ${height}`)
	svg.setAttribute("preserveAspectRatio", "none")
	svg.setAttribute("class", "chart")
	svg.setAttribute("aria-hidden", "true")
	svg.setAttribute("fill", "currentColor")
	svg.innerHTML = bars // numbers computed here, never tool text
	return svg
}

function dailyTotals(rows: Json[], value: (row: Json) => number): number[] {
	const byDate = new Map<string, number>()
	for (const row of rows) byDate.set(row.date, (byDate.get(row.date) ?? 0) + value(row))
	return [...byDate.entries()]
		.toSorted(([a], [b]) => a.localeCompare(b))
		.slice(-CHART_DAYS)
		.map(([, total]) => total)
}

function tierRows(tiers: Json[]): HTMLElement[] {
	const max = Math.max(1, ...tiers.map((tier) => tier.count))
	return tiers.map((tier) =>
		h(
			"div",
			{ class: "row" },
			h(
				"span",
				{ class: "value stack" },
				h("span", {}, tier.ticket_type),
				h("div", { class: "bar" }, h("i", { style: `width:${(tier.count / max) * 100}%` })),
			),
			h("span", { class: "num strong" }, formatCount(tier.count)),
		),
	)
}

// get_sales_summary: money collected, per currency.
function renderSales(summary: Json) {
	const currencies: Json[] = summary.currencies ?? []
	if (!currencies.length)
		return mount(
			...titleBlock("Sales", pill("No sales yet")),
			footer("Paid bookings show up here."),
		)
	const tickets = currencies.reduce((total, currency) => total + currency.tickets, 0)
	const revenue = currencies
		.map((currency) => formatMoney(currency.net, currency.currency))
		.join(" · ")
	const refunded = currencies.filter((currency) => currency.refunded > 0)
	const stats = h(
		"div",
		{ class: "stats" },
		stat("Tickets sold", formatCount(tickets)),
		stat("Revenue", revenue),
		refunded.length
			? stat(
					"Refunded",
					refunded.map((currency) => formatMoney(currency.refunded, currency.currency)).join(" · "),
				)
			: null,
	)
	const graph =
		currencies.length === 1 ? chart(dailyTotals(summary.daily ?? [], (row) => row.collected)) : null
	staggerAll([stats, graph], 40, 60)
	const bookings = currencies.reduce((total, currency) => total + currency.bookings, 0)
	mount(
		...titleBlock("Sales", pill(plural(bookings, "booking"))),
		stats,
		graph,
		footer(graph ? `Collected per day, last ${CHART_DAYS} days.` : "Net of refunds."),
	)
}

// get_registration_trend: registrations per day and per tier.
function renderTrend(trend: Json) {
	const tiers: Json[] = (trend.by_ticket_type ?? []).filter((tier: Json) => tier.count > 0)
	const graph = chart(dailyTotals(trend.per_day ?? [], (row) => row.count))
	const rows = tierRows(tiers)
	staggerAll(rows, 120, 30)
	mount(
		...titleBlock("Registrations", pill(plural(trend.total ?? 0, "ticket"))),
		graph && stagger(graph, 40),
		rows.length ? h("div", { class: "rows" }, ...rows) : null,
		footer(
			!trend.total
				? "No registrations yet."
				: graph
					? "Tickets per day and per tier."
					: "Tickets per tier; none in recent days.",
		),
	)
}

// get_registration_breakdown: attendees grouped by one answer, such as their company.
function renderBreakdown(breakdown: Json) {
	const groups: Json[] = (breakdown.groups ?? []).map((group: Json) => ({
		ticket_type: group.answer,
		count: group.count,
	}))
	const rows = tierRows(groups.slice(0, 12))
	staggerAll(rows, 60, 25)
	const rest =
		groups.length > 12 ? `Top 12 of ${groups.length} answers.` : "Confirmed attendees only."
	mount(
		...titleBlock(
			`By ${(breakdown.question ?? "answer").replaceAll("_", " ")}`,
			pill(plural(breakdown.total ?? 0, "attendee")),
		),
		rows.length ? h("div", { class: "rows" }, ...rows) : null,
		footer(rows.length ? rest : "No confirmed attendees yet."),
	)
}

showLoading("Loading sales…")
connect("buzz-sales-card", {
	onResult: onResult((data) => {
		if ("groups" in data) renderBreakdown(data)
		else if ("per_day" in data) renderTrend(data)
		else renderSales(data)
	}),
	onCancelled: () => showLoading("Cancelled"),
})
