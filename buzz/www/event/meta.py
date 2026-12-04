import textwrap
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from frappe import _
from frappe.utils import get_system_timezone, get_time, get_url, getdate

from buzz.events.default_og_image import static_og_image
from buzz.html_lines import plain_text

DESCRIPTION_LENGTH = 160
IMAGE_FIELDS = ("meta_image", "og_image", "banner_image", "card_image")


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
		label = hosts[0].get("label") if isinstance(hosts[0], dict) else hosts[0].label
		return _("Hosted by {0}").format(label) if label else None

	def raw_image(self) -> str | None:
		# Crawlers get a 403 on private files, which drops the preview image silently
		urls = [self.event.get(field) for field in IMAGE_FIELDS]
		return next((url for url in urls if url and not url.startswith("/private/")), None)

	def image(self) -> str:
		public = self.raw_image()
		return get_url(public) if public else ""

	def image_size(self, public: str) -> tuple[int, int] | None:
		from buzz.events.og_image import HEIGHT, WIDTH, uploaded_image

		if public == self.event.og_image:
			return (WIDTH, HEIGHT)
		uploaded = uploaded_image(public)
		return uploaded.size if uploaded else None

	def image_meta(self) -> dict:
		if public := self.raw_image():
			return {
				"image": get_url(public),
				"image_size": self.image_size(public),
				"image_alt": self.event.title,
				"card": "summary_large_image",
			}
		fallback = static_og_image("event", "buzz")
		image = fallback.get("image", "")
		return {
			"image": image,
			"image_size": fallback.get("image_size"),
			"image_alt": self.event.title if image else "",
			"card": fallback.get("card", "summary"),
		}

	def structured_data(self) -> dict | None:
		# Search engines reject an Event without a start date
		if not self.event.start_date:
			return None
		image = self.image()
		data = {
			"@context": "https://schema.org",
			"@type": "Event",
			"name": self.event.title,
			"description": self.description(),
			"startDate": self.event_datetime(self.event.start_date, self.event.start_time),
			"endDate": self.end_datetime(),
			"eventAttendanceMode": self.attendance_mode(),
			"location": self.location(),
			"image": [image] if image else None,
			"organizer": self.organizer(),
			"offers": self.offers(),
			"url": self.url(),
		}
		return {key: value for key, value in data.items() if value}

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
		return f"https://schema.org/{mode}EventAttendanceMode"

	def location(self) -> dict | list[dict] | None:
		# The canonical page, never the join link
		if self.is_online():
			return {"@type": "VirtualLocation", "url": self.url()}
		venue = self.context["venue"]
		if not venue:
			return None
		if venue["locations"]:
			return [place(location["venue_name"], location["address"]) for location in venue["locations"]]
		return place(venue["name"], venue["address"])

	def organizer(self) -> dict | None:
		hosts = self.context["hosts"]
		return {"@type": "Organization", "name": hosts[0].label, "url": get_url()} if hosts else None

	def offers(self) -> dict | None:
		register_url = self.context["register_url"]
		if not register_url or self.context["registrations_closed"]:
			return None
		return {"@type": "Offer", "url": get_url(register_url), "availability": "https://schema.org/InStock"}


def place(name: str, address: str | None) -> dict:
	return {"@type": "Place", "name": name, "address": address or name}
