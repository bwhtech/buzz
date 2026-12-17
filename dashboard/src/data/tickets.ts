import { useCall, useList } from "frappe-ui"

import { session } from "@/data/session"
import type { TicketDetails, TicketStub } from "@/types"

// Everything the printed ticket shows, bar the venue, lives on the ticket or one link hop
// away, so the standard list call covers it without a whitelisted endpoint.
export function useMyTickets(event: () => string) {
	return useList<TicketStub>({
		doctype: "Event Ticket",
		fields: [
			"name",
			"attendee_name",
			"attendee_email",
			"qr_code",
			"booking",
			"ticket_type.title as ticket_type",
			"event.title as event_title",
			"event.start_date",
			"event.end_date",
			"event.start_time",
		],
		// Tickets are held by email address, not user ID. Until it loads, this matches nothing.
		filters: () => ({
			attendee_email: session.email,
			docstatus: 1,
			event: event(),
		}),
		// No cacheKey: it persists to IndexedDB and would outlive this user's session.
		orderBy: "creation desc",
	})
}

/** One ticket with its add-ons, event, change windows and — only for whoever paid — its booking. */
export function useTicketDetails(ticket: () => string) {
	return useCall<TicketDetails, { ticket_id: string }>({
		url: "/api/v2/method/buzz.api.tickets.get_ticket_details",
		params: () => ({ ticket_id: ticket() }),
		refetch: true,
	})
}
