from uuid import uuid4

import frappe
from frappe import _

from buzz.api.maps.exceptions import CannotAddVenues, PlaceSearchFailed
from buzz.api.maps.services import GooglePlaces, place_search_enabled
from buzz.events.doctype.event_venue.map_link import read_map_link
from buzz.permissions import has_team_access

SAVED_VENUE_FIELDS = ["name", "venue_name", "address", "city", "has_multiple_locations"]
SAVED_VENUE_LIMIT = 50


def find_venues(team: str, query: str | None = None) -> dict:
	"""List a team's saved venues and, when Google Places is enabled, search Google Places too."""
	if not has_team_access(team, "read", frappe.session.user):
		frappe.throw(_("You do not have access to this team."), frappe.PermissionError)

	term = (query or "").strip()
	saved = saved_venues(team, term)
	google_enabled = place_search_enabled()
	predictions: list[dict] = []
	session_token: str | None = None
	google_failed = False

	if term and google_enabled and has_team_access(team, "create", frappe.session.user):
		session_token = str(uuid4())
		try:
			predictions = [prediction.__json__() for prediction in GooglePlaces().search(term, session_token)]
		except PlaceSearchFailed:
			google_failed = True
			session_token = None

	return {
		"saved_venues": saved,
		"google_places_enabled": google_enabled,
		"google_places": predictions,
		"session_token": session_token,
		"next_step": venue_next_step(term, google_enabled, google_failed, bool(predictions)),
	}


def saved_venues(team: str, term: str) -> list[dict]:
	or_filters = None
	if term:
		pattern = f"%{term}%"
		or_filters = [
			["venue_name", "like", pattern],
			["address", "like", pattern],
			["city", "like", pattern],
		]
	return frappe.get_all(
		"Event Venue",
		filters={"team": team},
		or_filters=or_filters,
		fields=SAVED_VENUE_FIELDS,
		order_by="venue_name asc",
		limit=SAVED_VENUE_LIMIT,
		ignore_permissions=True,
	)


def venue_next_step(term: str, google_enabled: bool, google_failed: bool, has_predictions: bool) -> str:
	if has_predictions:
		return (
			"Pass a name from saved_venues as venue to manage_event, or create one with "
			"manage_event(action='create_venue') or new_venue, using venue_name, place_id and "
			"session_token from google_places."
		)
	if not google_enabled or google_failed:
		return (
			"Google Places search is not available on this site. If the venue is not in saved_venues, "
			"ask the user for a Google Maps or OpenStreetMap link (or street address) and pass it as "
			"new_venue to manage_event."
		)
	if term:
		return (
			"No Google Places match found. Ask the user for a Google Maps or OpenStreetMap link "
			"(or street address) and pass it as new_venue to manage_event."
		)
	return (
		"Pass a name from saved_venues as venue to manage_event, or call find_venues with search "
		"to look up a new place."
	)


def create_venue(
	team: str,
	venue_name: str | None = None,
	place_id: str | None = None,
	session_token: str | None = None,
	map_link: str | None = None,
	address: str | None = None,
) -> dict:
	"""Create a team venue from a Google Place ID, a Google Maps / OpenStreetMap link, or an address."""
	if not has_team_access(team, "create", frappe.session.user):
		CannotAddVenues.throw()

	if place_id:
		venue_label = (venue_name or "").strip()
		if not venue_label:
			frappe.throw(_("Provide venue_name when creating a venue from place_id."))
		saved_name = GooglePlaces().save_as_venue(team, place_id, venue_label, session_token or str(uuid4()))
		return venue_summary(frappe.get_doc("Event Venue", saved_name))

	if not map_link and not address:
		if place_search_enabled():
			frappe.throw(
				_(
					"Pass a place_id from find_venues, a Google Maps or OpenStreetMap map_link, "
					"or a street address."
				)
			)
		frappe.throw(
			_(
				"Google Places search is not enabled on this site. Ask the user for a Google Maps "
				"or OpenStreetMap link, or a street address, and pass map_link or address."
			)
		)

	venue_label = (venue_name or "").strip() or (read_map_link(map_link).name if map_link else None)
	if not venue_label:
		frappe.throw(_("Provide a venue name."))

	doc = frappe.get_doc(
		{
			"doctype": "Event Venue",
			"team": team,
			"venue_name": venue_label,
			"map_link": map_link,
			"address": address,
		}
	).insert()
	return venue_summary(doc)


def venue_summary(doc) -> dict:
	return {
		"name": str(doc.name),
		"venue_name": doc.venue_name,
		"address": doc.address,
		"city": doc.city,
		"map_link": doc.map_link,
		"google_place_id": doc.google_place_id,
		"latitude": doc.latitude or None,
		"longitude": doc.longitude or None,
	}
