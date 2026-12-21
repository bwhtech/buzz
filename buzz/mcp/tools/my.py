from typing import Literal

import frappe
from frappe import _
from pydantic import Field, model_validator

from buzz.api.booking.details import build_booking_summary, holds_ticket
from buzz.api.booking.my_bookings import my_bookings_page
from buzz.api.events import get_my_events
from buzz.api.schemas import jsonify_value
from buzz.api.teams import get_my_teams
from buzz.api.tickets import get_ticket_details
from buzz.mcp.schemas import BookingTicket, MyTicket
from buzz.mcp.tools import PageArguments, only, read_only_tool, require
from buzz.users import email_of

MY_ALLOWED = {
	"events": frozenset({"resource", "when", "role", "start", "limit"}),
	"bookings": frozenset({"resource", "start", "limit"}),
	"booking": frozenset({"resource", "id"}),
	"ticket": frozenset({"resource", "id"}),
	"teams": frozenset({"resource"}),
}


class MyBuzzArguments(PageArguments):
	resource: Literal["events", "bookings", "booking", "ticket", "teams"]
	id: str | None = Field(
		default=None,
		min_length=1,
		description="Booking or ticket name when resource is booking or ticket.",
	)
	when: Literal["upcoming", "past"] = Field(
		default="upcoming", description="Filter when resource is events."
	)
	role: Literal["hosting", "attending"] | None = Field(
		default=None, description="Optional role filter when resource is events."
	)

	@model_validator(mode="after")
	def validate_resource(self):
		only(self, MY_ALLOWED[self.resource], self.resource)
		if self.resource in ("booking", "ticket"):
			require(bool(self.id), f"id is required when resource is {self.resource}")
		return self


def get_my_buzz(
	resource: str,
	id: str | None,
	when: str,
	role: str | None,
	start: int,
	limit: int,
) -> dict:
	if resource == "events":
		filters = {"include_archived": True, **({"role": [role]} if role else {})}
		events = [event for event in getattr(get_my_events(filters), when) if visible_event(event)]
		return {
			"events": [event_row(event) for event in events[start : start + limit]],
			"has_next_page": len(events) > start + limit,
		}
	if resource == "bookings":
		return jsonify_value(my_bookings_page(start=start, limit=limit))
	if resource == "booking":
		return booking_detail(id)
	if resource == "ticket":
		return ticket_detail(id)
	return {"teams": [jsonify_value(team) for team in get_my_teams()]}


def visible_event(event) -> bool:
	"""A draft is listed only to its hosts, not to someone who merely holds a ticket to it."""
	return event.is_published or event.is_host or event.is_co_host


def event_row(event) -> dict:
	return jsonify_value(event) | {"status": "Published" if event.is_published else "Draft"}


def booking_detail(booking: str) -> dict:
	"""The receipt, plus the tickets on it that this user may open."""
	ensure_own_booking(booking)
	summary = build_booking_summary(booking)
	event = frappe.get_cached_value("Event Booking", booking, "event")
	tickets = frappe.get_list(
		"Event Ticket",
		filters={"booking": booking},
		fields=["name", "attendee_name", "ticket_type", "docstatus"],
		order_by="creation asc",
	)
	# The receipt already names these tiers; a joined title would be blank to a buyer outside the team.
	rows = frappe.db.get_all(
		"Event Ticket Type",
		filters={"name": ("in", [ticket.ticket_type for ticket in tickets] or [""])},
		fields=["name", "title"],
	)
	# Ticket types autoname to integers while the ticket's link holds a string.
	titles = {str(row.name): row.title for row in rows}
	return {
		**summary.__json__(),
		"event": str(event),
		"event_title": frappe.get_cached_value("Buzz Event", event, "title"),
		"tickets": [
			BookingTicket.shape(
				{
					**ticket,
					"ticket_type": titles.get(str(ticket.ticket_type)),
					"cancelled": ticket.docstatus == 2,
				}
			)
			for ticket in tickets
		],
	}


def ensure_own_booking(booking: str) -> None:
	# Organizers read guests through list_event_records; this tool is the user's own records.
	row = frappe.db.get_value("Event Booking", booking, ["user", "owner"], as_dict=True)
	if not row or (frappe.session.user != (row.user or row.owner) and not holds_ticket(booking)):
		frappe.throw(_("This is not one of your bookings."), frappe.PermissionError)


def ticket_detail(ticket: str) -> dict:
	details = get_ticket_details(ticket)
	doc, event = details.doc, details.event
	is_attendee = (
		bool(doc.attendee_email)
		and (email_of(frappe.session.user) or "").lower() == doc.attendee_email.lower()
	)
	if not is_attendee and not details.booking:
		frappe.throw(_("This is not one of your tickets."), frappe.PermissionError)
	return MyTicket.shape(
		{
			"name": doc.name,
			"attendee_name": doc.attendee_name,
			"attendee_email": doc.attendee_email,
			"ticket_type": details.ticket_type.title,
			"cancelled": doc.docstatus == 2,
			"event": str(event.name),
			"event_title": event.title,
			"start_date": event.start_date,
			"start_time": str(event.start_time) if event.start_time else None,
			"end_date": event.end_date,
			"end_time": str(event.end_time) if event.end_time else None,
			"time_zone": event.time_zone,
			"venue": details.venue,
			"booking": str(details.booking.name) if details.booking else None,
			"add_ons": [{"title": add_on.title, "value": add_on.value} for add_on in details.add_ons],
			"can_transfer_ticket": details.can_transfer_ticket,
			"can_change_add_ons": details.can_change_add_ons,
			"can_request_cancellation": details.can_request_cancellation,
			# The join link is personal to the attendee, not to whoever booked for them.
			"zoom_join_url": details.zoom_join_url if is_attendee else None,
		}
	)


GET_MY_BUZZ = read_only_tool(
	name="get_my_buzz",
	description=(
		"Read the signed-in user's own events (hosted or attended), bookings, one booking or ticket "
		"by id, or teams. Start here to find the event and team names other tools take."
	),
	arguments=MyBuzzArguments,
	handler=get_my_buzz,
)

ATTENDEE_TOOLS = (GET_MY_BUZZ,)
