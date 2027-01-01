from pathlib import Path

import frappe
from werkzeug.wrappers import Response

from buzz.api.checkin.schemas import CheckinEvent, CheckinResponse
from buzz.api.checkin.services import CheckinService, checkin_events, ensure_can_check_in
from buzz.api.events.schemas import EventGuestsResponse
from buzz.api.events.services import GUESTS_PAGE_SIZE, event_guests


@frappe.whitelist()
def validate_ticket_for_checkin(ticket_id: str, zone: str | None = None) -> CheckinResponse:
	"""With no zone, the ticket-level checks only: the caller picks a zone from `zones`."""
	return CheckinService(ticket_id, zone).validate()


@frappe.whitelist(methods=["POST"])
def checkin_ticket(ticket_id: str, zone: str | None = None) -> CheckinResponse:
	return CheckinService(ticket_id, zone).checkin()


@frappe.whitelist(methods=["POST"])
def undo_checkin(ticket_id: str, zone: str | None = None) -> CheckinResponse:
	return CheckinService(ticket_id, zone).undo_checkin()


@frappe.whitelist()
def get_checkin_events() -> list[CheckinEvent]:
	return checkin_events()


@frappe.whitelist()
def get_checkin_guests(
	event: str,
	search: str | None = None,
	checked_in: str | None = None,
	start: int = 0,
	limit: int = GUESTS_PAGE_SIZE,
	zone: str | None = None,
) -> EventGuestsResponse:
	"""The guest list, for someone who can check its guests in."""
	ensure_can_check_in(event)
	return event_guests(event, search, start=start, limit=limit, checked_in=checked_in, zone=zone)


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET"], rate_limit=None)
def service_worker() -> Response:
	"""The check-in app's service worker. A worker controls only the paths under where it is
	served, so /assets cannot reach /b/check-in; this header lets it."""
	return Response(
		Path(frappe.get_app_path("buzz", "public", "checkin-sw.js")).read_text(),
		mimetype="text/javascript",
		headers={"Service-Worker-Allowed": "/b/check-in", "Cache-Control": "no-cache"},
	)
