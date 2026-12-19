import hashlib
import hmac
from typing import TYPE_CHECKING

import frappe
from frappe import _
from frappe.utils import (
	cstr,
	get_fullname,
	validate_email_address,
	validate_phone_number_with_country_code,
)
from frappe.utils.password import get_encryption_key

from buzz.api.booking.exceptions import (
	AddOnNotForEvent,
	AddOnNotForTicketType,
	InvalidAddOnValue,
	InvalidCoupon,
	InvoiceDetailsMissing,
	RegistrationsClosed,
	TooManyTicketsInBooking,
)
from buzz.api.booking.guests import get_or_create_guest_user, verify_guest_otp
from buzz.api.booking.schemas import (
	MAX_TICKETS_PER_IP,
	BookingRequest,
	FreeBookingResponse,
	OfflineBookingResponse,
	PaymentLinkResponse,
	RequestResponse,
)
from buzz.api.filters.conditions import form_questions_by_doctype
from buzz.api.forms.answers import CustomAnswers
from buzz.emails import validate_deliverable_email
from buzz.events.doctype.buzz_form.form_types import (
	ATTENDEE_FORM_DOCTYPE,
	REGISTRATION_FORM_DOCTYPE,
	is_registration_closed,
)
from buzz.payments import get_payment_link_for_booking
from buzz.ticketing.doctype.buzz_coupon_code.buzz_coupon_code import BuzzCouponCode
from buzz.ticketing.doctype.event_booking.registration_request import RegistrationRequest
from buzz.ticketing.doctype.event_ticket_type.event_ticket_type import (
	default_currency,
	start_capacity_transaction,
)
from buzz.ticketing.doctype.ticket_add_on.ticket_add_on import add_on_options
from buzz.ticketing.doctype.ticket_hold.ticket_hold import release_hold
from buzz.utils import ZOOM_BACKED_CATEGORIES

if TYPE_CHECKING:
	from buzz.events.doctype.buzz_event.buzz_event import BuzzEvent
	from buzz.ticketing.doctype.event_booking.event_booking import EventBooking

OFFLINE_PAYMENT_METHOD = "Offline"


def validate_add_on(catalog, value: str | None, ticket_type: str) -> None:
	if not catalog:
		AddOnNotForEvent.throw()
	scope = [str(row.ticket_type) for row in catalog.ticket_types]
	if scope and ticket_type not in scope:
		AddOnNotForTicketType.throw()
	if catalog.user_selects_option and value not in add_on_options(catalog.options):
		InvalidAddOnValue.throw(value=value)


class BookingService:
	"""Create an Event Booking from a validated request and hand back the next step."""

	def __init__(self, request: BookingRequest):
		self.request = request

	@property
	def event(self) -> "BuzzEvent":
		return frappe.get_cached_doc("Buzz Event", str(self.request.event))

	def process(self) -> FreeBookingResponse | OfflineBookingResponse | PaymentLinkResponse | RequestResponse:
		start_capacity_transaction()
		self.validate_ticket_count()
		self.validate_event()
		self.validate_offline_currency()
		self.validate_answers()
		self.validate_add_ons()
		booking = self.build_booking()
		if booking.is_request:
			RegistrationRequest(booking).validate_no_open_request()
		booking.insert(ignore_permissions=True)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit
		return self.finalize(booking)

	# Holds only cover ticket types with a limit, so unlimited ones are capped here.
	def validate_ticket_count(self) -> None:
		if len(self.request.attendees) > MAX_TICKETS_PER_IP:
			TooManyTicketsInBooking.throw(limit=MAX_TICKETS_PER_IP)

	def validate_offline_currency(self) -> None:
		currency = self.request.currency
		if self.request.is_offline and currency and currency != default_currency(self.request.event):
			frappe.throw(_("Offline payment isn't available when paying in {0}").format(currency))

	def validate_event(self) -> None:
		if not self.event.is_published:
			frappe.throw(_("Event is not live"))
		if are_registrations_closed(self.event):
			RegistrationsClosed.throw()

	def validate_answers(self) -> None:
		"""Check every registration answer, booking- and attendee-level, before anything with
		a side effect runs.

		verify_guest_otp deletes the code from the cache, and no rollback puts it back, so an
		answer rejected later in build_booking would cost the guest a fresh OTP.
		"""
		# A condition may name any standard field the form shows, so each gets the values sent.
		event = str(self.request.event)
		doctypes = (REGISTRATION_FORM_DOCTYPE, ATTENDEE_FORM_DOCTYPE)
		questions_by_doctype = form_questions_by_doctype(event, doctypes)
		form = frappe.qb.DocType("Buzz Form")
		rules_rows = (
			frappe.qb.from_(form)
			.select(form.form_doctype, form.logic_rules)
			.where((form.event == event) & form.form_doctype.isin(list(doctypes)))
		).run(as_dict=True)
		rules_by_doctype = {row.form_doctype: row.logic_rules for row in rules_rows}

		booking_questions = CustomAnswers(
			questions_by_doctype[REGISTRATION_FORM_DOCTYPE],
			rules_by_doctype.get(REGISTRATION_FORM_DOCTYPE),
		)
		attendee_questions = CustomAnswers(
			questions_by_doctype[ATTENDEE_FORM_DOCTYPE],
			rules_by_doctype.get(ATTENDEE_FORM_DOCTYPE),
		)
		self.booking_answers = booking_questions.rows(
			self.request.booking_custom_fields or {}, self.request.model_dump()
		)
		self.attendee_answers = [
			attendee_questions.rows(
				attendee.get("custom_fields") or {},
				{**attendee, "ticket_type": cstr(attendee.get("ticket_type"))},
			)
			for attendee in self.request.attendees
		]

	def validate_add_ons(self) -> None:
		"""Every add-on named in the request must be an enabled add-on of this event, in scope
		for the attendee's ticket type, and its value one of the add-on's options. Runs before
		build_booking so a bad selection is rejected before any document is written."""
		has_add_ons = any(attendee.get("add_ons") for attendee in self.request.attendees)
		self._allowed_add_ons = self.allowed_add_ons() if has_add_ons else {}
		for attendee in self.request.attendees:
			ticket_type = cstr(attendee.get("ticket_type"))
			for add_on in attendee.get("add_ons") or []:
				validate_add_on(self._allowed_add_ons.get(add_on["add_on"]), add_on.get("value"), ticket_type)

	def allowed_add_ons(self) -> dict:
		rows = frappe.db.get_all(
			"Ticket Add-on",
			filters={"event": str(self.request.event), "enabled": 1},
			fields=[
				"name",
				"price",
				"currency",
				"options",
				"user_selects_option",
				{"ticket_types": ["ticket_type"]},
			],
		)
		return {row.name: row for row in rows}

	def build_booking(self) -> "EventBooking":
		booking = frappe.new_doc("Event Booking")
		booking.event = self.request.event
		self.apply_code(booking)
		booking.currency = self.request.currency
		booking.hold_token = self.request.hold_token
		booking.user = self.resolve_user()
		self.apply_buyer_details(booking)
		self.apply_invoice_details(booking)
		self.append_utm_parameters(booking)
		self.append_custom_fields(booking)
		self.append_attendees(booking)
		RegistrationRequest(booking).start()
		return booking

	def apply_code(self, booking: "EventBooking") -> None:
		"""Put the typed code in the field its coupon type is counted by."""
		if not self.request.coupon_code:
			return
		coupon = BuzzCouponCode.find_by_code(self.request.event, self.request.coupon_code)
		if not coupon:
			InvalidCoupon.throw()
		booking.set(coupon.usage_field, coupon.name)

	def resolve_user(self) -> str:
		if frappe.session.user != "Guest":
			return frappe.session.user
		return self.resolve_guest_user()

	def resolve_guest_user(self) -> str:
		if not self.event.allow_guest_booking:
			frappe.throw(_("Please log in to access this feature"), frappe.AuthenticationError)
		if not self.request.guest_email:
			frappe.throw(_("Email is required for guest booking"))
		validate_email_address(self.request.guest_email, throw=True)
		validate_deliverable_email(self.request.guest_email)
		self.verify_guest()
		return get_or_create_guest_user(self.request.guest_email, self.guest_full_name())

	def verify_guest(self) -> None:
		method = self.event.guest_verification_method
		if method not in ("Email OTP", "Phone OTP"):
			return
		if not self.request.otp:
			frappe.throw(_("Verification code is required"))
		if method == "Email OTP":
			verify_guest_otp("email", self.request.guest_email.lower().strip(), self.request.otp)
			return
		if not self.request.guest_phone:
			frappe.throw(_("Phone number is required"))
		guest_phone = self.request.guest_phone.strip()
		validate_phone_number_with_country_code(guest_phone, _("Phone Number"))
		verify_guest_otp("phone", guest_phone, self.request.otp)

	def guest_full_name(self) -> str:
		first_name = (self.request.attendees[0].get("first_name") or "").strip()
		last_name = (self.request.attendees[0].get("last_name") or "").strip()
		full_name = (self.request.guest_full_name or "").strip() or f"{first_name} {last_name}".strip()
		if not full_name:
			frappe.throw(_("Full name is required for guest booking"))
		return full_name

	# Who pays and receives the confirmation; falls back to the guest contact or the booking user.
	def apply_buyer_details(self, booking: "EventBooking") -> None:
		request = self.request
		booking.buyer_email = (
			request.buyer_email or request.guest_email or frappe.db.get_value("User", booking.user, "email")
		)
		booking.buyer_name = request.buyer_name or request.guest_full_name or get_fullname(booking.user)
		booking.buyer_phone = request.buyer_phone or request.guest_phone
		if booking.buyer_email:
			validate_email_address(booking.buyer_email, throw=True)
			validate_deliverable_email(booking.buyer_email)
		if booking.buyer_phone:
			validate_phone_number_with_country_code(booking.buyer_phone, _("Phone Number"))

	def apply_invoice_details(self, booking: "EventBooking") -> None:
		if not (self.event.apply_tax and self.request.invoice_requested):
			return
		if not (self.request.tax_id and self.request.business_name):
			InvoiceDetailsMissing.throw()
		booking.update(
			{
				"invoice_requested": 1,
				"tax_id": self.request.tax_id,
				"business_name": self.request.business_name,
				"billing_address": self.request.billing_address,
				"billing_state": self.request.billing_state,
			}
		)

	def append_utm_parameters(self, booking: "EventBooking") -> None:
		for utm_parameter in self.request.utm_parameters or []:
			booking.append(
				"utm_parameters",
				{"utm_name": utm_parameter.get("utm_name"), "value": utm_parameter.get("value")},
			)

	def append_custom_fields(self, booking: "EventBooking") -> None:
		for answer in self.booking_answers:
			booking.append("additional_fields", answer)

	def append_attendees(self, booking: "EventBooking") -> None:
		self.validate_zoom_last_names()
		for attendee, answers in zip(self.request.attendees, self.attendee_answers, strict=True):
			booking.append("attendees", self.attendee_row(attendee, answers))

	def validate_zoom_last_names(self) -> None:
		if self.event.category not in ZOOM_BACKED_CATEGORIES:
			return
		for attendee in self.request.attendees:
			if not (attendee.get("last_name") or "").strip():
				frappe.throw(_("Last name is required for all attendees in Zoom events"))

	def attendee_row(self, attendee: dict, answers: list[dict]) -> dict:
		first_name, last_name = resolve_attendee_names(attendee)

		add_ons = attendee.get("add_ons", None)
		if add_ons:
			add_ons = create_add_on_doc(
				f"{first_name} {last_name}".strip(), add_ons, getattr(self, "_allowed_add_ons", None)
			)

		values = attendee.get("custom_fields") or {}
		custom_fields = {answer["fieldname"]: values[answer["fieldname"]] for answer in answers}

		return {
			"first_name": first_name,
			"last_name": last_name,
			"email": attendee.get("email"),
			"ticket_type": attendee.get("ticket_type"),
			"add_ons": add_ons.name if add_ons else None,
			"custom_fields": custom_fields if custom_fields else None,
		}

	def finalize(
		self, booking: "EventBooking"
	) -> FreeBookingResponse | OfflineBookingResponse | PaymentLinkResponse | RequestResponse:
		if booking.is_request:
			return self.request_response(booking)
		if booking.total_amount == 0:
			return self.free_booking_response(booking)
		if self.request.is_offline:
			return self.offline_booking_response(booking)
		return self.payment_link_response(booking)

	def free_booking_response(self, booking: "EventBooking") -> FreeBookingResponse:
		booking.flags.ignore_permissions = True
		booking.submit()
		return FreeBookingResponse(booking_name=booking.name, redirect_to=success_path(booking.name))

	def request_response(self, booking: "EventBooking") -> RequestResponse:
		"""A request holds no tickets until an organizer approves it."""
		release_hold(booking.hold_token)
		RegistrationRequest(booking).send_received_email()
		booking.notify_team(
			"new_request",
			_("New waitlist entry for {0}: booking {1}")
			if booking.status == "Waitlisted"
			else _("New request to join {0}: booking {1}"),
		)
		return RequestResponse(
			booking_name=booking.name, redirect_to=success_path(booking.name), request_status=booking.status
		)

	def offline_booking_response(self, booking: "EventBooking") -> OfflineBookingResponse:
		method = self.offline_method()
		booking.payment_method = OFFLINE_PAYMENT_METHOD
		booking.offline_payment_method = method.title
		booking.status = "Approval Pending"
		booking.payment_status = "Verification Pending"
		booking.flags.ignore_permissions = True
		booking.save()
		booking.hold_until_approval()
		self.attach_payment_proof(booking)
		self.acknowledge_offline_booking(booking)
		booking.notify_team(
			"payment_to_verify", _("Payment to verify for {0}: booking {1}"), section="payments"
		)
		return OfflineBookingResponse(booking_name=booking.name, offline_payment=True)

	def acknowledge_offline_booking(self, booking: "EventBooking") -> None:
		"""The booking is only a draft until an approval verifies the payment, so this
		acknowledgement is the booker's only receipt until then."""
		try:
			booking.send_offline_acknowledgement_email()
		except Exception:
			frappe.log_error(
				title="Offline booking acknowledgement email failed",
				reference_doctype=booking.doctype,
				reference_name=booking.name,
			)

	def offline_method(self) -> dict:
		filters = {"event": self.request.event, "enabled": 1}
		if self.request.offline_payment_method:
			filters["name"] = self.request.offline_payment_method
		method = frappe.db.get_value("Offline Payment Method", filters, ["name", "title"], as_dict=True)
		if not method:
			frappe.throw(_("Offline payment is not enabled for this event"))
		return method

	def attach_payment_proof(self, booking: "EventBooking") -> None:
		if not self.request.payment_proof:
			return
		try:
			frappe.get_doc(
				{
					"doctype": "File",
					"file_url": self.request.payment_proof,
					"attached_to_doctype": "Event Booking",
					"attached_to_name": booking.name,
					"is_private": 1,
				}
			).insert(ignore_permissions=True)
		except Exception as exception:
			frappe.log_error(f"Failed to attach payment proof: {exception}")

	def payment_link_response(self, booking: "EventBooking") -> PaymentLinkResponse:
		return PaymentLinkResponse(
			payment_link=get_payment_link_for_booking(
				booking.name,
				redirect_to=f"/b/booking-success/{booking.name}?token={get_booking_access_token(booking.name)}",
				payment_gateway=self.request.payment_gateway,
			)
		)


def success_path(booking_name: str) -> str:
	return f"/booking-success/{booking_name}?token={get_booking_access_token(booking_name)}"


def are_registrations_closed(event_doc) -> bool:
	form = frappe.qb.DocType("Buzz Form")
	rows = (
		frappe.qb.from_(form)
		.select(form.publish, form.auto_close_at)
		.where((form.event == str(event_doc.name)) & (form.form_doctype == REGISTRATION_FORM_DOCTYPE))
		.limit(1)
	).run(as_dict=True)
	return is_registration_closed(rows[0] if rows else None, event_doc)


def resolve_attendee_names(attendee: dict) -> tuple[str, str]:
	first_name = (attendee.get("first_name") or "").strip()
	last_name = (attendee.get("last_name") or "").strip()

	if not first_name and attendee.get("full_name"):
		name_parts = attendee["full_name"].strip().split(" ", 1)
		first_name = name_parts[0]
		last_name = last_name or (name_parts[1] if len(name_parts) > 1 else "")

	return first_name, last_name


def create_add_on_doc(attendee_name: str, add_ons: list[dict], catalog: dict | None = None):
	# Price and currency are read from the catalog and overwrite whatever the request
	# carried. The Ticket Add-on Value price field only fetches when left empty, so a
	# price sent in the payload would otherwise be charged as-is.
	for add_on in add_ons:
		entry = catalog.get(add_on["add_on"]) if catalog else None
		if entry is not None:
			price, currency = entry.price, entry.currency
		else:
			price, currency = frappe.db.get_value("Ticket Add-on", add_on["add_on"], ["price", "currency"])
		add_on["price"] = price
		add_on["currency"] = currency

	return frappe.get_doc(
		{"doctype": "Attendee Ticket Add-on", "add_ons": add_ons, "attendee_name": attendee_name}
	).insert(ignore_permissions=True)


def get_booking_access_token(booking_name: str) -> str:
	"""HMAC of the booking name signed with the site encryption_key.

	Lets a guest (whose browser session stays "Guest") open their own booking
	confirmation without logging in, while keeping sequential booking names
	unguessable (no IDOR)."""
	key = get_encryption_key().encode()
	return hmac.new(key, booking_name.encode(), hashlib.sha256).hexdigest()


def verify_booking_access_token(booking_name: str, token: str | None) -> bool:
	return bool(token) and hmac.compare_digest(get_booking_access_token(booking_name), token)
