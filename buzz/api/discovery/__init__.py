import frappe
from frappe.rate_limiter import rate_limit
from frappe.utils import getdate

from buzz.api.discovery.services import EventSearch, PublicEvent, public_cities, public_communities

REQUESTS_PER_MINUTE = 60


def parse_date(value: str | None) -> str | None:
	if not value:
		return None
	try:
		return str(getdate(value))
	except (TypeError, ValueError) as exc:
		frappe.throw(f"Invalid date: {value}", frappe.ValidationError)
		raise exc


# Read-only public listings for AI agents and other sites; nothing here leaves the public pages.
# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=REQUESTS_PER_MINUTE, seconds=60)
def search_events(
	city: str | None = None,
	topic: str | None = None,
	community: str | None = None,
	query: str | None = None,
	medium: str | None = None,
	free_only: int = 0,
	date_from: str | None = None,
	date_to: str | None = None,
	limit: int = 20,
	offset: int = 0,
) -> dict:
	search = EventSearch(
		city=city,
		topic=topic,
		community=community,
		query=query,
		medium=medium,
		free_only=bool(free_only),
		date_from=parse_date(date_from),
		date_to=parse_date(date_to),
	)
	return search.page(limit, offset)


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=REQUESTS_PER_MINUTE, seconds=60)
def get_event(route: str) -> dict:
	return PublicEvent.for_route(route).details()


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=REQUESTS_PER_MINUTE, seconds=60)
def list_cities() -> list[dict]:
	return public_cities()


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=REQUESTS_PER_MINUTE, seconds=60)
def list_communities(query: str | None = None, limit: int = 20) -> list[dict]:
	return public_communities(query, limit)
