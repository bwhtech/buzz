import frappe
from frappe.rate_limiter import rate_limit

from buzz.api.booking import coupons, details, downloads, event_data, guests
from buzz.api.booking.holds import TicketHoldService
from buzz.api.booking.schemas import (
	BookingConfirmationResponse,
	BookingDetailsResponse,
	BookingRequest,
	BookingSummary,
	DiscountQuote,
	DiscountQuoteRequest,
	EventBookingDataResponse,
	FreeBookingResponse,
	OfflineBookingResponse,
	PaymentLinkResponse,
	RequestResponse,
	TicketHoldResponse,
)
from buzz.api.booking.services import BookingService
from buzz.ticketing.doctype.ticket_hold import ticket_hold


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=3600)
@guests.normalize_identifier_for_limiter
@rate_limit(key="identifier", limit=5, seconds=3600)
def send_guest_booking_otp(event: int, identifier: str) -> dict | None:
	return guests.send_booking_otp(event, identifier)


@frappe.whitelist(allow_guest=True, methods=["GET"], rate_limit=None)  # nosemgrep: guest-whitelisted-method
def get_event_booking_data(
	event_route: str, hold_token: str | None = None, access_code: str | None = None
) -> EventBookingDataResponse:
	if access_code:
		return build_data_for_access_code(event_route, hold_token, access_code)
	return event_data.build_event_booking_data(event_route, hold_token)


@rate_limit(limit=30, seconds=60)
def build_data_for_access_code(
	event_route: str, hold_token: str | None, access_code: str
) -> EventBookingDataResponse:
	return event_data.build_event_booking_data(event_route, hold_token, access_code)


def process_booking_rate_limit() -> int:
	return 20 if frappe.session.user == "Guest" else 60


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=process_booking_rate_limit, seconds=600)
def process_booking(
	booking: BookingRequest,
) -> FreeBookingResponse | OfflineBookingResponse | PaymentLinkResponse | RequestResponse:
	return BookingService(booking).process()


def hold_tickets_rate_limit() -> int:
	return 60 if frappe.session.user == "Guest" else 300


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=hold_tickets_rate_limit, seconds=600)
def hold_tickets(
	event: int, quantities: dict, hold_token: str | None = None, access_code: str | None = None
) -> TicketHoldResponse:
	return TicketHoldService(event, quantities, hold_token, access_code).hold()


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=hold_tickets_rate_limit, seconds=600)
def release_hold(hold_token: str) -> None:
	ticket_hold.release_hold(hold_token)


# These four count per IP and booking, so guests who share a venue's IP do not use up each other's quota.
@frappe.whitelist(allow_guest=True, methods=["GET"])  # nosemgrep: guest-whitelisted-method
@rate_limit(key="booking_id", limit=30, seconds=60)
def get_booking_confirmation(booking_id: str, token: str | None = None) -> BookingConfirmationResponse:
	return details.build_booking_confirmation(booking_id, token)


@frappe.whitelist(allow_guest=True, methods=["GET"])  # nosemgrep: guest-whitelisted-method
@rate_limit(key="booking_id", limit=30, seconds=60)
def get_calendar_invite(booking_id: str, token: str | None = None) -> None:
	downloads.calendar_invite(booking_id, token)


@frappe.whitelist(allow_guest=True, methods=["GET"])  # nosemgrep: guest-whitelisted-method
@rate_limit(key="booking_id", limit=30, seconds=60)
def download_tickets(booking_id: str, token: str | None = None) -> None:
	downloads.tickets_pdf(booking_id, token)


@frappe.whitelist(allow_guest=True, methods=["GET"])  # nosemgrep: guest-whitelisted-method
@rate_limit(key="booking_id", limit=30, seconds=60)
def download_invoice(booking_id: str, token: str | None = None) -> None:
	downloads.invoice_pdf(booking_id, token)


@frappe.whitelist()
def get_booking_details(booking_id: str) -> BookingDetailsResponse:
	return details.build_booking_details(booking_id)


@frappe.whitelist()
def get_booking_summary(booking_id: str) -> BookingSummary:
	"""One booking as a receipt, for anyone allowed to read it."""
	return details.build_booking_summary(booking_id)


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=60)
def get_discount(quote: DiscountQuoteRequest) -> DiscountQuote:
	return coupons.quote_discount(quote)
