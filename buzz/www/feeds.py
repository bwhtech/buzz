import re
from datetime import UTC, datetime
from email.utils import format_datetime
from urllib.parse import urlencode, urlparse
from xml.etree.ElementTree import Element, SubElement, tostring

import frappe
from frappe import _
from frappe.utils import add_days, get_datetime, get_url, getdate
from frappe.website.page_renderers.base_renderer import BaseRenderer
from werkzeug.wrappers import Response

from buzz.api.discovery.services import EventSearch
from buzz.playground import listing_filters
from buzz.utils import escape_ics_text
from buzz.www.event.calendar_links import STAMP, CalendarLinks
from buzz.www.event.meta import EventMeta
from buzz.www.site_header import SiteHeader

FEED_LIMIT = 50
FEED_CACHE_TTL = 120
# RFC 5545 caps a line at 75 octets; a continuation line spends one on its leading space
LINE_OCTETS = 75
ATOM_NS = "http://www.w3.org/2005/Atom"
XML_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def feed_params() -> dict[str, str]:
	form = frappe.form_dict
	return {key: form[key] for key in ("city", "topic", "community") if form.get(key)}


def feed_events() -> list:
	"""Upcoming dated events, narrowed by the same ?city=, ?topic= and ?community= the discovery API takes."""
	search = EventSearch(**feed_params(), dated_only=True)
	return [frappe.get_cached_doc("Buzz Event", str(row.name)) for row in search.events[:FEED_LIMIT]]


def feed_title() -> str:
	return _("{0} Events").format(SiteHeader().brand()["name"])


def xml_safe(text: str | None) -> str:
	return XML_CONTROL_CHARS.sub("", text or "")


def rss() -> str:
	root = Element("rss", version="2.0", attrib={"xmlns:atom": ATOM_NS})
	channel = SubElement(root, "channel")
	query = urlencode(feed_params())
	self_url = get_url(f"/events.xml?{query}" if query else "/events.xml")
	add_text(channel, title=feed_title(), link=get_url("/events"), description=_("Upcoming events"))
	SubElement(channel, "atom:link", href=self_url, rel="self", type="application/rss+xml")
	for event in feed_events():
		url = get_url(f"/events/{event.route}")
		item = SubElement(channel, "item")
		add_text(item, title=event.title, link=url, guid=url, description=EventMeta(event, {}).description())
		published = get_datetime(event.creation).replace(tzinfo=UTC)
		add_text(item, pubDate=format_datetime(published))
	return '<?xml version="1.0" encoding="UTF-8"?>\n' + tostring(root, encoding="unicode")


def add_text(parent: Element, **children: str):
	for tag, text in children.items():
		SubElement(parent, tag).text = xml_safe(text)


def ics() -> str:
	lines = [
		"BEGIN:VCALENDAR",
		"VERSION:2.0",
		"PRODID:-//Buzz//Events//EN",
		"CALSCALE:GREGORIAN",
		"METHOD:PUBLISH",
		f"X-WR-CALNAME:{escape_ics_text(feed_title())}",
	]
	stamp = datetime.now(UTC).strftime(STAMP)
	for event in feed_events():
		lines += vevent(event, stamp)
	lines.append("END:VCALENDAR")
	return "".join(f"{fold(line)}\r\n" for line in lines)


def vevent(event, stamp: str) -> list[str]:
	links = CalendarLinks(event)
	description = "\n\n".join(part for part in (EventMeta(event, {}).description(), links.url) if part)
	if event.start_time:
		dates = [f"DTSTART:{links.start.strftime(STAMP)}", f"DTEND:{links.end.strftime(STAMP)}"]
	else:
		start = getdate(event.start_date)
		end = add_days(getdate(event.end_date or event.start_date), 1)
		dates = [f"DTSTART;VALUE=DATE:{start:%Y%m%d}", f"DTEND;VALUE=DATE:{end:%Y%m%d}"]
	return [
		"BEGIN:VEVENT",
		f"UID:{event.name}@{urlparse(get_url()).hostname}",
		f"DTSTAMP:{stamp}",
		*dates,
		f"SUMMARY:{escape_ics_text(event.title)}",
		f"DESCRIPTION:{escape_ics_text(description)}",
		*([f"LOCATION:{escape_ics_text(links.location)}"] if links.location else []),
		f"URL:{links.url}",
		"END:VEVENT",
	]


def fold(line: str) -> str:
	parts, current = [], ""
	for char in line:
		limit = LINE_OCTETS - (1 if parts else 0)
		if len((current + char).encode()) > limit:
			parts.append(current)
			current = ""
		current += char
	return "\r\n ".join([*parts, current])


FEEDS = {
	"events.xml": (rss, "application/rss+xml; charset=utf-8"),
	"events.ics": (ics, "text/calendar; charset=utf-8"),
}


class FeedPageRenderer(BaseRenderer):
	"""Serves /events.xml (RSS 2.0) and /events.ics (iCalendar) of upcoming events."""

	def can_render(self) -> bool:
		return self.path in FEEDS

	def render(self):
		build, content_type = FEEDS[self.path]
		if frappe.in_test or listing_filters():
			body = build()
		else:
			key = f"buzz:feed:{self.path}:{urlencode(feed_params())}"
			body = frappe.cache.get_value(key)
			if body is None:
				body = build()
				frappe.cache.set_value(key, body, expires_in_sec=FEED_CACHE_TTL)
		return Response(
			body,
			headers={"Content-Type": content_type, "Cache-Control": f"public, max-age={FEED_CACHE_TTL}"},
		)
