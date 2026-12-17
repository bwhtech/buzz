import { type Json } from "../shared/bridge"
import { caption, footer, h, item, list, meter, mount, span, stagger } from "../shared/dom"
import { formatCount, formatMoney, plural } from "../shared/format"

const CHART_DAYS = 30
const TOP_GROUPS = 12

function figure(value: string, label: string): HTMLElement {
	return h("span", {}, h("b", {}, value), span("muted", label))
}

function chart(values: number[]): SVGElement | null {
	if (!values.some((value) => value > 0)) return null
	const max = Math.max(...values)
	const width = 300
	const height = 56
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
	return stagger(svg, 40)
}

function dateAxis(since: string, days: number): string[] {
	const start = new Date(`${since}T00:00:00Z`).getTime()
	return Array.from({ length: days }, (_, index) =>
		new Date(start + index * 86_400_000).toISOString().slice(0, 10),
	)
}

function daysAgo(days: number): string {
	const day = new Date()
	day.setDate(day.getDate() - days)
	return [day.getFullYear(), day.getMonth() + 1, day.getDate()]
		.map((part) => String(part).padStart(2, "0"))
		.join("-")
}

function dailyTotals(
	rows: Json[],
	value: (row: Json) => number,
	since?: string,
	days?: number,
): number[] {
	const byDate = new Map<string, number>()
	// Quiet days are left out of the rows, so the axis is laid out first and filled in.
	if (since && days) for (const day of dateAxis(since, days)) byDate.set(day, 0)
	for (const row of rows) byDate.set(row.date, (byDate.get(row.date) ?? 0) + value(row))
	return [...byDate.entries()]
		.toSorted(([a], [b]) => a.localeCompare(b))
		.slice(-(days ?? CHART_DAYS))
		.map(([, total]) => total)
}

function countItems(groups: { label: string; count: number }[], withMeter: boolean) {
	const max = Math.max(1, ...groups.map((group) => group.count))
	return groups.map((group) =>
		item(
			group.label,
			withMeter ? meter(group.count, max) : null,
			span("num", formatCount(group.count)),
		),
	)
}

export function renderSales(summary: Json) {
	const currencies: Json[] = summary.currencies ?? []
	if (!currencies.length)
		return mount(caption("Sales"), footer("No sales yet. Paid bookings show up here."))
	const tickets = currencies.reduce((total, currency) => total + currency.tickets, 0)
	const bookings = currencies.reduce((total, currency) => total + currency.bookings, 0)
	const money = (key: string) =>
		currencies
			.filter((currency) => currency[key] > 0)
			.map((currency) => formatMoney(currency[key], currency.currency))
			.join(" · ")
	const refunded = money("refunded")
	const graph =
		currencies.length === 1
			? chart(
					dailyTotals(
						summary.daily ?? [],
						(row) => row.collected,
						daysAgo(CHART_DAYS - 1),
						CHART_DAYS,
					),
				)
			: null
	mount(
		caption("Sales", span("num", plural(bookings, "booking"))),
		h(
			"div",
			{ class: "figures" },
			figure(money("net") || formatMoney(0, currencies[0].currency), "Net revenue"),
			figure(formatCount(tickets), "Tickets"),
			refunded ? figure(refunded, "Refunded") : null,
		),
		graph,
		footer(graph ? `Collected per day, last ${CHART_DAYS} days` : "Net of refunds"),
	)
}

export function renderTrend(trend: Json) {
	const tiers = (trend.by_ticket_type ?? [])
		.filter((tier: Json) => tier.count > 0)
		.map((tier: Json) => ({ label: tier.ticket_type, count: tier.count }))
	mount(
		caption("Registrations", span("num", plural(trend.total ?? 0, "ticket"))),
		chart(dailyTotals(trend.per_day ?? [], (row) => row.count, trend.since, trend.days)),
		list(countItems(tiers, false)),
		trend.total ? null : footer("No registrations yet."),
	)
}

export function renderBreakdown(breakdown: Json) {
	const groups = (breakdown.groups ?? []).map((group: Json) => ({
		label: group.answer,
		count: group.count,
	}))
	const question = (breakdown.question ?? "answer").replaceAll("_", " ")
	mount(
		caption(`Attendees by ${question}`, span("num", plural(breakdown.total ?? 0, "attendee"))),
		list(countItems(groups.slice(0, TOP_GROUPS), true)) ?? footer("No confirmed attendees yet."),
		footer(groups.length > TOP_GROUPS ? `Top ${TOP_GROUPS} of ${groups.length} answers` : ""),
	)
}
