import { renderAnnouncementDraft, renderAnnouncementSent } from "../renderers/announcement"
import { renderEvent, renderVenue } from "../renderers/event"
import { renderForm } from "../renderers/form"
import { renderBreakdown, renderSales, renderTrend } from "../renderers/sales"
import { renderSchedule } from "../renderers/schedule"
import { renderEnquiries } from "../renderers/sponsors"
import { renderTickets } from "../renderers/tickets"
import { connect, type Json } from "../shared/bridge"
import { onResult, showLoading } from "../shared/dom"

let changedField: string | null = null
let lastAction: string | null = null

function dispatch(data: Json) {
	if ("recipient_count" in data) return renderAnnouncementSent(data)
	if ("audience" in data && "count" in data) return renderAnnouncementDraft(data)
	if ("questions" in data) return renderForm(data, changedField, lastAction)
	if ("days" in data && "item_types" in data) return renderSchedule(data)
	if ("groups" in data) return renderBreakdown(data)
	if ("per_day" in data) return renderTrend(data)
	if ("currencies" in data) return renderSales(data)
	if ("enquiries" in data) return renderEnquiries(data)
	if (
		"ticket_types" in data ||
		"coupons" in data ||
		"prices" in data ||
		"code" in data ||
		"user_selects_option" in data
	)
		return renderTickets(data)
	if ("venue_name" in data && !("is_published" in data)) return renderVenue(data)
	return renderEvent(data)
}

showLoading("Loading Buzz…")
connect("buzz-card", {
	onInput: (args) => {
		changedField = args.field?.fieldname ?? args.field?.label ?? null
		lastAction = args.action ?? null
		showLoading("Loading Buzz…")
	},
	onResult: onResult(dispatch),
})
