# Copyright (c) 2025, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from buzz import telemetry


class TicketCancellationRequest(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from buzz.ticketing.doctype.ticket_cancellation_item.ticket_cancellation_item import (
			TicketCancellationItem,
		)

		amended_from: DF.Link | None
		booking: DF.Link
		cancel_full_booking: DF.Check
		status: DF.Literal["In Review", "Accepted", "Rejected"]
		tickets: DF.Table[TicketCancellationItem]
	# end: auto-generated types

	def after_insert(self):
		# A refund the gateway settled cancels its tickets itself; nobody asked the team.
		if not self.flags.from_refund:
			frappe.get_doc("Event Booking", self.booking).notify_team(
				"cancellation_request", frappe._("Cancellation requested for {0}: booking {1}")
			)

	def on_update(self):
		if self.has_value_changed("status") and self.status == "Rejected":
			frappe.get_doc("Event Booking", self.booking).email_booker(
				frappe._("Your cancellation request for {0} was declined"),
				frappe._(
					"The organizers declined your request to cancel your booking for {0}. Your tickets stay valid."
				),
			)

	def limit_to(self, tickets: list[str]) -> None:
		"""Cancel `tickets` only. A full-booking request stays one when they are all that is left."""
		live = frappe.get_all("Event Ticket", {"booking": self.booking, "docstatus": 1}, pluck="name")
		if self.cancel_full_booking and set(live) <= set(tickets):
			return
		self.cancel_full_booking = 0
		self.set("tickets", [{"ticket": ticket} for ticket in tickets])

	def on_submit(self):
		if self.status != "Accepted":
			frappe.throw(frappe._("You must accept the request in order to submit it!"))

		if self.cancel_full_booking:
			self.cancel_doc("Event Booking", self.booking)
		else:
			for ticket_item in self.tickets:
				self.cancel_doc("Event Ticket", ticket_item.ticket)

		self.capture_cancelled()

	def capture_cancelled(self):
		telemetry.capture(
			"tickets_cancelled",
			{
				"scope": "booking" if self.cancel_full_booking else "tickets",
				# A full-booking request carries no ticket rows.
				"tickets": telemetry.count_bucket(
					frappe.db.count("Event Ticket", {"booking": self.booking})
					if self.cancel_full_booking
					else len(self.tickets)
				),
				"via_refund": bool(
					frappe.db.exists("Event Booking Refund", {"cancellation_request": self.name})
				),
			},
		)

	def cancel_doc(self, doctype: str, name: str) -> None:
		doc = frappe.get_doc(doctype, name)
		# A refund settling in a webhook job submits this as Guest.
		doc.flags.ignore_permissions = self.flags.ignore_permissions
		doc.cancel()
