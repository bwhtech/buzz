from collections import Counter
from datetime import date
from functools import cached_property

import frappe
from frappe import _
from frappe.query_builder.functions import Count
from frappe.utils import add_days, format_date, get_url, getdate, today
from frappe.utils.caching import redis_cache

from buzz.events.default_og_image import static_og_image
from buzz.events.doctype.buzz_team.team_page import EVENT_FIELDS, EventTimeline, external_event
from buzz.events.doctype.community_event_request.community_event_request import EXTERNAL_FIELDS
from buzz.events.doctype.event_venue.city_page import city_routes
from buzz.www.communities import TEAM_FIELDS, community_cards, public_team_filters
from buzz.www.event.date_range import EventDateRange, format_time, format_time_range
from buzz.www.events import (
	TIME_FIELDS,
	enabled_topics,
	exclude_ended_events,
	hosting_banner_visible,
	icon_url,
	listed_communities,
	topic_page_url,
	upcoming_filters,
)
from buzz.www.site_header import apply_site_context
from buzz.www.structured_data import website

no_cache = 1
sitemap = 1
FEATURED_LIMIT = 4
POPULAR_LIMIT = 8
COMMUNITY_LIMIT = 6


def get_context(context):
	apply_site_context(context)
	context.update(DiscoverPage().as_context())
	context.structured_data = website(context.brand)
	context.show_hosting_banner = hosting_banner_visible(context.is_guest)


def card_dates(event) -> dict:
	"""A card's date line: the day with start and end times, or the first and last day across days."""
	if not event.start_date:
		return {"date_label": _("Date to be announced"), "until_label": ""}
	dates = EventDateRange(event)
	if dates.is_multi_day:
		return {
			"date_label": dates.date_range_with_weekdays(),
			"until_label": _("until {0}").format(format_date(dates.end_date, "EEE d MMM")),
		}
	day = format_date(getdate(event.start_date), "EEE d MMM")
	times = format_time_range(event.start_time, event.end_time)
	return {
		"date_label": f"{day} · {times}" if times else day,
		"until_label": _("until {0}").format(format_time(event.end_time)) if event.end_time else "",
	}


def tickets_sold(events: list[str]) -> dict[str, int]:
	"""Submitted tickets per event, counted apart from the event query so it stays one indexed scan."""
	ticket = frappe.qb.DocType("Event Ticket")
	rows = (
		frappe.qb.from_(ticket)
		.select(ticket.event, Count(ticket.name))
		.where((ticket.docstatus == 1) & ticket.event.isin(events or [""]))
		.groupby(ticket.event)
	).run()
	return dict(rows)


def community_events(limit: int) -> list:
	"""Events on other sites that a public community approved."""
	requests = frappe.get_all(
		"Community Event Request",
		filters={
			"community": ["in", listed_communities() or [""]],
			"status": "Approved",
			"is_external_event": 1,
			"end_datetime": [">=", add_days(today(), -1)],
		},
		fields=["name", *EXTERNAL_FIELDS],
		order_by="start_datetime asc",
		limit=limit,
	)
	return exclude_ended_events([external_event(request) for request in requests])


# Per user, since a playground lists only the viewer's own events
@redis_cache(ttl=600, user=True)
def footer_cities() -> list[dict]:
	"""Cities for the Buzz Footer's skyline. Every website page renders it, so an error here must
	not take the page down."""
	try:
		return DiscoverPage().cities()
	except Exception:
		frappe.log_error("Could not list cities for the footer")
		return []


class DiscoverPage(EventTimeline):
	"""The /discover landing: featured and popular events, topics, featured communities and cities."""

	def as_context(self) -> dict:
		return {
			"title": _("Discover"),
			"featured_events": [self.discover_card(event) for event in self.featured],
			"popular_events": self.popular_cards(),
			"topics": self.topics(),
			"communities": self.communities(),
			"cities": self.cities(),
			"meta": {
				"url": get_url("/discover"),
				"description": _("Popular events, the communities behind them, and what's on in your city."),
				**static_og_image("discover"),
			},
		}

	@cached_property
	def featured(self) -> list:
		return self.featured_events()

	@cached_property
	def popular(self) -> list:
		"""Events hosted here first; external events a community approved fill any spots left."""
		events = self.popular_events()
		spots = POPULAR_LIMIT - len(events)
		return events + (community_events(limit=spots) if spots > 0 else [])

	@cached_property
	def buzz_event_names(self) -> list[str]:
		return [str(event.name) for event in self.featured + self.popular if not event.is_external]

	def popular_cards(self) -> list[dict]:
		return [self.discover_card(event) for event in self.popular]

	def discover_card(self, event) -> dict:
		return self.card(event) | card_dates(event)

	def featured_events(self) -> list:
		events = frappe.get_all(
			"Buzz Event",
			filters=upcoming_filters({"is_featured": 1}),
			fields=EVENT_FIELDS,
			order_by="start_date asc",
			limit=FEATURED_LIMIT,
		)
		return exclude_ended_events(events)

	def popular_events(self, limit: int = POPULAR_LIMIT) -> list:
		"""Most tickets sold first, the earlier event on a tie; shown latest start first."""
		candidates = [event for event in self.upcoming if not event.is_featured]
		sold = tickets_sold([event.name for event in candidates])
		ranked = sorted(
			candidates, key=lambda event: (-sold.get(event.name, 0), event.start_date or date.max)
		)
		events = frappe.get_all(
			"Buzz Event",
			filters={"name": ["in", [event.name for event in ranked[:limit]] or [""]]},
			fields=EVENT_FIELDS,
		)
		return sorted(events, key=lambda event: event.start_date or date.min, reverse=True)

	@cached_property
	def upcoming(self) -> list:
		"""Every upcoming event, light enough to rank and count: popular events, topics and cities."""
		events = frappe.get_all(
			"Buzz Event",
			filters=upcoming_filters(),
			fields=["name", "is_featured", "venue.city as city", "start_date", *TIME_FIELDS],
		)
		return exclude_ended_events(events)

	def topics(self) -> list[dict]:
		counts = self.topic_counts()
		return [
			{
				"name": topic.name,
				"url": topic_page_url(topic),
				"icon_url": icon_url(topic.icon_svg),
				"event_count": counts.get(topic.name, 0),
			}
			for topic in enabled_topics()
		]

	def topic_counts(self) -> Counter:
		topics = frappe.get_all(
			"Event Topic Link",
			filters={
				"parenttype": "Buzz Event",
				"parentfield": "topics",
				"parent": ["in", [event.name for event in self.upcoming] or [""]],
			},
			pluck="topic",
		)
		return Counter(topics)

	def communities(self) -> list[dict]:
		"""Public teams a System Manager featured."""
		teams = frappe.get_all(
			"Buzz Team",
			filters=public_team_filters({"is_featured": 1}),
			fields=TEAM_FIELDS,
			order_by="team_name asc",
			limit=COMMUNITY_LIMIT,
		)
		return community_cards(teams)

	def cities(self) -> list[dict]:
		"""Cities with an upcoming event and a page of their own, busiest first."""
		routes = {city: route for route, city in city_routes().items()}
		counts = Counter(event.city for event in self.upcoming if event.city in routes)
		return [
			{"name": city, "url": f"/{routes[city]}", "event_count": count}
			for city, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
		]
