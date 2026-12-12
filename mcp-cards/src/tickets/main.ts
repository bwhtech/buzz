import { connect, type Json } from "../shared/bridge"
import {
	footer,
	h,
	icon,
	ICON_TAG,
	ICON_TICKET,
	mount,
	onResult,
	pill,
	showLoading,
	staggerAll,
	titleBlock,
} from "../shared/dom"
import { formatCount, formatMoney, plural } from "../shared/format"

// One card for every ticket and coupon tool: a list carries `ticket_types` and `coupons`,
// a single tier carries `prices`, and a single coupon carries `code`.
function tiersOf(data: Json): Json[] {
	if (Array.isArray(data.ticket_types))
		return data.ticket_types.filter((tier: Json) => "max_tickets_available" in tier)
	return data.prices ? [data] : []
}

function couponsOf(data: Json): Json[] {
	if (Array.isArray(data.coupons)) return data.coupons
	return data.code ? [data] : []
}

function priceLabel(prices: Json[] = []): string {
	const paid = prices.filter((price) => price.price > 0)
	if (!paid.length) return "Free"
	return paid.map((price) => formatMoney(price.price, price.currency)).join(" · ")
}

function tierRows(tier: Json): HTMLElement[] {
	const limit = tier.max_tickets_available
	const sold = tier.tickets_sold ?? 0
	const flags = [
		!tier.is_published && "Unpublished",
		tier.is_hidden && "Hidden",
		tier.requires_approval && "Approval",
	]
	const head = h(
		"div",
		{ class: "row" },
		icon(ICON_TICKET),
		h("span", { class: "value strong" }, tier.title),
		...flags.filter(Boolean).map((flag) => pill(flag as string)),
		h("span", { class: "num strong" }, priceLabel(tier.prices)),
	)
	const progress = limit
		? h(
				"div",
				{ class: "bar" },
				h("i", { style: `width:${Math.max(0, Math.min(100, (sold / limit) * 100))}%` }),
			)
		: null
	const count = h(
		"div",
		{ class: "row" },
		h(
			"span",
			{ class: "value stack" },
			h(
				"span",
				{ class: "num" },
				limit ? `${formatCount(sold)} of ${formatCount(limit)} sold` : `${formatCount(sold)} sold`,
			),
			progress,
		),
		h("span", { class: "meta" }, limit ? `Limit ${formatCount(limit)}` : "No limit"),
	)
	return [head, count]
}

function discountLabel(coupon: Json): string {
	if (coupon.discount_type === "None") return "Access"
	if (coupon.discount_type === "Percentage") return `${coupon.discount_percentage}% off`
	const amounts = (coupon.discount_amounts ?? []).map((amount: Json) =>
		formatMoney(amount.price ?? amount.amount, amount.currency),
	)
	return amounts.length ? `${amounts.join(" · ")} off` : "Discount"
}

function scopeLabel(coupon: Json, titles: Map<string, string>): string {
	if (coupon.applies_to_all_ticket_types) return "All tiers"
	const names = (coupon.ticket_types ?? []).map((name: string) => titles.get(name))
	if (names.length && names.every(Boolean)) return `${names.join(", ")} only`
	return plural(names.length, "tier")
}

function couponRows(coupon: Json, titles: Map<string, string>): HTMLElement[] {
	const status = coupon.status && coupon.status !== "Active" ? pill(coupon.status) : null
	const usage = coupon.usage_limit
		? `Used ${formatCount(coupon.times_used ?? 0)} of ${formatCount(coupon.usage_limit)}`
		: "No usage limit"
	return [
		h(
			"div",
			{ class: "row" },
			icon(ICON_TAG),
			h("span", { class: "value" }, h("span", { class: "code" }, coupon.code)),
			status,
			pill(discountLabel(coupon), "new"),
		),
		h(
			"div",
			{ class: "row" },
			h("span", { class: "value" }, scopeLabel(coupon, titles)),
			h("span", { class: "meta" }, usage),
		),
	]
}

function render(data: Json) {
	const tiers = tiersOf(data)
	const coupons = couponsOf(data)
	const titles = new Map<string, string>(
		(data.ticket_types ?? []).map((tier: Json) => [tier.name, tier.title]),
	)
	const parts: (HTMLElement | null)[] = []
	if (tiers.length)
		parts.push(
			h("div", { class: "section-label" }, tiers.length === 1 ? "Tier" : "Tiers"),
			...tiers.flatMap(tierRows),
		)
	if (coupons.length)
		parts.push(
			h("div", { class: "section-label" }, coupons.length === 1 ? "Coupon" : "Coupons"),
			...coupons.flatMap((coupon) => couponRows(coupon, titles)),
		)
	staggerAll(parts, 60, 20)
	const counts = [
		tiers.length && plural(tiers.length, "tier"),
		coupons.length && plural(coupons.length, "coupon"),
	]
		.filter(Boolean)
		.join(" · ")
	const isCoupons = "coupons" in data || (coupons.length > 0 && !tiers.length)
	const title = isCoupons ? "Coupons" : "Tickets"
	const empty = isCoupons ? "No coupons yet." : "No ticket tiers yet."
	const note = coupons.length
		? "Buyers enter the code at checkout."
		: tiers.length
			? "Buyers pick a tier on the event page."
			: empty
	mount(
		...titleBlock(
			title,
			counts ? pill(counts) : null,
			Array.isArray(data.ticket_types) ? data.title : null,
		),
		...parts,
		footer(note),
	)
}

showLoading("Loading tickets…")
connect("buzz-tickets-card", {
	onInput: (args) =>
		showLoading(
			args.code
				? `Saving coupon ${args.code}…`
				: args.title
					? `Saving ${args.title}…`
					: "Loading tickets…",
		),
	onResult: onResult(render),
	onCancelled: () => showLoading("Cancelled"),
})
