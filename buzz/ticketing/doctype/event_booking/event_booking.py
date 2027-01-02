# Copyright (c) 2025, BWH Studios and contributors
# For license information, please see license.txt
from collections import Counter

import frappe
from bwh_payments import api as payments
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_to_date, cstr, escape_html, flt, now_datetime

from buzz import telemetry
from buzz.api.booking.exceptions import HiddenTicketType, RegistrationsClosed
from buzz.api.booking.services import OFFLINE_PAYMENT_METHOD, are_registrations_closed
from buzz.api.filters.conditions import form_questions
from buzz.comments import booking_dashboard_path
from buzz.emails import is_full_document, notify_by_email
from buzz.events.doctype.buzz_form.form_types import ATTENDEE_FORM_DOCTYPE
from buzz.events.doctype.buzz_team_settings.buzz_team_settings import get_event_team_settings
from buzz.events.online_meeting import OnlineMeeting
from buzz.payments import mark_payment_as_received
from buzz.permissions import has_section_permission, is_unrestricted
from buzz.subscriptions import notify_event_team
from buzz.ticketing.doctype.buzz_coupon_code.buzz_coupon_code import BuzzCouponCode
from buzz.ticketing.doctype.event_booking.booking_invoice import BookingInvoice
from buzz.ticketing.doctype.event_booking.registration_request import (
	OPEN_STATUSES,
	REQUEST_STATUSES,
	RegistrationRequest,
	payment_offer_hours,
)
from buzz.ticketing.doctype.event_booking_refund.event_booking_refund import (
	get_committed_refunds,
	get_committed_tickets,
	record_gateway_refund,
)
from buzz.ticketing.doctype.event_ticket_type.event_ticket_type import (
	lock_ticket_types,
	remaining_for,
	sold_counts,
)
from buzz.ticketing.doctype.ticket_hold.ticket_hold import (
	PAYMENT_HOLD_MINUTES,
	extend_hold,
	held_quantities,
	release_hold,
	set_hold,
)
from buzz.users import email_of
from buzz.utils import build_event_datetimes, render_email_template


class EventBooking(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from buzz.events.doctype.utm_parameter.utm_parameter import UTMParameter
		from buzz.ticketing.doctype.additional_field.additional_field import AdditionalField
		from buzz.ticketing.doctype.event_booking_attendee.event_booking_attendee import EventBookingAttendee

		additional_fields: DF.Table[AdditionalField]
		amended_from: DF.Link | None
		attendees: DF.Table[EventBookingAttendee]
		access_code: DF.Link | None
		billing_address: DF.SmallText | None
		billing_state: DF.Data | None
		business_name: DF.Data | None
		buyer_email: DF.Data | None
		buyer_name: DF.Data | None
		buyer_phone: DF.Data | None
		coupon_code: DF.Link | None
		currency: DF.Link
		discount_amount: DF.Currency
		event: DF.Link
		hold_token: DF.Data | None
		invoice_requested: DF.Check
		naming_series: DF.Literal["B.###"]
		net_amount: DF.Currency
		offline_payment_method: DF.Data | None
		payment_method: DF.Data | None
		payment_status: DF.Literal["Unpaid", "Paid", "Verification Pending"]
		refund_status: DF.Literal["", "Refund Initiated", "Partially Refunded", "Refunded"]
		request_type: DF.Literal["", "Approval", "Waitlist", "Invite"]
		refunded_amount: DF.Currency
		status: DF.Literal[
			"Confirmed",
			"Approval Pending",
			"Approved",
			"Rejected",
			"Requested",
			"Payment Pending",
			"Waitlisted",
			"Invited",
		]
		tax_amount: DF.Currency
		tax_id: DF.Data | None
		tax_label: DF.Data | None
		tax_percentage: DF.Percent
		total_amount: DF.Currency
		user: DF.Link
		utm_parameters: DF.Table[UTMParameter]
	# end: auto-generated types

	def validate(self):
		self.validate_creation_rights()
		self.validate_invite_type()
		self.validate_event_registration_is_open()
		self.validate_ticket_availability()
		self.validate_hidden_ticket_types()
		self.fetch_amounts_from_ticket_types()
		self.set_currency()
		self.validate_add_ons_currency()
		self.set_total()
		self.apply_coupon_if_applicable()
		self.apply_taxes_if_applicable()

	def validate_creation_rights(self):
		"""Only the event's own team, or the vetted service flow, may open a booking."""
		if not self.is_new() or self.flags.ignore_permissions:
			return
		if has_section_permission(self.event, "guests", "create", frappe.session.user):
			return
		frappe.throw(
			_("Tickets for this event are issued through its registration page."),
			frappe.PermissionError,
		)

	def validate_invite_type(self):
		"""An invite is free, so only the invite flow may make a booking one."""
		changed = self.is_new() or self.has_value_changed("request_type")
		if self.is_invite and changed and not self.flags.organizer_override:
			frappe.throw(_("Only an organizer's invite can be free this way."), frappe.PermissionError)

	def validate_event_registration_is_open(self):
		"""Refuse new bookings for unpublished or closed events, backing up
		`BookingService.validate_event` so the generic document API can't skip it."""
		# A trusted flow has already validated, and payment authorisation or offline
		# approval must still be able to resubmit a draft made before the event closed.
		if self.flags.ignore_permissions:
			return

		event = frappe.get_cached_doc("Buzz Event", str(self.event))
		if has_section_permission(
			str(event.name), "guests", "create", frappe.session.user, team=event.team or ""
		):
			return

		if not event.is_published:
			frappe.throw(_("Event is not live"))
		if are_registrations_closed(event):
			RegistrationsClosed.throw()

	@property
	def is_request(self) -> bool:
		return self.status in REQUEST_STATUSES

	@property
	def is_invite(self) -> bool:
		"""The organizer's guest: free whatever the tier costs."""
		return self.request_type == "Invite"

	def before_submit(self):
		"""Set status before submit based on payment method."""
		if self.is_request:
			# Desk's plain Submit must not skip the organizer's decision or the capacity check.
			frappe.throw(
				_("This booking is a registration request. Please use the Approve or Reject button.")
			)

		# Skip if already approved (submission triggered by approve_booking)
		if self.status == "Approved":
			return

		if self.total_amount == 0:
			self.payment_status = "Paid"
			self.status = "Confirmed"
			return

		if self.payment_method == OFFLINE_PAYMENT_METHOD:
			frappe.throw(
				_(
					"This booking requires offline payment verification. Please use the Approve or Reject button instead."
				)
			)

		# A claimed `payment_status` is not a payment.
		if not self.flags.payment_received and not is_unrestricted(frappe.session.user):
			frappe.throw(_("This booking has no received payment."))

		if self.payment_status != "Paid":
			self.payment_status = "Unpaid"
			self.status = "Approval Pending"

	def set_currency(self):
		self.currency = self.attendees[0].currency

	def set_total(self):
		self.net_amount = 0
		add_on_rows = self._attendee_add_on_rows()
		for attendee in self.attendees:
			self.net_amount += attendee.amount
			if attendee.add_ons:
				rows = add_on_rows.get(attendee.add_ons, [])
				attendee.add_on_total = sum(row.price for row in rows)
				attendee.number_of_add_ons = len(rows)
				self.net_amount += attendee.add_on_total
		self.total_amount = self.net_amount

	def _attendee_add_on_rows(self) -> dict[str, list[frappe._dict]]:
		parents = list({attendee.add_ons for attendee in self.attendees if attendee.add_ons})
		if not parents:
			return {}
		value = frappe.qb.DocType("Ticket Add-on Value")
		rows = (
			frappe.qb.from_(value)
			.select(value.parent, value.price, value.currency)
			.where((value.parenttype == "Attendee Ticket Add-on") & value.parent.isin(parents))
		).run(as_dict=True)
		grouped: dict[str, list[frappe._dict]] = {}
		for row in rows:
			grouped.setdefault(row.parent, []).append(row)
		return grouped

	def apply_taxes_if_applicable(self):
		"""Apply tax based on event-level tax configuration."""
		self.tax_percentage = 0
		self.tax_amount = 0
		self.tax_label = None

		event = frappe.get_cached_doc("Buzz Event", str(self.event))
		if not event.apply_tax:
			return

		self.tax_label = event.tax_label or "Tax"
		self.tax_percentage = event.tax_percentage or 0

		if self.tax_percentage > 0:
			if event.tax_inclusive:
				# Tax is included in the price — back-calculate the tax component
				self.tax_amount = round(
					self.total_amount * self.tax_percentage / (100 + self.tax_percentage), 2
				)
			else:
				# Tax is added on top of the price
				self.tax_amount = self.total_amount * (self.tax_percentage / 100)
				self.total_amount += self.tax_amount

	def ticket_quantities(self) -> Counter:
		return Counter(str(attendee.ticket_type) for attendee in self.attendees)

	def validate_ticket_availability(self):
		if self.status == "Waitlisted":
			return
		quantities = self.ticket_quantities()
		ticket_types = [frappe.get_cached_doc("Event Ticket Type", str(name)) for name in quantities]
		if self.flags.organizer_override:
			for ticket_type in ticket_types:
				self.validate_ticket_type(ticket_type, quantities[str(ticket_type.name)])
			return
		limited = [row for row in ticket_types if row.max_tickets_available]
		lock_ticket_types([row.name for row in limited])
		sold = sold_counts([row.name for row in limited], for_update=True) if limited else {}
		held = (
			held_quantities([row.name for row in limited], exclude_token=self.hold_token, for_update=True)
			if limited
			else {}
		)
		for ticket_type in ticket_types:
			self.validate_ticket_type(
				ticket_type,
				quantities[str(ticket_type.name)],
				remaining=remaining_for(ticket_type, sold, held),
			)

	def validate_ticket_type(self, ticket_type, quantity: int, remaining: int | None = None):
		if str(ticket_type.event) != str(self.event):
			# No title: it would name hidden ticket types of any event.
			frappe.throw(_("A selected ticket type is not available for this event"))
		if self.flags.organizer_override:
			return
		if self.flags.payment_received:
			self.log_if_oversold(ticket_type, quantity, remaining=remaining)
			return
		if not ticket_type.is_published:
			frappe.throw(_("{0} tickets no longer available!").format(ticket_type.title))

		if remaining is None:
			remaining = ticket_type.get_remaining_tickets(for_update=True, hold_token=self.hold_token)
		if remaining == -1 or remaining >= quantity:
			return
		frappe.throw(
			_("Only {0} tickets available for {1}, you are trying to book {2}!").format(
				remaining, ticket_type.title, quantity
			)
		)

	def validate_hidden_ticket_types(self):
		# The organizer picked the tier, so an invite needs no access code.
		if self.flags.payment_received or self.is_invite:
			return
		hidden = {
			name
			for name in self.ticket_quantities()
			if frappe.get_cached_value("Event Ticket Type", name, "is_hidden")
		}
		unlocked = self.unlocked_ticket_types()
		if hidden and not hidden <= unlocked:
			HiddenTicketType.throw()
		# A booking of public tickets only must not use up the code.
		if not unlocked & set(self.ticket_quantities()):
			self.access_code = None

	def unlocked_ticket_types(self) -> set[str]:
		access_code = self.get_access_code()
		return access_code.unlocked_ticket_types() if access_code else set()

	def get_access_code(self) -> BuzzCouponCode | None:
		if not self.access_code:
			return None
		access_code = frappe.get_doc("Buzz Coupon Code", self.access_code)
		return access_code if access_code.coupon_type == "Access Code" else None

	def log_if_oversold(self, ticket_type, quantity: int, remaining: int | None = None):
		if remaining is None:
			remaining = ticket_type.get_remaining_tickets(for_update=True, hold_token=self.hold_token)
		if remaining == -1 or remaining >= quantity:
			return
		frappe.log_error(
			title=_("{0} oversold by a payment that arrived late").format(ticket_type.title),
			reference_doctype=self.doctype,
			reference_name=self.name,
		)

	def after_insert(self):
		self.hold_draft_tickets()

	def hold_draft_tickets(self, expires_at=None):
		"""A draft that waits for payment or approval keeps its tickets held, so they can't sell
		out under it. Runs right after `validate_ticket_availability` locked the ticket types
		and checked capacity, so it can create the hold even if the form's hold lapsed."""
		if not self.total_amount or self.is_request:
			return
		quantities = {
			name: quantity
			for name, quantity in self.ticket_quantities().items()
			if frappe.get_cached_value("Event Ticket Type", name, "max_tickets_available")
		}
		if not quantities:
			return
		if not self.hold_token:
			self.db_set("hold_token", frappe.generate_hash(length=32), update_modified=False)
		set_hold(self.hold_token, self.event, quantities, expires_at or self.draft_hold_expiry())

	def draft_hold_expiry(self):
		if self.payment_method == OFFLINE_PAYMENT_METHOD:
			return self.event_end()
		if self.status == "Payment Pending":
			return add_to_date(now_datetime(), hours=payment_offer_hours(self.event))
		return add_to_date(now_datetime(), minutes=PAYMENT_HOLD_MINUTES)

	def event_end(self):
		_start, end = build_event_datetimes(frappe.get_cached_doc("Buzz Event", str(self.event)))
		return end

	def hold_until_approval(self):
		extend_hold(self.hold_token, self.event_end())

	def fetch_amounts_from_ticket_types(self):
		for attendee in self.attendees:
			ticket_type = frappe.get_cached_doc("Event Ticket Type", str(attendee.ticket_type))
			self.currency = self.currency or ticket_type.prices[0].currency
			attendee.currency = self.currency
			attendee.amount = 0 if self.is_invite else ticket_type.price_in(attendee.currency)

	def validate_add_ons_currency(self):
		add_on_rows = self._attendee_add_on_rows()
		for attendee in self.attendees:
			if not attendee.add_ons:
				continue
			if any(
				row.price and row.currency != self.currency for row in add_on_rows.get(attendee.add_ons, [])
			):
				frappe.throw(_("Paid add-ons can't be paid in {0}").format(self.currency))

	def on_submit(self):
		self.log_if_coupon_overused()
		self.generate_tickets()
		release_hold(self.hold_token)
		self.capture_confirmed()
		if self.is_self_service_booking():
			self.notify_team("new_booking", _("New booking for {0}: booking {1}"))
		if frappe.in_test:
			self.send_confirmation_email_safely()
			return
		frappe.enqueue(
			"buzz.ticketing.doctype.event_booking.event_booking.send_booking_confirmation_email_job",
			booking_name=self.name,
			queue="short",
			enqueue_after_commit=True,
		)

	def send_confirmation_email_safely(self):
		try:
			self.send_booking_confirmation_email()
		except Exception:
			frappe.log_error(
				title="Booking confirmation email failed",
				reference_doctype=self.doctype,
				reference_name=self.name,
			)

	def capture_confirmed(self):
		if not self.total_amount:
			payment = "free"
		elif self.payment_method == OFFLINE_PAYMENT_METHOD:
			payment = "offline"
		else:
			payment = "online"

		telemetry.capture(
			"booking_confirmed",
			{
				"payment": payment,
				"attendees": telemetry.count_bucket(len(self.attendees)),
				"coupon": bool(self.coupon_code),
				"add_ons": any(attendee.add_ons for attendee in self.attendees),
				"utm": bool(self.utm_parameters),
				"taxed": bool(self.tax_amount),
			},
		)

	@property
	def is_free_approved_request(self) -> bool:
		"""Approving a free request confirms it at once, so this email is the approval notice."""
		return self.request_type in ("Approval", "Waitlist") and not self.total_amount

	def send_booking_confirmation_email(self):
		event_doc = frappe.get_cached_doc("Buzz Event", str(self.event))
		team_settings = get_event_team_settings(self.event)
		subject = _("Your booking for {0} is confirmed")
		if self.is_free_approved_request:
			subject = _("You're approved for {0}: your booking is confirmed")
		# Fallback to the team default if event-level not set
		self.send_booking_email(
			template=(
				event_doc.booking_confirmation_email_template
				or team_settings.default_booking_confirmation_email_template
			),
			builtin="booking_confirmation",
			subject=subject.format(event_doc.title),
			always=self.is_free_approved_request,
		)

	def send_offline_acknowledgement_email(self):
		"""Tell the booker their offline payment is awaiting verification. Sent while the
		booking is still a draft, so the confirmation above stays the approval's job."""
		event_doc = frappe.get_cached_doc("Buzz Event", str(self.event))
		self.send_booking_email(
			template=event_doc.offline_acknowledgement_email_template,
			builtin="offline_booking_acknowledgement",
			subject=_("We received your booking for {0} — payment verification pending").format(
				event_doc.title
			),
		)

	def send_booking_email(
		self,
		template: str | None,
		builtin: str,
		subject: str,
		always: bool = False,
		recipient: str | None = None,
		sender: str | None = None,
		**extra_args,
	) -> None:
		"""`always` sends it even when the event mutes booking confirmations."""
		recipient = recipient or self.get_booking_email_recipient(always)
		if not recipient:
			return

		args = {**self.get_booking_email_args(), **extra_args}

		content = None
		if template:
			email_template = render_email_template(template, args)
			subject = email_template.get("subject") or subject
			content = email_template.get("message")

		full_document = not template or is_full_document(content)
		frappe.sendmail(
			recipients=[recipient],
			subject=subject,
			content=content,
			template=None if template else builtin,
			raw_html=full_document,
			add_css=not full_document,
			args=args,
			sender=sender,
			auto_submitted="auto-generated",
			reference_doctype=self.doctype,
			reference_name=self.name,
		)

	def get_booking_email_recipient(self, always: bool = False) -> str | None:
		"""Who to email about this booking, or None when nobody should be emailed."""
		# Never email system/placeholder users — they are not real recipients.
		if self.user in ("Administrator", "Guest"):
			return None

		if not always and not frappe.get_cached_value(
			"Buzz Event", str(self.event), "send_booking_confirmation_email"
		):
			return None

		return email_of(self.user)

	def get_booking_email_args(self) -> dict:
		event_doc = frappe.get_cached_doc("Buzz Event", str(self.event))
		return {
			"doc": self,
			"event_doc": event_doc,
			"meeting": OnlineMeeting(event_doc),
			"event_title": event_doc.title,
			"venue": event_doc.get_venue_name(),
			"attendee_rows": self.get_attendee_email_rows(),
			"support_email": get_event_team_settings(self.event).support_email,
		}

	def get_attendee_email_rows(self) -> list[dict]:
		# Pre-fetch ticket type titles in a single query so the email template
		# loop stays a pure display operation (no per-attendee DB round-trips).
		ticket_type_names = list({attendee.ticket_type for attendee in self.attendees})
		ticket_type_titles = {}
		if ticket_type_names:
			# Ticket types autoname to integers but arrive off the attendee row as
			# strings, so both sides of the lookup are cast before they are compared.
			ticket_type_titles = {
				str(row.name): row.title
				for row in frappe.get_all(
					"Event Ticket Type",
					filters={"name": ["in", ticket_type_names]},
					fields=["name", "title"],
				)
			}

		return [
			{
				"full_name": attendee.full_name
				or " ".join(part for part in (attendee.first_name, attendee.last_name) if part),
				"ticket_type_title": ticket_type_titles.get(str(attendee.ticket_type), attendee.ticket_type),
				"number_of_add_ons": attendee.number_of_add_ons,
				"amount": (attendee.amount or 0) + (attendee.add_on_total or 0),
			}
			for attendee in self.attendees
		]

	def has_invoice(self) -> bool:
		return bool(self.invoice_requested and self.docstatus == 1 and self.total_amount)

	def get_invoice(self) -> dict:
		return BookingInvoice(self).context()

	def log_if_coupon_overused(self):
		"""`validate` checks the limit before payment; a late payment is booked even past it."""
		if self.flags.payment_received:
			for name in {self.coupon_code, self.access_code} - {None, ""}:
				self.log_if_overused(frappe.get_doc("Buzz Coupon Code", name))

	def log_if_overused(self, coupon: BuzzCouponCode):
		if not coupon.usage_limit or coupon.times_used(exclude=self.name) < coupon.usage_limit:
			return
		frappe.log_error(
			title=_("Coupon {0} overused by a payment that arrived late").format(coupon.name),
			reference_doctype=self.doctype,
			reference_name=self.name,
		)

	def generate_tickets(self):
		custom_field_map = None
		if any(attendee.custom_fields for attendee in self.attendees):
			custom_field_defs = form_questions(str(self.event), ATTENDEE_FORM_DOCTYPE)
			custom_field_map = {cf["fieldname"]: cf for cf in custom_field_defs}

		for attendee in self.attendees:
			ticket = frappe.new_doc("Event Ticket")
			ticket.event = self.event
			ticket.booking = self.name
			ticket.ticket_type = attendee.ticket_type
			ticket.first_name = attendee.first_name
			ticket.last_name = attendee.last_name
			ticket.attendee_email = attendee.email

			if attendee.add_ons:
				add_ons_list = frappe.get_cached_doc("Attendee Ticket Add-on", attendee.add_ons).add_ons
				ticket.add_ons = add_ons_list

			# Add custom fields from attendee to ticket
			if attendee.custom_fields and custom_field_map:
				custom_fields_data = attendee.custom_fields
				if isinstance(custom_fields_data, str):
					try:
						custom_fields_data = frappe.parse_json(custom_fields_data)
					except (ValueError, TypeError):
						custom_fields_data = {}

				for field_name, field_value in custom_fields_data.items():
					if field_value and field_name in custom_field_map:
						field_def = custom_field_map[field_name]
						ticket.append(
							"additional_fields",
							{
								"fieldname": field_name,
								"value": str(field_value),
								"label": field_def["label"],
								"fieldtype": field_def["fieldtype"],
							},
						)

			ticket.docstatus = 1
			ticket.flags.ignore_permissions = 1
			ticket.insert()

	def on_payment_authorized(self, payment_status: str):
		if payment_status in ("Authorized", "Completed"):
			# payment success, submit the booking
			# The money is taken, so a sold-out ticket type or stale coupon must not fail it.
			self.flags.payment_received = True
			self.payment_status = "Paid"
			self.status = "Confirmed"
			self.update_payment_record()

	def update_payment_record(self):
		try:
			mark_payment_as_received(self.doctype, self.name)
			self.flags.ignore_permissions = 1
			self.submit()
		except Exception:
			frappe.log_error(frappe.get_traceback(), _("Booking Failed"))
			frappe.throw(frappe._("Booking Failed! Please contact support."))

	def is_self_service_booking(self) -> bool:
		"""True when the guest completed the booking (checkout or online payment), not when the
		team invited, approved, or submitted it themselves."""
		if self.is_invite or self.flags.organizer_override or self.status == "Approved":
			return False
		# The gateway's webhook runs as Administrator, who has every team's access.
		if self.flags.payment_received:
			return True
		return not has_section_permission(self.event, "guests", "write", frappe.session.user)

	def notify_team(self, kind: str, subject: str, section: str | None = None) -> None:
		"""`subject` takes the event's title, then the booking's name. `section` defaults to guests."""
		notify_event_team(
			kind,
			self.event,
			subject.format(frappe.get_cached_value("Buzz Event", self.event, "title"), self.name),
			self.doctype,
			self.name,
			booking_dashboard_path(self),
			section=section,
		)

	def email_booker(self, subject: str, message: str, *message_args) -> None:
		"""`subject` and `message` take the event's title first, then `message_args`."""
		recipient = self.get_booking_email_recipient(always=True)
		if not recipient:
			return
		event = frappe.get_cached_doc("Buzz Event", str(self.event))
		notify_by_email(
			title=subject.format(event.title),
			message=message.format(frappe.bold(escape_html(event.title)), *message_args),
			event=event,
			recipients=[recipient],
			reference_doctype=self.doctype,
			reference_name=self.name,
		)

	def on_cancel(self):
		self.ignore_linked_doctypes = ["Ticket Cancellation Request"]
		self.cancel_all_tickets()

	def cancel_all_tickets(self):
		tickets = frappe.db.get_all(
			"Event Ticket", filters={"booking": self.name, "docstatus": 1}, pluck="name"
		)
		for name in tickets:
			ticket = frappe.get_doc("Event Ticket", name)
			# A team answering a cancellation request holds no permission on the tickets.
			ticket.flags.ignore_permissions = self.flags.ignore_permissions
			ticket.cancel()

	@frappe.whitelist()
	def get_refund_summary(self) -> dict:
		"""
		Get the amount and tickets still refundable on this booking.

		Returns:
		    committed: amount the gateway has refunded or not answered on yet
		    remaining: booking total minus the committed amount, the most a new refund may be
		    tickets: tickets no committed refund has claimed, from `get_refundable_tickets`
		"""
		return self.refund_summary()

	def refund_summary(self, for_update: bool = False) -> dict:
		"""`get_refund_summary`, with locking reads for whoever is about to act on the figures."""
		# Read by both the refund dialog and `refund`, so what an operator is
		# offered cannot drift from what the server accepts.
		refunds = get_committed_refunds(self.name, for_update)
		committed = sum(flt(refund.amount) for refund in refunds)

		return {
			"committed": committed,
			"remaining": flt(flt(self.total_amount) - committed, self.precision("total_amount")),
			"tickets": self.get_refundable_tickets(for_update),
		}

	def get_refundable_tickets(self, for_update: bool = False) -> list[dict]:
		"""
		Get the tickets neither a committed refund nor the front desk has claimed,
		one row per ticket.

		Returns:
		    ticket: name of the Event Ticket
		    attendee: name of whoever the ticket was booked for
		    ticket_type: the attendee's ticket type
		    amount: the ticket's share of what the buyer was charged
		"""
		claimed = get_committed_tickets(self.name, for_update)
		attendee_totals = [flt(attendee.amount) + flt(attendee.add_on_total) for attendee in self.attendees]
		booked = sum(attendee_totals)

		# Attendee amounts are pre-tax and pre-discount, so scale them to what was charged.
		charged_share = (flt(self.total_amount) / booked) if booked else 0

		booked_tickets = frappe.db.get_values(
			"Event Ticket",
			{"booking": self.name, "docstatus": 1},
			["name", "attendee_email", "ticket_type"],
			as_dict=True,
			order_by="creation asc",
			for_update=for_update,
		)
		used = get_checked_in_tickets([ticket.name for ticket in booked_tickets], for_update)

		tickets_by_attendee = {}
		for ticket in booked_tickets:
			tickets_by_attendee.setdefault((ticket.attendee_email, cstr(ticket.ticket_type)), []).append(
				ticket.name
			)

		refundable = []
		for attendee, attendee_total in zip(self.attendees, attendee_totals, strict=True):
			matches = tickets_by_attendee.get((attendee.email, cstr(attendee.ticket_type)))
			if not matches:
				continue

			ticket = matches.pop(0)
			if ticket in claimed or ticket in used:
				continue

			refundable.append(
				{
					"ticket": ticket,
					"attendee": attendee.full_name
					or " ".join(part for part in (attendee.first_name, attendee.last_name) if part),
					"ticket_type": attendee.ticket_type,
					"amount": flt(attendee_total * charged_share, self.precision("total_amount")),
				}
			)

		return refundable

	@frappe.whitelist(methods=["POST"])
	def refund(self, amount: float, tickets: list[str] | None = None) -> str:
		"""Refund `amount` against this booking's payment and return the refund's status."""
		frappe.only_for("System Manager")
		return self.issue_refund(amount, tickets)

	def issue_refund(
		self, amount: float, tickets: list[str] | None = None, cancellation_request: str | None = None
	) -> str:
		"""`refund` without its role check: the caller decides who may. `cancellation_request` is the
		buyer's request this refund answers."""
		payment = self.get_received_payment()
		self.lock_for_refund(payment.payment_request)
		tickets = frappe.parse_json(tickets) if isinstance(tickets, str) else tickets
		self.validate_refund(flt(amount), tickets)

		# The picked tickets are only recorded here. They are cancelled once the
		# gateway settles the refund, since a refund can still fail. A custom
		# amount maps to no ticket, so it cancels nothing.
		refund = frappe.get_doc(
			{
				"doctype": "Event Booking Refund",
				"booking": self.name,
				"payment": payment.name,
				"status": "Initiated",
				"amount": flt(amount),
				"currency": self.currency,
				"tickets": [{"ticket": ticket} for ticket in tickets or []],
				"cancellation_request": cancellation_request,
			}
		).insert(ignore_permissions=True)
		try:
			gateway_refund = payments.refund(payment.payment_request, flt(amount), reference=refund.name)
		except payments.SplitAlreadySettledError:
			frappe.throw(_("This payment has already been paid out to you. Refund the attendee directly."))
		frappe.db.set_value("Event Booking Refund", refund.name, "refund_id", gateway_refund.refund_id)

		return frappe.db.get_value("Event Booking Refund", refund.name, "status")

	def lock_for_refund(self, payment_request: str) -> None:
		"""The payment request, then the booking: the order bwh_payments' refund callbacks take them in."""
		frappe.db.get_value("Gateway Payment Request", payment_request, "name", for_update=True)
		frappe.db.get_value("Event Booking", self.name, "name", for_update=True)

	def on_refund_update(self, gateway_refund) -> None:
		"""bwh_payments reports a refund on this booking's payment, from Buzz or the gateway's dashboard."""
		record_gateway_refund(self.name, gateway_refund)

	@frappe.whitelist()
	def sync_refunds(self) -> dict:
		"""Ask the gateway about every refund on this booking that has not settled yet."""
		frappe.only_for("System Manager")

		payments.sync_refunds(self.get_received_payment().payment_request)
		return {
			"pending": frappe.db.count("Event Booking Refund", {"booking": self.name, "status": "Initiated"})
		}

	def validate_refund(self, amount: float, tickets: list[str] | None = None) -> None:
		# Locking reads: a plain one can miss a refund another worker has just committed.
		summary = self.refund_summary(for_update=True)

		if amount <= 0:
			frappe.throw(_("Refund amount must be greater than 0"))

		if flt(amount, self.precision("total_amount")) > summary["remaining"]:
			frappe.throw(
				_("Only {0} is left to refund on this booking").format(
					frappe.format_value(
						summary["remaining"], {"fieldtype": "Currency", "options": "currency"}, self
					)
				)
			)

		if get_checked_in_tickets(tickets or [], for_update=True):
			# The attendee has been through the door, so the ticket has been used.
			frappe.throw(_("A ticket that has been checked in cannot be refunded"))

		refundable = {ticket["ticket"] for ticket in summary["tickets"]}
		if not set(tickets or []) <= refundable:
			# Ticket belongs to another booking, or an earlier refund claimed it.
			frappe.throw(_("Those tickets cannot be refunded against this booking"))

	def set_refund_status(self) -> None:
		"""Recompute refunded amount and status from the refunds against this booking."""
		# Locking reads under the booking lock: a plain read keeps the snapshot from before another
		# worker settled a refund, and would write back a smaller refunded amount.
		frappe.db.get_value("Event Booking", self.name, "name", for_update=True)
		refunds = frappe.db.get_values(
			"Event Booking Refund",
			{"booking": self.name},
			["amount", "status"],
			as_dict=True,
			for_update=True,
		)
		processed = sum(flt(refund.amount) for refund in refunds if refund.status == "Processed")
		self.refunded_amount = flt(processed, self.precision("total_amount"))

		if self.refunded_amount >= flt(self.total_amount):
			status = "Refunded"
		elif self.refunded_amount:
			status = "Partially Refunded"
		elif any(refund.status == "Initiated" for refund in refunds):
			status = "Refund Initiated"
		else:
			status = ""

		self.db_set({"refunded_amount": self.refunded_amount, "refund_status": status}, notify=True)

	def get_received_payment(self):
		payment = self.find_received_payment()
		if not payment:
			frappe.throw(_("No received payment found for this booking"))
		return payment

	def find_received_payment(self) -> frappe._dict | None:
		"""The latest payment a refund can go back through."""
		payment = frappe.get_all(
			"Event Payment",
			filters={
				"reference_doctype": self.doctype,
				"reference_docname": self.name,
				"payment_received": 1,
			},
			fields=["name", "payment_gateway", "payment_request", "amount"],
			order_by="creation desc",
			limit=1,
		)

		return payment[0] if payment and payment[0].payment_request else None

	@frappe.whitelist(methods=["POST"])
	def approve_booking(self):
		"""Approve the booking and submit it to generate tickets."""
		frappe.only_for("Event Manager")
		if self.status in OPEN_STATUSES:
			RegistrationRequest(self).approve()
			frappe.msgprint(_("Request has been approved!"))
			return

		self.status = "Approved"
		self.flags.payment_received = True
		if self.payment_status == "Verification Pending":
			self.payment_status = "Paid"

		self.flags.ignore_permissions = True
		self.submit()
		frappe.msgprint(_("Booking has been approved!"))

	@frappe.whitelist()
	def reject_booking(self):
		"""Reject and discard the booking."""
		frappe.only_for("Event Manager")
		if self.status in OPEN_STATUSES:
			RegistrationRequest(self).decline()
			frappe.msgprint(_("Request has been declined!"))
			return

		self.flags.ignore_permissions = True
		self.discard()
		self.db_set("status", "Rejected")
		release_hold(self.hold_token)
		frappe.msgprint(_("Booking has been rejected!"))

	def apply_coupon_if_applicable(self):
		self.discount_amount = 0
		coupon = self.get_coupon()
		self.coupon_code = coupon.name if coupon else None
		if coupon:
			self.discount_amount = coupon.discount_for(self)
			self.total_amount = self.net_amount - self.discount_amount

	def get_coupon(self) -> BuzzCouponCode | None:
		if self.flags.payment_received:
			# The buyer paid this price, so keep the coupon it was quoted with.
			return frappe.get_doc("Buzz Coupon Code", self.coupon_code) if self.coupon_code else None
		BuzzCouponCode.lock_for(self)
		access_code = self.get_usable_access_code()
		if access_code and access_code.discount_type != "None":
			return access_code
		if access_code or not self.coupon_code:
			return BuzzCouponCode.best_automatic(self, use_cache=False)
		return self.get_usable_coupon(self.coupon_code)

	def get_usable_access_code(self) -> BuzzCouponCode | None:
		access_code = self.get_access_code()
		return self.get_usable_coupon(access_code.name) if access_code else None

	def get_usable_coupon(self, name: str) -> BuzzCouponCode:
		coupon = frappe.get_doc("Buzz Coupon Code", name)
		if reason := coupon.unusable_reason(self):
			frappe.throw(reason)
		return coupon


def send_booking_confirmation_email_job(booking_name: str) -> None:
	booking = frappe.get_doc("Event Booking", booking_name)
	if booking.docstatus != 1:
		return
	booking.send_confirmation_email_safely()


def get_checked_in_tickets(tickets: list[str], for_update: bool = False) -> set[str]:
	"""Of the tickets given, the ones whose attendee has already been through the door."""
	if not tickets:
		return set()
	return set(
		frappe.db.get_values(
			"Event Check In",
			{"ticket": ("in", tickets), "docstatus": 1},
			"ticket",
			for_update=for_update,
			pluck=True,
		)
	)


def on_doctype_update():
	frappe.db.add_index("Event Booking", ["event", "docstatus", "status"])
	frappe.db.add_index("Event Booking", ["event", "request_type", "docstatus"])
	frappe.db.add_index("Event Booking", ["event", "creation"])
	frappe.db.add_index("Event Booking", ["user", "docstatus"])
	frappe.db.add_index("Event Booking", ["coupon_code", "docstatus"])
	frappe.db.add_index("Event Booking", ["access_code", "docstatus"])
