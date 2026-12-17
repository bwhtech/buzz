import { type Json } from "../shared/bridge"
import { caption, footer, item, list, mount, span, status } from "../shared/dom"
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

export function renderEnquiries(page: Json) {
	const enquiries: Json[] = page.enquiries ?? []
	const total = page.total ?? enquiries.length
	mount(
		caption(
			["Sponsor enquiries", page.event_title].filter(Boolean).join(" · "),
			span("num", plural(total, "enquiry", "enquiries")),
		),
		list(enquiries.map(enquiryItem)) ?? footer("No enquiries yet."),
		footer(page.matched > enquiries.length ? `Showing ${enquiries.length} of ${page.matched}` : ""),
	)
}
