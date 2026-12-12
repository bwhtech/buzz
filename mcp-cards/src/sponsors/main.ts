import { connect, openLink, type Json } from "../shared/bridge"
import {
	footer,
	h,
	icon,
	ICON_EXTERNAL,
	ICON_LINK,
	ICON_TAG,
	mount,
	onResult,
	pill,
	showLoading,
	staggerAll,
	titleBlock,
} from "../shared/dom"
import { formatMoney, plural } from "../shared/format"

const STATUS_TONE: Record<string, string> = { Paid: "ok", "Payment Pending": "new" }

function enquiryRow(enquiry: Json): HTMLElement {
	const price = enquiry.tier_price ? formatMoney(enquiry.tier_price, enquiry.tier_currency) : ""
	return h(
		"div",
		{ class: "row" },
		h(
			"span",
			{ class: "value stack" },
			h("span", { class: "strong" }, enquiry.company_name),
			h(
				"span",
				{ class: "meta" },
				[enquiry.tier_title, price].filter(Boolean).join(" · ") || "No tier yet",
			),
		),
		pill(enquiry.status, STATUS_TONE[enquiry.status] ?? ""),
	)
}

// list_sponsorship_enquiries: one page of an event's enquiries.
function renderEnquiries(page: Json) {
	const enquiries: Json[] = page.enquiries ?? []
	const rows = enquiries.map(enquiryRow)
	staggerAll(rows, 60, 25)
	const more =
		page.matched > enquiries.length
			? `Showing ${enquiries.length} of ${page.matched}.`
			: "Newest first."
	mount(
		...titleBlock(
			"Sponsor enquiries",
			pill(plural(page.total ?? enquiries.length, "enquiry", "enquiries")),
			page.event_title,
		),
		rows.length ? h("div", { class: "rows" }, ...rows) : null,
		footer(rows.length ? more : "No enquiries yet."),
	)
}

function hostOf(url: string): string {
	try {
		return new URL(url).host
	} catch {
		return url
	}
}

// create_sponsorship_payment_link: the checkout the applicant pays through.
function renderLink(link: Json) {
	const rows = [
		h(
			"div",
			{ class: "row" },
			icon(ICON_TAG),
			h("span", { class: "value strong" }, link.tier_title),
			h("span", { class: "num strong" }, formatMoney(link.amount, link.currency)),
		),
		h(
			"div",
			{ class: "row" },
			icon(ICON_LINK),
			h("span", { class: "value meta" }, hostOf(link.url)),
		),
	]
	staggerAll(rows)
	const pay = h(
		"button",
		{ class: "btn primary", type: "button" },
		icon(ICON_EXTERNAL),
		"Open checkout",
	)
	pay.addEventListener("click", () => openLink(link.url))
	mount(
		...titleBlock(
			"Payment link",
			pill("Ready", "ok"),
			[link.company_name, link.event_title].filter(Boolean).join(" · "),
		),
		h("div", { class: "rows" }, ...rows),
		footer("Nothing is charged until you pay at checkout.", pay),
	)
}

showLoading("Loading sponsors…")
connect("buzz-sponsors-card", {
	onInput: (args) => showLoading(args.tier ? "Creating payment link…" : "Loading sponsors…"),
	onResult: onResult((data) => ("url" in data ? renderLink(data) : renderEnquiries(data))),
	onCancelled: () => showLoading("Cancelled"),
})
