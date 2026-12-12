# Copyright (c) 2025, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.query_builder.functions import Count
from frappe.utils import cstr

from buzz.events.doctype.buzz_price.buzz_price import validate_unique_currencies
from buzz.ticketing.doctype.ticket_hold.ticket_hold import held_quantities


def sold_counts(
	ticket_types: list, for_update: bool = False, event: str | int | None = None
) -> dict[str, int]:
	"""Submitted ticket count per ticket type, in one grouped query."""
	if not ticket_types:
		return {}
	ticket = frappe.qb.DocType("Event Ticket")
	condition = ticket.ticket_type.isin([str(name) for name in ticket_types]) & (ticket.docstatus == 1)
	if event is not None:
		condition = (ticket.event == str(event)) & condition
	query = (
		frappe.qb.from_(ticket)
		.select(ticket.ticket_type, Count(ticket.name))
		.where(condition)
		.groupby(ticket.ticket_type)
	)
	if for_update:
		query = query.for_update()
	return {str(ticket_type): count for ticket_type, count in query.run()}


def waitlist_ticket_types(event: str | int, ticket_types: list | None = None) -> set[str]:
	"""Ticket types of `event` that currently have at least one open Waitlisted booking."""
	booking = frappe.qb.DocType("Event Booking")
	attendee = frappe.qb.DocType("Event Booking Attendee")
	query = (
		frappe.qb.from_(attendee)
		.join(booking)
		.on(booking.name == attendee.parent)
		.select(attendee.ticket_type)
		.distinct()
		.where((booking.event == str(event)) & (booking.docstatus == 0) & (booking.status == "Waitlisted"))
	)
	if ticket_types is not None:
		if not ticket_types:
			return set()
		query = query.where(attendee.ticket_type.isin([str(name) for name in ticket_types]))
	return {str(name) for name in query.run(pluck=True)}


def remaining_for(ticket_type, sold: dict[str, int], held: dict[str, int]) -> int:
	if not ticket_type.max_tickets_available:
		return -1
	key = str(ticket_type.name)
	return max(0, ticket_type.max_tickets_available - sold.get(key, 0) - held.get(key, 0))


def tickets_sold_by_currency(ticket_types: list) -> dict[tuple[str, str], int]:
	if not ticket_types:
		return {}
	booking = frappe.qb.DocType("Event Booking")
	attendee = frappe.qb.DocType("Event Booking Attendee")
	rows = (
		frappe.qb.from_(attendee)
		.join(booking)
		.on(booking.name == attendee.parent)
		.select(attendee.ticket_type, attendee.currency, Count(attendee.name))
		.where((booking.docstatus == 1) & attendee.ticket_type.isin([str(name) for name in ticket_types]))
		.groupby(attendee.ticket_type, attendee.currency)
	).run()
	return {(str(ticket_type), currency): count for ticket_type, currency, count in rows}


def default_currency(event: str) -> str:
	"""Default currency of the ticket type the booking page lists first; fixed coupon amounts are in it."""
	filters = {"event": event, "is_published": 1}
	ticket_type = frappe.db.get_value("Event Ticket Type", filters, "name", order_by="creation desc")
	price = {"parenttype": "Event Ticket Type", "parent": str(ticket_type), "idx": 1}
	return frappe.db.get_value("Buzz Price", price, "currency") or "INR"


class EventTicketType(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from buzz.events.doctype.buzz_price.buzz_price import BuzzPrice

		auto_unpublish_after: DF.Date | None
		category: DF.Link | None
		description: DF.SmallText | None
		enable_waitlist: DF.Check
		event: DF.Link
		is_hidden: DF.Check
		is_published: DF.Check
		max_tickets_available: DF.Int
		name: DF.Int | None
		prices: DF.Table[BuzzPrice]
		requires_approval: DF.Check
		title: DF.Data
	# end: auto-generated types

	def before_validate(self):
		if not self.prices:
			self.append("prices", {"currency": "INR", "price": 0})

	def validate(self):
		validate_unique_currencies(self.prices)
		self.validate_free_or_paid_everywhere()
		self.validate_locked_prices()
		self.validate_category_event()
		self.validate_active_ticket_type_remains()
		self.validate_public_ticket_type_remains()

	def validate_category_event(self):
		filters = {"name": self.category, "event": self.event}
		if self.category and not frappe.db.exists("Event Ticket Category", filters):
			frappe.throw(_("The ticket category of {0} belongs to another event").format(self.title))

	def validate_active_ticket_type_remains(self):
		if self.is_new() or self.is_published or not self.has_value_changed("is_published"):
			return
		filters = {"event": self.event, "is_published": 1, "name": ["!=", cstr(self.name)]}
		if not frappe.db.exists("Event Ticket Type", filters):
			frappe.throw(
				_(
					"At least one active ticket type is required. To stop taking registrations, close registrations for the event instead."
				)
			)

	def validate_public_ticket_type_remains(self):
		"""Hidden tickets are only reachable through the event page's public tickets."""
		if self.is_published and not self.is_hidden:
			return
		filters = {"event": self.event, "is_published": 1, "name": ["!=", cstr(self.name)]}
		others = frappe.get_all("Event Ticket Type", filters=filters, fields=["is_hidden"])
		has_hidden = bool(self.is_published) or any(row.is_hidden for row in others)
		if has_hidden and all(row.is_hidden for row in others):
			frappe.throw(_("The event needs at least one published ticket type that is not hidden"))

	@property
	def needs_approval(self) -> bool:
		return bool(
			self.requires_approval
			or frappe.get_cached_value("Buzz Event", str(self.event), "requires_approval")
		)

	@property
	def has_waitlist(self) -> bool:
		# A ticket type without a limit never sells out.
		enabled = self.enable_waitlist or frappe.get_cached_value(
			"Buzz Event", str(self.event), "enable_waitlist"
		)
		return bool(self.max_tickets_available and enabled)

	def joins_waitlist(self, quantity: int, hold_token: str | None = None, for_update: bool = False) -> bool:
		"""Open waitlist entries keep a freed ticket for the queue, not for the next public buyer."""
		if not self.has_waitlist:
			return False
		remaining = self.get_remaining_tickets(for_update=for_update, hold_token=hold_token)
		return remaining < quantity or self.has_waitlist_entries()

	def has_waitlist_entries(self) -> bool:
		booking = frappe.qb.DocType("Event Booking")
		attendee = frappe.qb.DocType("Event Booking Attendee")
		query = (
			frappe.qb.from_(attendee)
			.join(booking)
			.on(booking.name == attendee.parent)
			.select(attendee.name)
			.where(
				(attendee.ticket_type == str(self.name))
				& (booking.docstatus == 0)
				& (booking.status == "Waitlisted")
			)
			.limit(1)
		)
		return bool(query.run())

	@property
	def is_free(self) -> bool:
		return not self.prices[0].price

	# A ticket free in its default currency is free everywhere (see price_in), so a mix of
	# free and paid rows would quietly give the paid currency away.
	def validate_free_or_paid_everywhere(self):
		paid = [bool(row.price) for row in self.prices]
		if any(paid) and not all(paid):
			frappe.throw(_("{0} must be free in every currency or paid in every currency").format(self.title))

	def validate_locked_prices(self):
		before = self.get_doc_before_save()
		if not before:
			return
		current = {row.currency: row.price for row in self.prices}
		sold = tickets_sold_by_currency([self.name])
		for row in before.prices:
			if sold.get((str(self.name), row.currency)) and current.get(row.currency) != row.price:
				frappe.throw(
					_("The {0} price of {1} cannot change after {0} tickets are sold").format(
						row.currency, self.title
					)
				)

	def price_in(self, currency: str) -> float:
		if self.is_free:
			return 0
		for row in self.prices:
			if row.currency == currency:
				return row.price
		frappe.throw(_("{0} tickets can't be paid in {1}").format(self.title, currency))

	def are_tickets_available(self, num_tickets: int, hold_token: str | None = None) -> bool:
		remaining = self.get_remaining_tickets(hold_token=hold_token)
		return remaining == -1 or remaining >= num_tickets

	@property
	def tickets_sold(self) -> int:
		"""Returns the number of tickets sold for this ticket type."""
		return self.count_tickets_sold()

	@property
	def remaining_tickets(self) -> int:
		"""Returns -1 if no limit, otherwise the number of remaining tickets."""
		return self.get_remaining_tickets()

	def get_remaining_tickets(self, for_update: bool = False, hold_token: str | None = None) -> int:
		"""Tickets neither sold nor held by anyone but `hold_token`, or -1 if no limit."""
		if not self.max_tickets_available:
			return -1
		held = held_quantities([self.name], hold_token, for_update).get(str(self.name), 0)
		# Late payments can oversell, and a negative count must not read as -1 (no limit).
		return max(0, self.max_tickets_available - self.count_tickets_sold(for_update) - held)

	def count_tickets_sold(self, for_update: bool = False) -> int:
		"""With `for_update`, a locking read: under REPEATABLE READ a plain count reads the
		transaction's snapshot and misses tickets another booking committed after it."""
		ticket = frappe.qb.DocType("Event Ticket")
		query = (
			frappe.qb.from_(ticket)
			.select(Count(ticket.name))
			.where((ticket.ticket_type == str(self.name)) & (ticket.docstatus == 1))
		)
		if for_update:
			query = query.for_update()
		return query.run()[0][0]


def on_doctype_update():
	frappe.db.add_index("Event Ticket Type", ["event", "is_published"])


def start_capacity_transaction() -> None:
	"""Start a READ COMMITTED transaction for a write that changes ticket availability.

	Under REPEATABLE READ with `innodb_snapshot_isolation` (on by default since MariaDB 11.6),
	a row another booking changed after this transaction's first read can't be locked: the
	naming series alone fails every concurrent booking but one with "Record has changed since
	last read". READ COMMITTED reads the latest committed rows once the lock is held.
	"""
	# Frappe has no API to set the isolation level.
	frappe.db.sql("SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED")  # nosemgrep: buzz-raw-sql
	frappe.db.commit()  # nosemgrep: frappe-manual-commit


def lock_ticket_types(names: list) -> None:
	"""Lock the ticket type rows, in name order so two bookings can't deadlock, until the
	transaction ends. Bookings of the same ticket type then check capacity one at a time."""
	if not names:
		return
	ticket_type = frappe.qb.DocType("Event Ticket Type")
	(
		frappe.qb.from_(ticket_type)
		.select(ticket_type.name)
		.where(ticket_type.name.isin(names))
		.orderby(ticket_type.name)
		.for_update()
	).run()
