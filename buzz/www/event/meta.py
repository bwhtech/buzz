import textwrap
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import frappe
from frappe import _
from frappe.utils import get_system_timezone, get_time, get_url, getdate

from buzz.events.default_og_image import static_og_image
from buzz.html_lines import plain_text

DESCRIPTION_LENGTH = 160
IMAGE_FIELDS = ("meta_image", "og_image", "banner_image", "card_image")
SCHEMA = "https://schema.org/"
AVAILABILITY = {"sold-out": "SoldOut", "reserved": "LimitedAvailability"}


def event_time_zone(event) -> ZoneInfo:
	# time_zone is free text; a bad value must not take the page down
	try:
		return ZoneInfo(event.time_zone or get_system_timezone())
	except (ZoneInfoNotFoundError, ValueError):
		return ZoneInfo(get_system_timezone())


class EventMeta:
	"""Share and search metadata for an event page, built from the page context."""

	def __init__(self, event, context: dict):
		self.event = event
		self.context = context

	def as_dict(self) -> dict:
		return {
			"title": self.event.title,
			"description": self.description(),
			"url": self.url(),
			**self.image_meta(),
		}

	def url(self) -> str:
		return get_url(f"/events/{self.event.route}")

	def description(self) -> str:
		text = self.event.short_description or plain_text(self.event.about, " ")
		if not text:
			text = self.fallback_description()
		return textwrap.shorten(text, DESCRIPTION_LENGTH, placeholder="…") if text else ""

	def fallback_description(self) -> str:
		parts = [self.date_label(), self.place_label(), self.host_label()]
		return " · ".join(part for part in parts if part)

	def date_label(self) -> str | None:
		date_range = self.context.get("date_range") or {}
		if date_range.get("is_multi_day"):
			return date_range.get("date_range_with_weekdays")
		full_date = (self.context.get("event_date") or {}).get("full_date")
		return None if not full_date or full_date == _("Date to be announced") else full_date

	def place_label(self) -> str | None:
		return _("Online") if self.is_online() else (self.context.get("venue") or {}).get("name")

	def host_label(self) -> str | None:
		hosts = self.context.get("hosts")
		if not hosts:
			return None
		label = hosts[0].label
		return _("Hosted by {0}").format(label) if label else None

	def raw_image(self) -> str | None:
		# Crawlers get a 403 on private files, which drops the preview image silently
		urls = [self.event.get(field) for field in IMAGE_FIELDS]
		return next((url for url in urls if url and not url.startswith("/private/")), None)

	def image(self) -> str:
		public = self.raw_image()
		return get_url(public) if public else ""

	def image_size(self, public: str) -> tuple[int, int] | None:
		from buzz.events.og_image import HEIGHT, WIDTH

		return (WIDTH, HEIGHT) if public == self.event.og_image else None

	def image_meta(self) -> dict:
		if public := self.raw_image():
			return {
				"image": get_url(public),
				"image_size": self.image_size(public),
				"image_alt": self.event.title,
				"card": "summary_large_image",
			}
		return {"image": "", "image_size": None, "card": "summary"} | static_og_image(
			"event", "buzz", alt=self.event.title
		)

	def structured_data(self) -> dict | None:
		# Search engines reject an Event without a start date
		if not self.event.start_date:
			return None
		image = self.image()
		data = {
			"@context": SCHEMA.rstrip("/"),
			"@type": "Event",
			"name": self.event.title,
			"description": self.description(),
			"startDate": self.event_datetime(self.event.start_date, self.event.start_time),
			"endDate": self.end_datetime(),
			"eventStatus": f"{SCHEMA}EventScheduled",
			"eventAttendanceMode": self.attendance_mode(),
			"location": self.location(),
			"image": [image] if image else None,
			"organizer": self.organizer(),
			"performer": self.performers(),
			"sponsor": self.sponsors(),
			"offers": self.offers(),
			"keywords": self.keywords(),
			"url": self.url(),
		}
		return compact(data)

	def event_datetime(self, date, time) -> str | None:
		if not date:
			return None
		if not time:
			return getdate(date).isoformat()
		return datetime.combine(getdate(date), get_time(time), event_time_zone(self.event)).isoformat()

	def end_datetime(self) -> str | None:
		if not self.event.end_time:
			return None
		return self.event_datetime(self.event.end_date or self.event.start_date, self.event.end_time)

	def is_online(self) -> bool:
		return self.event.medium == "Online"

	def attendance_mode(self) -> str:
		mode = "Online" if self.is_online() else "Offline"
		return f"{SCHEMA}{mode}EventAttendanceMode"

	def location(self) -> dict | list[dict] | None:
		# The canonical page, never the join link
		if self.is_online():
			return {"@type": "VirtualLocation", "url": self.url()}
		venue = self.context["venue"]
		if not venue:
			return None
		places = [place(location) for location in venue["locations"] or [venue["place"]]]
		return places[0] if len(places) == 1 else places

	def organizer(self) -> dict | list[dict] | None:
		organizers = [organizer(host) for host in self.context["hosts"]]
		return organizers[0] if len(organizers) == 1 else organizers or None

	def performers(self) -> list[dict]:
		speakers = self.context.get("speakers") or []
		return [
			compact({"@type": "Person", "name": speaker["name"], "jobTitle": speaker.get("role")})
			for speaker in speakers
		]

	def sponsors(self) -> list[dict]:
		tiers = self.context.get("sponsor_tiers") or []
		return [
			compact({"@type": "Organization", "name": sponsor.company_name, "url": sponsor.website})
			for tier in tiers
			for sponsor in tier["sponsors"]
		]

	def keywords(self) -> str:
		names = [row.topic for row in self.event.get("topics") or []] + [self.event.get("category")]
		return ", ".join(name for name in names if name)

	def offers(self) -> dict | list[dict] | None:
		register_url = self.context["register_url"]
		if not register_url or self.context["registrations_closed"]:
			return None
		registration = self.context["registration"]
		state = registration["state"]
		offer = {
			"@type": "Offer",
			"url": get_url(register_url),
			"availability": f"{SCHEMA}{AVAILABILITY.get(state, 'InStock')}",
		}
		if self.event.external_registration_page:
			return offer
		currency = default_currency()
		if registration["ticket_types"]:
			return [
				offer | ticket_offer(ticket_type, currency) for ticket_type in registration["ticket_types"]
			]
		return (offer | {"price": 0, "priceCurrency": currency}) if state == "open" else offer


def compact(data: dict) -> dict:
	return {key: value for key, value in data.items() if value}


def default_currency() -> str:
	return frappe.db.get_default("currency") or "USD"


def organizer(host) -> dict:
	kind = "Person" if host.get("kind") == "person" else "Organization"
	return compact({"@type": kind, "name": host.label, "url": get_url(host.url) if host.get("url") else None})


def ticket_offer(ticket_type: dict, fallback_currency: str) -> dict:
	price = ticket_type["price"] or {}
	offer = {
		"name": ticket_type["title"],
		"price": price.get("price") or 0,
		"priceCurrency": price.get("currency") or fallback_currency,
	}
	return offer | ({"availability": f"{SCHEMA}SoldOut"} if ticket_type["waitlisted"] else {})


def place(location: dict) -> dict:
	name = location["venue_name"]
	address = compact(
		{
			"@type": "PostalAddress",
			"streetAddress": location.get("address"),
			"addressLocality": location.get("city"),
			"addressCountry": location.get("country"),
		}
	)
	data = {"@type": "Place", "name": name, "address": address if len(address) > 1 else name}
	if location.get("latitude") and location.get("longitude"):
		data["geo"] = {
			"@type": "GeoCoordinates",
			"latitude": location["latitude"],
			"longitude": location["longitude"],
		}
	return data
