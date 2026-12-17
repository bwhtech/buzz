import html
import re
from urllib.parse import urlencode, urlparse

import frappe

GOOGLE_MAPS_HOSTS = {"www.google.com", "maps.google.com"}
IFRAME_SOURCE = re.compile(r"""src\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
GOOGLE_PLACE_EMBED_URL = "https://www.google.com/maps/embed/v1/place"


def venue_map_url(venue) -> str | None:
	"""A Google Maps embed for the venue, when it has one."""
	if place_url := google_place_url(venue.google_place_id):
		return place_url
	if venue.type == "Embed Google Maps":
		return google_maps_url(venue.google_maps_embed_code)
	return None


def venue_map_center(venue) -> list[float] | None:
	"""The [longitude, latitude] the event page centres its own map on, when Google has none."""
	if venue.type == "Embed Google Maps" or not (venue.latitude and venue.longitude):
		return None
	return [venue.longitude, venue.latitude]


def google_maps_embed_api_key() -> str | None:
	settings = frappe.get_cached_doc("Buzz Settings")
	return (settings.google_maps_enabled and settings.google_maps_embed_api_key) or None


def google_place_url(place_id: str | None) -> str | None:
	key = google_maps_embed_api_key()
	if not (place_id and key):
		return None
	return f"{GOOGLE_PLACE_EMBED_URL}?{urlencode({'key': key, 'q': f'place_id:{place_id}'})}"


def google_maps_url(embed_code: str | None) -> str | None:
	# The embed code is raw markup; only a Google Maps embed URL survives, never the markup itself
	match = IFRAME_SOURCE.search(embed_code or "")
	url = html.unescape(match.group(1) if match else (embed_code or "").strip())
	parsed = urlparse(url)
	if (
		parsed.scheme == "https"
		and parsed.hostname in GOOGLE_MAPS_HOSTS
		and parsed.path.startswith("/maps/embed")
	):
		return url
	return None
