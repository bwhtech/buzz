from datetime import date, datetime, timedelta
from typing import Any

from pydantic import Field

from buzz.api.schemas import APIRequest, APIResponse
from buzz.events.doctype.event_venue.details import VenueDetails

# One network can hold this many tickets at a time, so a script can't hold a whole event.
MAX_TICKETS_PER_IP = 20


class BookingRequest(APIRequest):
	# attendees and custom fields carry event-defined dynamic keys; validated against meta downstream.
	attendees: list[dict]
	event: str
	coupon_code: str | None = None
	currency: str | None = None
	booking_custom_fields: dict | None = None
	payment_gateway: str | None = None
	utm_parameters: list[dict] | None = None
	guest_email: str | None = None
	guest_full_name: str | None = None
	otp: str | None = None
	guest_phone: str | None = None
	payment_proof: str | None = None
	is_offline: bool = False
	offline_payment_method: str | None = None
	buyer_name: str | None = None
	buyer_email: str | None = None
	buyer_phone: str | None = None
	invoice_requested: bool = False
	tax_id: str | None = None
	business_name: str | None = None
	billing_address: str | None = None
	billing_state: str | None = None
	hold_token: str | None = None


class TicketHoldResponse(APIResponse):
	hold_token: str
	# None when nothing is held: no tickets asked for, or none of them has a limit.
	expires_in_seconds: int | None
	# Tickets this hold can still have, by ticket type. Ticket types without a limit are left out.
	remaining: dict[str, int]
	# Ticket types the picked quantity can't get, so the booking joins their waitlist.
	waitlisted: list[str]


class FreeBookingResponse(APIResponse):
	booking_name: str
	redirect_to: str


class RequestResponse(APIResponse):
	booking_name: str
	redirect_to: str
	request_status: str


class OfflineBookingResponse(APIResponse):
	booking_name: str
	offline_payment: bool


class PaymentLinkResponse(APIResponse):
	payment_link: str


class TaxSettings(APIResponse):
	apply_tax: int
	tax_inclusive: int
	tax_label: str
	tax_percentage: float


class AccessCodeStatus(APIResponse):
	"""`error` is one generic message for every failure, so codes cannot be probed."""

	code: str | None = None
	error: str | None = None


class OpenRequest(APIResponse):
	name: str
	status: str


class EventBookingDataResponse(APIResponse):
	# event_details and the list fields carry documents or meta-defined rows; typing
	# them would reshape the payload.
	registrations_closed: bool
	event_details: Any
	available_ticket_types: list
	ticket_categories: list
	available_add_ons: list
	tax_settings: TaxSettings
	custom_fields: list
	# Core field rows (fieldname, label, width, enabled) per registration form, keyed like logic_rules.
	core_fields: dict[str, list]
	# The organiser's title and message for a finished booking, both optional.
	success: dict
	# Show, hide and require rules per registration form, keyed like custom_fields' applied_to.
	logic_rules: dict
	payment_gateways: list[str]
	offline_payment_enabled: bool
	offline_methods: list
	access_code: AccessCodeStatus
	# The signed-in user's undecided request for this event, if any.
	open_request: OpenRequest | None


class ConfirmationEvent(APIResponse):
	title: str | None
	route: str | None
	start_date: date | None
	end_date: date | None
	start_time: timedelta | None
	end_time: timedelta | None
	short_description: str | None
	free_event: int | None


class ConfirmationBooking(APIResponse):
	name: str
	total_amount: float | None
	net_amount: float | None
	currency: str | None
	payment_status: str | None
	status: str | None
	tax_amount: float | None
	tax_label: str | None
	tax_percentage: float | None
	discount_amount: float | None
	coupon_code: str | None
	payment_method: str | None
	booked_on: datetime
	invoice_available: bool = False


class ConfirmationTicket(APIResponse):
	name: str
	attendee_name: str | None
	attendee_email: str | None
	ticket_type: str | None
	qr_code: str | None


class BookingConfirmationResponse(APIResponse):
	event: ConfirmationEvent
	venue: VenueDetails | None
	booking: ConfirmationBooking
	tickets: list[ConfirmationTicket]
	# The organiser's title and message for a finished booking, both optional.
	success: dict


class BookingDetailsResponse(APIResponse):
	# doc, event and the ticket rows are documents or aliased query rows;
	# they pass through untyped to keep the wire shape.
	doc: Any
	tickets: list
	event: Any
	venue: VenueDetails | None
	can_transfer_ticket: bool
	can_change_add_ons: bool
	can_request_cancellation: bool
	cancellation_request: Any
	cancellation_requested_tickets: list[str]
	cancelled_tickets: list[str]
	invoice_available: bool


class DiscountQuoteRequest(APIRequest):
	event: str
	currency: str
	ticket_types: list[str]
	# The add-ons picked with each ticket, in the order of `ticket_types`.
	add_ons: list[list[str]] = Field(default_factory=list)
	coupon_code: str | None = None
	buyer_email: str | None = None


class DiscountQuote(APIResponse):
	"""`coupon_code` is the typed code when a promo applied; `offer_name` names the automatic offer."""

	discount_amount: float
	coupon_code: str | None
	error: str | None
	offer_name: str | None = None


class BookingLine(APIResponse):
	"""One ticket type on a booking. Its add-ons hang off it and never nest further."""

	label: str
	quantity: int
	# Attendee amounts only — every add-on carries its own.
	amount: float
	add_ons: list["BookingLine"] = Field(default_factory=list)


class BookingSummary(APIResponse):
	"""A booking as a receipt: who booked it, what was bought and what it cost.

	No ticket, attendee or QR field travels — the card draws none of them. `booked_by` does
	travel, because a ticket holder may read a receipt somebody else paid for.
	"""

	name: str
	booked_by: str | None
	status: str
	payment_status: str
	payment_method: str | None
	is_offline: bool
	currency: str
	booked_on: datetime
	lines: list[BookingLine]
	net_amount: float
	discount_amount: float
	coupon_code: str | None
	tax_amount: float
	tax_label: str | None
	tax_percentage: float
	total_amount: float


class RequestAttendee(APIResponse):
	full_name: str
	email: str | None
	ticket_type: str


class RequestAnswer(APIResponse):
	label: str | None
	value: str | None


class RegistrationRequestRow(APIResponse):
	name: str
	status: str
	request_type: str | None
	docstatus: int
	# Waitlist rank within its ticket type, counting waiting entries only.
	position: int | None
	# When the payment offer lapses; None on a Payment Pending row means it has.
	offer_expires_at: datetime | None
	buyer_name: str | None
	buyer_email: str | None
	total_amount: float
	currency: str | None
	requested_at: datetime
	attendees: list[RequestAttendee]
	answers: list[RequestAnswer]


class RequestCounts(APIResponse):
	pending: int
	waiting: int
	# Unsold seats on ticket types that have people waiting, by ticket type title.
	seats_free: dict[str, int]


class InviteRequest(APIRequest):
	email: str
	ticket_type: str
	first_name: str | None = None
	last_name: str | None = None


class InviteOutcome(APIResponse):
	email: str
	# "invited", "added", or why the row was skipped.
	status: str
	booking: str | None = None


class InviteDetails(APIResponse):
	event_title: str
	start_date: date | None
	start_time: timedelta | None
	venue: str | None
	ticket_type: str
	status: str
	first_name: str | None
	last_name: str | None


class InviteSheetRow(APIResponse):
	first_name: str
	last_name: str
	email: str
	# The tier as written in the sheet; the dialog maps it onto the event's ticket types.
	tier: str


class MyBooking(APIResponse):
	name: str
	event: str
	event_title: str | None = None
	event_start_date: date | None = None
	status: str | None = None
	payment_status: str | None = None
	# 0 while being paid for, 1 confirmed, 2 cancelled.
	docstatus: int
	booked_at: datetime


class MyBookingsPage(APIResponse):
	bookings: list[MyBooking]
	has_next_page: bool
