import { type Json } from "../shared/bridge"
import { caption, footer, item, list, meter, mount, span } from "../shared/dom"
import { formatCount, formatMoney, plural } from "../shared/format"

function tiersOf(data: Json): Json[] {
	if (Array.isArray(data.ticket_types))
		return data.ticket_types.filter(
			(tier: Json) => typeof tier === "object" && tier !== null && "max_tickets_available" in tier,
		)
	return data.prices ? [data] : []
}

function addOnsOf(data: Json): Json[] {
	if (Array.isArray(data.add_ons)) return data.add_ons
	return "user_selects_option" in data ? [data] : []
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

function addOnScope(addOn: Json, titles: Map<string, string>): string {
	const types: string[] = addOn.ticket_types ?? []
	if (!types.length) return "All tiers"
	const names = types.map((name) => titles.get(name))
	if (names.every(Boolean)) return `${names.join(", ")} only`
	return plural(names.length, "tier")
}

function addOnItem(addOn: Json, titles: Map<string, string>): HTMLElement {
	const price =
		addOn.price > 0 && addOn.currency ? formatMoney(addOn.price, addOn.currency) : "Free"
	const choices = (addOn.options ?? []).length ? addOn.options.join(", ") : null
	const details = [price, choices, addOnScope(addOn, titles)].filter(Boolean)
	return item(
		[span("strong", addOn.title), span("muted", ` · ${details.join(" · ")}`)],
		addOn.enabled === false ? span("muted", "Disabled") : null,
	)
}

export function renderTickets(data: Json) {
	const tiers = tiersOf(data)
	const addOns = addOnsOf(data)
	const coupons = couponsOf(data)
	const titles = new Map<string, string>(tiers.map((tier: Json) => [tier.name, tier.title]))
	const isCoupons = "coupons" in data || (coupons.length > 0 && !tiers.length && !addOns.length)
	const isSingleAddOn = "user_selects_option" in data && !Array.isArray(data.ticket_types)
	const sold = tiers.reduce((total, tier) => total + (tier.tickets_sold ?? 0), 0)
	const label = isCoupons
		? "Coupons"
		: isSingleAddOn
			? "Add-on"
			: tiers.length === 1 && !data.ticket_types
				? "Ticket tier"
				: "Tickets"
	const event = Array.isArray(data.ticket_types) && !isCoupons ? data.title : null
	const summary = isCoupons
		? plural(coupons.length, "coupon")
		: isSingleAddOn
			? null
			: tiers.length || addOns.length
				? [
						tiers.length ? `${formatCount(sold)} sold` : "",
						addOns.length ? plural(addOns.length, "add-on") : "",
					]
						.filter(Boolean)
						.join(" · ")
				: null
	const items = [
		...tiers.map(tierItem),
		...addOns.map((addOn) => addOnItem(addOn, titles)),
		...coupons.map((coupon) => couponItem(coupon, titles)),
	]
	mount(
		caption([label, event].filter(Boolean).join(" · "), summary && span("num", summary)),
		list(items) ?? footer(isCoupons ? "No coupons yet." : "No ticket tiers yet."),
	)
}
