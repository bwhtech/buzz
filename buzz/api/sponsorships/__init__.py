import frappe
from frappe.rate_limiter import rate_limit

from buzz.api.forms.schemas import CustomFormResponse
from buzz.api.sponsorships.enquiries import (
	ENQUIRIES_PAGE_SIZE,
	enquiry_detail,
	event_enquiries,
	set_enquiry_status,
)
from buzz.api.sponsorships.forms import SponsorFormService
from buzz.api.sponsorships.manage import event_sponsorships
from buzz.api.sponsorships.schemas import (
	EnquiryDetail,
	EventEnquiriesResponse,
	EventSponsorshipsResponse,
	EventSponsorsResponse,
	SponsorshipListItem,
)
from buzz.api.sponsorships.services import SponsorshipService, list_user_enquiries
from buzz.api.sponsorships.sponsors import event_sponsors


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET"], rate_limit=None)
def get_enquiry_form(event_route: str, form_route: str = "enquire-sponsorship") -> CustomFormResponse:
	return SponsorFormService(event_route, form_route).form_data()


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=3600)
def submit_enquiry_form(
	event_route: str,
	data: dict | str,
	form_route: str = "enquire-sponsorship",
	custom_fields_data: dict | str | None = None,
) -> str:
	return SponsorFormService(event_route, form_route).submit(data, custom_fields_data)


@frappe.whitelist()
def get_user_sponsorship_inquiries() -> list[SponsorshipListItem]:
	return list_user_enquiries()


@frappe.whitelist()
def create_sponsorship_payment_link(
	enquiry_id: str, tier_id: str, payment_gateway: str | None = None, currency: str | None = None
) -> str:
	return SponsorshipService(enquiry_id).payment_link(tier_id, payment_gateway, currency)


@frappe.whitelist()
def withdraw_sponsorship_enquiry(enquiry_id: str) -> None:
	SponsorshipService(enquiry_id).withdraw()


@frappe.whitelist(methods=["POST"])
def update_sponsorship_logo(enquiry_id: str, company_logo: str) -> None:
	SponsorshipService(enquiry_id).change_logo(company_logo)


@frappe.whitelist(methods=["GET"])
def get_event_sponsorships(event: str) -> EventSponsorshipsResponse:
	return event_sponsorships(event)


@frappe.whitelist(methods=["GET"])
def get_event_sponsors(
	event: str, search: str | None = None, filters: str | None = None, order: str = "desc"
) -> EventSponsorsResponse:
	"""`filters` is a JSON list of `[field, operator, value]`, the string the dashboard keeps in its URL."""
	return event_sponsors(event, search, filters, order)


@frappe.whitelist(methods=["GET"])
def get_event_sponsorship_enquiries(
	event: str,
	search: str | None = None,
	filters: str | None = None,
	order: str = "desc",
	start: int = 0,
	limit: int = ENQUIRIES_PAGE_SIZE,
) -> EventEnquiriesResponse:
	"""`filters` is a JSON list of `[field, operator, value]`, the string the dashboard keeps in its URL."""
	return event_enquiries(event, search, filters, order, start, limit)


@frappe.whitelist(methods=["GET"])
def get_event_sponsorship_enquiry(enquiry: str) -> EnquiryDetail:
	return enquiry_detail(enquiry)


@frappe.whitelist(methods=["POST"])
def update_enquiry_status(enquiry: str, status: str) -> str:
	return set_enquiry_status(enquiry, status)
