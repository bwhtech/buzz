# Copyright (c) 2025, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from buzz import telemetry
from buzz.comments import dashboard_url
from buzz.subscriptions import notify_event_team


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
		event = frappe.db.get_value("Event Booking", self.booking, "event")
		notify_event_team(
			event,
			frappe._("Cancellation requested for booking {0} of {1}").format(
				self.booking, frappe.get_cached_value("Buzz Event", event, "title")
			),
			self.doctype,
			self.name,
			dashboard_url("Event Booking", self.booking),
		)

	def on_update(self):
		if self.has_value_changed("status") and self.status == "Rejected":
			frappe.get_doc("Event Booking", self.booking).email_booker(
				frappe._("Your cancellation request for {0} was declined"),
				frappe._(
					"The organizers declined your request to cancel your booking for {0}. Your tickets stay valid."
				),
			)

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
