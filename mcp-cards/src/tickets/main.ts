import { connect, type Json } from "../shared/bridge"
import {
	caption,
	footer,
	item,
	list,
	meter,
	mount,
	onResult,
	showLoading,
	span,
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

function tierItem(tier: Json): HTMLElement {
	const limit = tier.max_tickets_available
	const sold = tier.tickets_sold ?? 0
	const details = [
		priceLabel(tier.prices),
		!tier.is_published && "unpublished",
		tier.is_hidden && "hidden",
		tier.requires_approval && "approval",
	].filter(Boolean)
	const count =
		limit && sold >= limit
			? span("warn", "Sold out")
			: span("num", formatCount(sold), limit ? span("muted", `/${formatCount(limit)}`) : " sold")
	return item(
		[span("strong", tier.title), span("muted", ` · ${details.join(" · ")}`)],
		limit ? meter(sold, limit) : null,
		count,
	)
}

function discountLabel(coupon: Json): string {
	if (coupon.discount_type === "None") return "Access code"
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

function couponItem(coupon: Json, titles: Map<string, string>): HTMLElement {
	const usage = coupon.usage_limit
		? `${formatCount(coupon.times_used ?? 0)}/${formatCount(coupon.usage_limit)} used`
		: `${formatCount(coupon.times_used ?? 0)} used`
	return item(
		[
			span("code", coupon.code),
			span("muted", ` · ${discountLabel(coupon)} · ${scopeLabel(coupon, titles)}`),
		],
		coupon.status && coupon.status !== "Active" ? span("muted", coupon.status) : null,
		span("num soft", usage),
	)
}

function render(data: Json) {
	const tiers = tiersOf(data)
	const coupons = couponsOf(data)
	const titles = new Map<string, string>(
		(data.ticket_types ?? []).map((tier: Json) => [tier.name, tier.title]),
	)
	const isCoupons = "coupons" in data || (coupons.length > 0 && !tiers.length)
	const sold = tiers.reduce((total, tier) => total + (tier.tickets_sold ?? 0), 0)
	const label = isCoupons
		? "Coupons"
		: tiers.length === 1 && !data.ticket_types
			? "Ticket tier"
			: "Tickets"
	const event = Array.isArray(data.ticket_types) && !isCoupons ? data.title : null
	const summary = isCoupons
		? plural(coupons.length, "coupon")
		: tiers.length
			? `${formatCount(sold)} sold`
			: null
	const items = [...tiers.map(tierItem), ...coupons.map((coupon) => couponItem(coupon, titles))]
	mount(
		caption([label, event].filter(Boolean).join(" · "), summary && span("num", summary)),
		list(items),
		items.length ? null : footer(isCoupons ? "No coupons yet." : "No ticket tiers yet."),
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
