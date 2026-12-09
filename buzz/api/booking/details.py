import frappe
from frappe import _
from frappe.utils import flt, get_user_display_id

from buzz.api.booking.event_data import get_registration_success
from buzz.api.booking.schemas import (
	BookingConfirmationResponse,
	BookingDetailsResponse,
	BookingLine,
	BookingSummary,
	ConfirmationBooking,
	ConfirmationEvent,
	ConfirmationTicket,
)
from buzz.api.booking.services import OFFLINE_PAYMENT_METHOD, verify_booking_access_token
from buzz.api.tickets import windows
from buzz.events.doctype.event_venue.details import venue_details
from buzz.ticketing.doctype.ticket_add_on.ticket_add_on import add_on_options
from buzz.users import email_of
from buzz.utils import qr_data_uri

TICKET_FIELDS = [
	"name",
	"attendee_name",
	"attendee_email",
	"ticket_type.title as ticket_type",
	"qr_code",
]


def ensure_confirmation_access(booking_id: str, token: str | None) -> None:
	"""A guest holds the booking's token; a signed-in user needs read permission."""
	if verify_booking_access_token(booking_id, token):
		return
	exists = frappe.db.exists("Event Booking", booking_id)
	# nosemgrep: unchecked-frappe-permission-call -- return value checked here
	if not exists or not frappe.has_permission("Event Booking", "read", doc=booking_id):
		frappe.throw(_("You are not allowed to view this booking."), frappe.PermissionError)


def build_booking_confirmation(booking_id: str, token: str | None) -> BookingConfirmationResponse:
	ensure_confirmation_access(booking_id, token)
	booking_doc = frappe.get_cached_doc("Event Booking", booking_id)
	event_doc = frappe.get_cached_doc("Buzz Event", str(booking_doc.event))
	tickets = frappe.db.get_all("Event Ticket", filters={"booking": booking_id}, fields=TICKET_FIELDS)

	return BookingConfirmationResponse(
		event=ConfirmationEvent(
			title=event_doc.title,
			route=event_doc.route,
			start_date=event_doc.start_date,
			end_date=event_doc.end_date,
			start_time=event_doc.start_time,
			end_time=event_doc.end_time,
			short_description=event_doc.get("short_description"),
			free_event=event_doc.get("free_event"),
		),
		venue=venue_details(event_doc.venue),
		success=get_registration_success(event_doc.name),
		booking=ConfirmationBooking(
			name=booking_doc.name,
			total_amount=booking_doc.total_amount,
			net_amount=booking_doc.net_amount,
			currency=booking_doc.currency,
			payment_status=booking_doc.payment_status,
			status=booking_doc.status,
			tax_amount=booking_doc.tax_amount,
			tax_label=booking_doc.tax_label,
			tax_percentage=booking_doc.tax_percentage,
			discount_amount=booking_doc.discount_amount,
			coupon_code=coupon_code_of(booking_doc),
			payment_method=payment_method(booking_doc),
			booked_on=booking_doc.creation,
			invoice_available=booking_doc.has_invoice(),
		),
		# Guests read this with a token and no session, so the private QR file is inlined
		tickets=[ConfirmationTicket(**{**ticket, "qr_code": qr_data_uri(ticket.name)}) for ticket in tickets],
	)


def coupon_code_of(booking) -> str | None:
	"""The code buyers typed, or an automatic offer's name."""
	if booking.coupon_code:
		return frappe.db.get_value("Buzz Coupon Code", booking.coupon_code, "code")


def payment_method(booking) -> str | None:
	"""The offline method the buyer picked, or the gateway an online payment went through."""
	if booking.payment_method == OFFLINE_PAYMENT_METHOD:
		return booking.offline_payment_method
	return frappe.db.get_value(
		"Event Payment",
		{"reference_doctype": "Event Booking", "reference_docname": booking.name, "payment_received": 1},
		"payment_gateway",
	)


def build_booking_details(booking_id: str) -> BookingDetailsResponse:
	booking_doc = frappe.get_cached_doc("Event Booking", booking_id)
	ensure_booking_is_readable(booking_doc)
	event_doc = frappe.get_cached_doc("Buzz Event", str(booking_doc.event))
	tickets = get_tickets_with_add_ons(booking_id, booking_doc.event)

	cancellation_request = frappe.db.get_value(
		"Ticket Cancellation Request",
		{"booking": booking_id},
		["name", "cancel_full_booking", "creation", "status", "docstatus"],
		as_dict=True,
	)

	return BookingDetailsResponse(
		doc=frappe._dict(booking_doc.as_dict(no_nulls=True), coupon_code=coupon_code_of(booking_doc)),
		tickets=tickets,
		event=event_doc,
		venue=venue_details(event_doc.venue),
		can_transfer_ticket=windows.is_window_open(event_doc.name, windows.TRANSFER),
		can_change_add_ons=windows.is_window_open(event_doc.name, windows.ADD_ON_CHANGE),
		can_request_cancellation=windows.is_window_open(event_doc.name, windows.CANCELLATION),
		cancellation_request=cancellation_request,
		cancellation_requested_tickets=get_cancellation_requested_tickets(cancellation_request, tickets),
		cancelled_tickets=[ticket.name for ticket in tickets if ticket.docstatus == 2],
		invoice_available=booking_doc.has_invoice(),
	)


def ensure_booking_is_readable(booking_doc) -> None:
	if booking_doc.user == frappe.session.user:
		return
	if not frappe.has_permission("Event Booking", "read", doc=booking_doc):
		frappe.throw(_("You are not allowed to view this booking."), frappe.PermissionError)


def get_tickets_with_add_ons(booking_id: str, event_id: str) -> list:
	tickets = frappe.db.get_all(
		"Event Ticket",
		filters={"booking": booking_id},
		fields=[*TICKET_FIELDS, "event", "docstatus"],
	)
	if not tickets:
		return []
	add_ons = frappe.db.get_all(
		"Ticket Add-on Value",
		filters={"parent": ("in", [ticket.name for ticket in tickets])},
		fields=[
			"parent",
			"name",
			"add_on",
			"value",
			"add_on.title as add_on_title",
			"add_on.user_selects_option as user_selects_option",
		],
	)
	options_map = (
		get_add_on_options_map(event_id) if any(add_on.user_selects_option for add_on in add_ons) else {}
	)
	add_ons_by_ticket: dict[str, list] = {}
	for add_on in add_ons:
		add_ons_by_ticket.setdefault(add_on.parent, []).append(
			{
				"id": add_on.name,
				"name": add_on.add_on,
				"title": add_on.add_on_title,
				"value": add_on.value,
				"user_selects_option": add_on.user_selects_option,
				"options": options_map.get(add_on.add_on, []),
			}
		)

	for ticket in tickets:
		ticket.add_ons = sorted(add_ons_by_ticket.get(ticket.name, []), key=lambda add_on: add_on["title"])
	return tickets


def get_add_on_options_map(event_id: str) -> dict:
	event_add_ons = frappe.db.get_all(
		"Ticket Add-on",
		filters={"event": event_id, "user_selects_option": True},
		fields=["name", "options"],
	)
	return {add_on.name: add_on_options(add_on.options) for add_on in event_add_ons}


def get_cancellation_requested_tickets(cancellation_request, tickets) -> list[str]:
	if not cancellation_request or cancellation_request.docstatus != 0:
		return []

	if cancellation_request.cancel_full_booking:
		return [ticket.name for ticket in tickets]

	requested = frappe.db.get_all(
		"Ticket Cancellation Item", filters={"parent": cancellation_request.name}, fields=["ticket"]
	)
	return [item.ticket for item in requested]


def build_booking_summary(booking_id: str) -> BookingSummary:
	"""One booking as a receipt, for its buyer or for anyone holding a ticket in it.

	Read permission on Event Booking covers the buyer and the event's team. It does not
	cover an attendee somebody else booked for — and they hold the ticket this receipt
	explains, so they are let through here rather than by widening the doctype's rule.
	"""
	# nosemgrep: unchecked-frappe-permission-call -- return value checked below
	if not frappe.has_permission("Event Booking", "read", doc=booking_id) and not holds_ticket(booking_id):
		frappe.throw(_("You are not allowed to view this booking."), frappe.PermissionError)

	booking = frappe.get_cached_doc("Event Booking", booking_id)
	return summarize_booking(booking, ticket_type_titles([booking]), add_on_values([booking]))


def holds_ticket(booking_id: str) -> bool:
	"""Whether the session user is an attendee on this booking."""
	email = email_of(frappe.session.user)
	return bool(
		email
		and frappe.db.exists("Event Ticket", {"booking": booking_id, "attendee_email": email, "docstatus": 1})
	)


def ticket_type_titles(bookings: list) -> dict[str, str]:
	"""Titles for every ticket type across the bookings, in one query.

	Ticket types autoname to integers and arrive off an attendee row as strings, so both
	sides of the lookup are cast.
	"""
	ids = {attendee.ticket_type for booking in bookings for attendee in booking.attendees}
	if not ids:
		return {}

	# db.get_all: the bookings themselves are already permission-checked, and a title is
	# all that is read.
	rows = frappe.db.get_all(
		"Event Ticket Type", filters={"name": ("in", list(ids))}, fields=["name", "title"]
	)
	return {str(row.name): row.title for row in rows}


def add_on_values(bookings: list) -> dict[str, list]:
	"""Add-on rows bought across the bookings, grouped by the attendee row that holds them."""
	parents = {attendee.add_ons for booking in bookings for attendee in booking.attendees if attendee.add_ons}
	if not parents:
		return {}

	rows = frappe.db.get_all(
		"Ticket Add-on Value",
		filters={"parent": ("in", list(parents))},
		fields=["parent", "add_on", "add_on.title as title", "price"],
	)

	grouped = {}
	for row in rows:
		grouped.setdefault(row.parent, []).append(row)
	return grouped


def summarize_booking(booking, titles: dict[str, str], add_ons: dict[str, list]) -> BookingSummary:
	return BookingSummary(
		name=booking.name,
		# A guest checkout runs as Administrator, so `user` is the buyer of record.
		booked_by=get_user_display_id(booking.user or booking.owner),
		status=booking.status,
		payment_status=booking.payment_status,
		payment_method=booking.offline_payment_method or booking.payment_method,
		is_offline=booking.payment_method == OFFLINE_PAYMENT_METHOD,
		currency=booking.currency,
		booked_on=booking.creation,
		lines=build_lines(booking, titles, add_ons),
		net_amount=flt(booking.net_amount),
		discount_amount=flt(booking.discount_amount),
		coupon_code=coupon_code_of(booking),
		tax_amount=flt(booking.tax_amount),
		tax_label=booking.tax_label,
		tax_percentage=flt(booking.tax_percentage),
		total_amount=flt(booking.total_amount),
	)


def build_lines(booking, titles: dict[str, str], add_ons: dict[str, list]) -> list[BookingLine]:
	"""One line per ticket type, with the add-ons bought against it beneath."""
	lines: dict[str, BookingLine] = {}
	# Two add-ons of one event may carry the same title, so the sub-lines are keyed by
	# add-on id and the title is only ever displayed.
	sub_lines: dict[tuple[str, str], BookingLine] = {}
	for attendee in booking.attendees:
		key = str(attendee.ticket_type)
		line = lines.setdefault(key, BookingLine(label=titles.get(key, key), quantity=0, amount=0))
		line.quantity += 1
		line.amount += flt(attendee.amount)
		fold_add_ons(line, sub_lines, key, add_ons.get(attendee.add_ons, []))
	return list(lines.values())


def fold_add_ons(line: BookingLine, sub_lines: dict, ticket_type: str, rows: list) -> None:
	"""Fold one attendee's add-ons into their ticket type's line, one entry per add-on."""
	for row in rows:
		add_on = sub_lines.get((ticket_type, str(row.add_on)))
		if not add_on:
			add_on = BookingLine(label=row.title, quantity=0, amount=0)
			line.add_ons.append(add_on)
			sub_lines[(ticket_type, str(row.add_on))] = add_on
		add_on.quantity += 1
		add_on.amount += flt(row.price)
