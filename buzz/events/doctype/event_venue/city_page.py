from collections import Counter
from functools import cached_property
from statistics import median

import frappe
from frappe import _
from frappe.utils import get_datetime_in_timezone, get_system_timezone, get_url
from frappe.utils.caching import redis_cache
from frappe.website.page_renderers.base_template_page import BaseTemplatePage
from frappe.website.page_renderers.document_page import DocumentPage
from frappe.website.page_renderers.template_page import TemplatePage
from frappe.website.utils import cleanup_page_name

from buzz.events.doctype.buzz_team.team_map import TeamMap
from buzz.events.doctype.buzz_team.team_page import EventTimeline, group_by_day
from buzz.www.event.date_range import format_time
from buzz.www.event.meta import event_time_zone
from buzz.www.site_header import apply_site_context
from buzz.www.structured_data import collection_page

TEMPLATE = "buzz/events/doctype/event_venue/templates/city_page.html"


@redis_cache(ttl=600)
def city_routes() -> dict[str, str]:
	"""Every city a venue names, by its page route."""
	cities = frappe.get_all("Event Venue", filters={"city": ["is", "set"]}, pluck="city", distinct=True)
	return {cleanup_page_name(city): city for city in cities}


def city_for_route(path: str) -> str | None:
	"""The city a single-segment path names, unless a page or document already lives there."""
	city = None if "/" in path else city_routes().get(path)
	if not city:
		return None
	if TemplatePage(path).can_render() or DocumentPage(path).can_render():
		return None
	return city


class CityPageRenderer(BaseTemplatePage):
	"""Serves /<city>: a page_renderer, so cities need no route rule or document of their own."""

	def can_render(self) -> bool:
		self.city = city_for_route(self.path)
		return bool(self.city)

	def render(self):
		self.init_context()
		apply_site_context(self.context)
		self.context.update(CityPage(self.city).as_context())
		# The page layout versions its stylesheet URLs with it, as TemplatePage sets it for www pages
		self.context.build_version = frappe.utils.get_build_version()
		self.post_process_context()
		html = frappe.get_template(TEMPLATE).render(self.context)
		return self.build_response(self.add_csrf_token(html))


class CityPage(EventTimeline):
	"""Upcoming events at venues in one city."""

	def __init__(self, city: str):
		self.city = city

	@cached_property
	def venues(self) -> list[frappe._dict]:
		return frappe.get_all(
			"Event Venue", filters={"city": self.city}, fields=["name", "latitude", "longitude"]
		)

	def event_filters(self) -> dict:
		# An event without a venue stores "", so a city with no venues matches no event at all
		if not self.venues:
			return {"name": ["in", [""]]}
		return {"venue": ["in", [venue.name for venue in self.venues]]}

	def as_context(self) -> dict:
		upcoming = [self.card(event) | self.end(event) for event in self.upcoming_events]
		past = [self.card(event) | self.end(event) for event in self.past_events]
		one_liner = _("Meetups, talks and workshops across {0}, from communities that host on Buzz.").format(
			self.city
		)
		meta = self.meta(one_liner)
		return {
			"title": self.city,
			"one_liner": one_liner,
			"time_zone": self.time_zone,
			"local_time": get_datetime_in_timezone(self.time_zone).strftime("%H:%M"),
			"center": self.center(),
			"upcoming_days": group_by_day(upcoming),
			"past_days": group_by_day(past),
			"meta": meta,
			"structured_data": collection_page(meta["title"], meta, upcoming),
			"no_cache": 1,
			**TeamMap(upcoming, []).as_context(),
		}

	@cached_property
	def time_zone(self) -> str:
		"""The zone most of the city's events run in; the server's when none names a valid one."""
		zones = Counter(
			event_time_zone(event).key for event in self.upcoming_events + self.past_events if event.time_zone
		)
		return zones.most_common(1)[0][0] if zones else get_system_timezone()

	def meta(self, description: str) -> dict:
		from buzz.events.city_og_image import city_og_image_meta

		return {
			"url": get_url(f"/{cleanup_page_name(self.city)}"),
			"title": _("Events in {0}").format(self.city),
			"description": description,
			**({} if self.upcoming_events or self.past_events else {"robots": "noindex, follow"}),
			**city_og_image_meta(self.city),
		}

	def end(self, event) -> dict:
		return {
			"end_date": str(event.end_date or event.start_date),
			"end_time": format_time(event.end_time) if event.end_time else None,
		}

	def center(self) -> list[float] | None:
		"""Median of the venue coordinates, as MapLibre's longitude, latitude; robust to one far venue."""
		located = [venue for venue in self.venues if venue.latitude and venue.longitude]
		if not located:
			return None
		return [median(venue.longitude for venue in located), median(venue.latitude for venue in located)]
