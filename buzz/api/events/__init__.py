import frappe
from frappe import _

from buzz.api.events import check_in_summary, check_ins, co_hosts, coupons, services, taxes, zoom
from buzz.api.events import ticket_types as ticket_types_service
from buzz.api.events.schemas import (
	CheckInSummary,
	CoHostCandidate,
	CoHostedEvent,
	CreatedEvent,
	EventCheckIns,
	EventCoupons,
	EventDetail,
	EventGuestsResponse,
	EventHostRef,
	EventTicketTypes,
	MyEventFilters,
	MyEventsResponse,
	NewEvent,
	RegistrationState,
	RegistrationTrend,
	RouteAvailability,
	VerificationMethods,
)


@frappe.whitelist()
def get_my_events(filters: dict | str | None = None) -> MyEventsResponse:
	"""Events hosted by the session user's teams, plus events they hold a ticket to.

	`filters` arrives as JSON rather than a model: a nested object cannot ride on a GET
	query string, and frappe validates a model-annotated argument with validate_python,
	which does not parse JSON. Same shape as submit_custom_form's `data`.
	"""
	return services.my_events(MyEventFilters.model_validate(frappe.parse_json(filters or {})))


@frappe.whitelist()
def get_event(event: str) -> EventDetail:
	"""One event for the manage page, for someone who can edit it."""
	return services.event_detail(event)


@frappe.whitelist()
def get_event_guests(
	event: str,
	search: str | None = None,
	filters: str | None = None,
	order: str = "desc",
	start: int = 0,
	limit: int = services.GUESTS_PAGE_SIZE,
	zone: str | None = None,
	name: str | None = None,
) -> EventGuestsResponse:
	"""One page of the people holding a submitted ticket to an event, with their add-ons.

	`filters` is a JSON list of `[field, operator, value]`, the string the dashboard keeps in its URL.
	`name` narrows the page to that one ticket, for opening it from a link.
	"""
	return services.event_guests(event, search, filters, order, start, limit, zone=zone, name=name)


@frappe.whitelist()
def get_event_check_ins(
	event: str,
	start: int = 0,
	limit: int = check_ins.CHECK_INS_PAGE_SIZE,
	filters: str | None = None,
	date: str | None = None,
	search: str | None = None,
) -> EventCheckIns:
	"""One page of an event's scans, newest first, narrowed to a day or a guest.

	`filters` is a JSON list of `[field, operator, value]` on ticket_type, zone or checked_in_by.
	"""
	return check_ins.CheckInList(event).page(start, limit, filters, date, search)


@frappe.whitelist()
def get_event_check_in_summary(event: str, date: str | None = None) -> CheckInSummary:
	"""Guests checked in at each enabled zone on `date`, or over the event's days, with each day's count."""
	return check_in_summary.CheckInSummaryBuilder(event, date).build()


@frappe.whitelist(methods=["POST"])
def set_registration_state(event: str, closed: bool) -> RegistrationState:
	"""Open or close an event's registrations, answering with the state that results."""
	return services.set_registration_state(event, closed)


@frappe.whitelist(methods=["POST"])
def archive_event(event: str) -> None:
	"""Take an event and the forms it serves off the public site."""
	services.archive_event(event)


@frappe.whitelist()
def get_verification_methods() -> VerificationMethods:
	"""Which guest verification methods this site can deliver, for the settings dialog."""
	return services.verification_methods()


@frappe.whitelist()
def get_event_registration_trend(event: str, days: int = services.TREND_DAYS) -> RegistrationTrend:
	"""Registrations per day for an event, for the card above its guest list."""
	return services.registration_trend(event, days)


@frappe.whitelist()
def check_event_route(route: str, event: str | None = None) -> RouteAvailability:
	"""Whether an event can take this route. `event` is the one being edited, if any."""
	return services.route_availability(route, event)


@frappe.whitelist(methods=["POST"])
def create_event(event: NewEvent) -> CreatedEvent:
	return services.create_event(event)


@frappe.whitelist(methods=["POST"])
def convert_to_zoom_meeting(event: str) -> None:
	zoom.convert_to_zoom_meeting(event)


@frappe.whitelist(methods=["POST"])
def add_co_host(
	event: str,
	host_name: str,
	logo: str | None = None,
	by_line: str | None = None,
	about: str | None = None,
) -> EventHostRef:
	"""Add an organisation that has no team here as a co-host of the event."""
	return services.create_co_host(event, host_name, logo, by_line, about)


@frappe.whitelist(methods=["POST"])
def remove_co_host(
	event: str, host: str | None = None, team: str | None = None, email: str | None = None
) -> None:
	"""Drop a co-host: a manual one by `host`, a linked team by `team`, an invitation by `email`."""
	if team or email:
		co_hosts.remove_linked_co_host(event, team, email)
	elif host:
		services.remove_co_host(event, host)
	else:
		frappe.throw(_("Pick the co-host to remove."))


@frappe.whitelist(methods=["GET"])
def search_co_host_candidates(event: str, txt: str = "") -> list[CoHostCandidate]:
	return co_hosts.search_candidates(event, txt)


@frappe.whitelist(methods=["POST"])
def add_team_co_host(event: str, team: str, sections: dict | None = None) -> EventHostRef:
	"""Link a team, or a person's personal team, as a co-host of the event."""
	return co_hosts.add_team_co_host(event, team, sections)


@frappe.whitelist(methods=["POST"])
def respond_to_co_host_request(event: str, team: str, accept: bool) -> None:
	co_hosts.respond_to_request(event, team, accept)


@frappe.whitelist(methods=["GET"])
def get_co_hosting(team: str) -> list[CoHostedEvent]:
	return co_hosts.co_hosting(team)


@frappe.whitelist(methods=["POST"])
def update_co_host_access(event: str, team: str, sections: dict) -> None:
	"""Section -> "", View or Edit for every member of a linked co-host, capped by their role."""
	co_hosts.update_access(event, team, sections)


@frappe.whitelist(methods=["GET"])
def get_event_ticket_types(event: str) -> EventTicketTypes:
	return ticket_types_service.event_ticket_types(event)


@frappe.whitelist(methods=["POST"])
def set_ticket_type_access(ticket_type: str, requires_approval: bool, enable_waitlist: bool) -> None:
	"""Approval and waitlist as the ticket type should have them, whatever the event decides."""
	ticket_types_service.TicketTypeAccess(ticket_type).update(requires_approval, enable_waitlist)


@frappe.whitelist()
def get_event_coupons(event: str) -> EventCoupons:
	return coupons.event_coupons(event)


@frappe.whitelist(methods=["POST"])
def update_tax_settings(
	event: str, apply_tax: bool, tax_inclusive: bool, tax_label: str, tax_percentage: float
) -> None:
	"""Charging tax needs the team's tax details on file; turning it off never does."""
	taxes.update_tax_settings(event, apply_tax, tax_inclusive, tax_label, tax_percentage)


@frappe.whitelist(methods=["POST"])
def update_team_tax_details(event: str, legal_name: str, tax_id: str, billing_address: str) -> None:
	"""Set the tax details of the team the event belongs to. Owner/Admin only."""
	taxes.update_team_tax_details(event, legal_name, tax_id, billing_address)
