import { connect, openLink, type Json } from "../shared/bridge"
import {
	caption,
	fields,
	footer,
	h,
	item,
	list,
	mount,
	onResult,
	showLoading,
	span,
	status,
} from "../shared/dom"
import { formatMoney, plural } from "../shared/format"

const STATUS_TONE: Record<string, string> = {
	Paid: "ok",
	"Payment Pending": "warn",
	Approved: "info",
}

function enquiryItem(enquiry: Json): HTMLElement {
	const price = enquiry.tier_price ? formatMoney(enquiry.tier_price, enquiry.tier_currency) : ""
	const tier = [enquiry.tier_title, price].filter(Boolean).join(" ") || "No tier yet"
	return item(
		[span("strong", enquiry.company_name), span("muted", ` · ${tier}`)],
		status(enquiry.status, STATUS_TONE[enquiry.status]),
	)
}

// list_sponsorship_enquiries: one page of an event's enquiries.
function renderEnquiries(page: Json) {
	const enquiries: Json[] = page.enquiries ?? []
	const total = page.total ?? enquiries.length
	mount(
		caption(
			["Sponsor enquiries", page.event_title].filter(Boolean).join(" · "),
			span("num", plural(total, "enquiry", "enquiries")),
		),
		list(enquiries.map(enquiryItem)),
		footer(
			!enquiries.length
				? "No enquiries yet."
				: page.matched > enquiries.length
					? `Showing ${enquiries.length} of ${page.matched}`
					: "",
		),
	)
}

function shortUrl(url: string): string {
	try {
		const { host, pathname } = new URL(url)
		return host + pathname
	} catch {
		return url
	}
}

// create_sponsorship_payment_link: the checkout the applicant pays through.
function renderLink(link: Json) {
	const pay = h("button", { class: "btn primary", type: "button" }, "Open checkout")
	pay.addEventListener("click", () => openLink(link.url))
	mount(
		caption(["Payment link", link.company_name].filter(Boolean).join(" · "), status("Ready", "ok")),
		fields([
			["Event", link.event_title],
			["Tier", link.tier_title],
			["Amount", span("strong num", formatMoney(link.amount, link.currency))],
			["Link", span("soft", shortUrl(link.url))],
		]),
		footer("Charged only at checkout", pay),
	)
}

showLoading("Loading sponsors…")
connect("buzz-sponsors-card", {
	onInput: (args) => showLoading(args.tier ? "Creating payment link…" : "Loading sponsors…"),
	onResult: onResult((data) => ("url" in data ? renderLink(data) : renderEnquiries(data))),
	onCancelled: () => showLoading("Cancelled"),
})
