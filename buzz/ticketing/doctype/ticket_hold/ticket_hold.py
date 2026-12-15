# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.query_builder.functions import Max, Sum
from frappe.utils import add_to_date, now_datetime

HOLD_MINUTES = 10
# How long a paid draft keeps its tickets while the person is on the payment page.
PAYMENT_HOLD_MINUTES = 15


class TicketHold(Document):
	"""Tickets a booking form holds for a short time. A hold counts against capacity while
	`expires_at` is in the future, so expiry needs no job. Release and booking delete it."""

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		event: DF.Link
		expires_at: DF.Datetime
		hold_token: DF.Data
		ip_address: DF.Data | None
		quantity: DF.Int
		ticket_type: DF.Link
	# end: auto-generated types


def held_quantities(ticket_types: list, exclude_token: str | None = None, for_update: bool = False) -> dict:
	"""Live held quantity by ticket type name. `for_update` makes it a locking read, as
	`EventTicketType.count_tickets_sold` explains."""
	if not ticket_types:
		return {}
	hold = frappe.qb.DocType("Ticket Hold")
	query = (
		frappe.qb.from_(hold)
		.select(hold.ticket_type, Sum(hold.quantity))
		.where(hold.ticket_type.isin([str(name) for name in ticket_types]))
		.where(hold.expires_at > now_datetime())
		.groupby(hold.ticket_type)
	)
	if exclude_token:
		query = query.where(hold.hold_token != exclude_token)
	if for_update:
		query = query.for_update()
	return {str(ticket_type): int(quantity) for ticket_type, quantity in query.run()}


def held_from_ip(ip_address: str, exclude_token: str | None = None) -> int:
	hold = frappe.qb.DocType("Ticket Hold")
	query = (
		frappe.qb.from_(hold)
		.select(Sum(hold.quantity))
		.where((hold.ip_address == ip_address) & (hold.expires_at > now_datetime()))
	)
	if exclude_token:
		query = query.where(hold.hold_token != exclude_token)
	return int(query.run()[0][0] or 0)


def delete_expired_holds() -> None:
	"""An approved request held seats while the guest paid; when that lapses, the organizer
	decides what now. The holds go first, so a failed alert is not sent again next run."""
	expired = {"expires_at": ("<=", now_datetime())}
	hold_tokens = frappe.get_all("Ticket Hold", filters=expired, pluck="hold_token", distinct=True)
	frappe.db.delete("Ticket Hold", expired)
	if not hold_tokens:
		return
	filters = {"hold_token": ("in", hold_tokens), "status": "Payment Pending", "docstatus": 0}
	for name in frappe.get_all("Event Booking", filters=filters, pluck="name"):
		frappe.get_doc("Event Booking", name).notify_team(
			"payment_window_lapsed", _("Payment window lapsed for {0}: booking {1}")
		)


def live_hold_expiry(hold_token: str | None):
	"""When the token's live hold ends, or None if it has none."""
	if not hold_token:
		return None
	return live_hold_expiries([hold_token]).get(hold_token)


def live_hold_expiries(hold_tokens: list[str]) -> dict:
	"""When each token's live hold ends, in one grouped query."""
	tokens = [token for token in set(hold_tokens) if token]
	if not tokens:
		return {}
	hold = frappe.qb.DocType("Ticket Hold")
	rows = (
		frappe.qb.from_(hold)
		.select(hold.hold_token, Max(hold.expires_at))
		.where(hold.hold_token.isin(tokens) & (hold.expires_at > now_datetime()))
		.groupby(hold.hold_token)
	).run()
	return {token: expires_at for token, expires_at in rows if expires_at}


def new_hold_expiry():
	return add_to_date(now_datetime(), minutes=HOLD_MINUTES)


def set_hold(hold_token: str, event: str, quantities: dict, expires_at) -> None:
	"""Replace the token's rows with `quantities` (ticket type name to count). The caller
	holds the ticket type locks and has checked capacity."""
	release_hold(hold_token)
	for ticket_type, quantity in quantities.items():
		if quantity <= 0:
			continue
		frappe.get_doc(
			{
				"doctype": "Ticket Hold",
				"hold_token": hold_token,
				"event": event,
				"ticket_type": ticket_type,
				"quantity": quantity,
				"expires_at": expires_at,
				"ip_address": getattr(frappe.local, "request_ip", None),
			}
		).insert(ignore_permissions=True)


def extend_hold(hold_token: str | None, expires_at) -> None:
	if hold_token:
		frappe.db.set_value("Ticket Hold", {"hold_token": hold_token}, "expires_at", expires_at)


def release_hold(hold_token: str | None) -> None:
	if hold_token:
		frappe.db.delete("Ticket Hold", {"hold_token": hold_token})


def on_doctype_update():
	frappe.db.add_index("Ticket Hold", ["ticket_type", "expires_at"])
	frappe.db.add_index("Ticket Hold", ["ip_address", "expires_at"])
