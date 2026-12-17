from collections import Counter
from dataclasses import dataclass
from functools import cached_property

import frappe
from frappe.utils import cint, get_url

from buzz.api.events.co_hosts import co_host_rows, co_hosts_of, primary_host_of
from buzz.api.events.services import registration_link
from buzz.events.doctype.buzz_team.team_page import TeamPage, starts_at
from buzz.events.doctype.event_venue.city_page import CityPage, city_routes
from buzz.html_lines import plain_blocks
from buzz.www.communities import TEAM_FIELDS, community_cards, public_team_filters
from buzz.www.event.index import EventPage, not_found, web_url
from buzz.www.event.meta import EventMeta, event_time_zone
from buzz.www.event.registration import RegistrationCard
from buzz.www.events import TIME_FIELDS, events_with_topic, exclude_ended_events, upcoming_filters

MAX_LIMIT = 50
EVENT_FIELDS = [
	"name",
	"title",
	"route",
	"start_date",
	"medium",
	"venue.venue_name as venue_name",
	"venue.city as city",
	"venue.venue_country as country",
	"venue.latitude as latitude",
	"venue.longitude as longitude",
	*TIME_FIELDS,
]


@dataclass
class EventSearch:
	"""Upcoming published events under public filters, shared by the feeds and the discovery API."""

	city: str | None = None
	topic: str | None = None
	community: str | None = None
	query: str | None = None
	medium: str | None = None
	free_only: bool = False
	date_from: str | None = None
	date_to: str | None = None
	dated_only: bool = False

	def filters(self) -> list:
		"""Lists, not a dict: the city and topic may both narrow `name`."""
		conditions = [
			self.city and self.city_filter(),
			self.topic and ["name", "in", events_with_topic(self.topic) or [""]],
			# ponytail: LIKE wildcards in public search are harmless because every matched row is public
			self.query and ["title", "like", f"%{self.query}%"],
			self.medium and ["medium", "=", self.medium],
			self.free_only and ["free_event", "=", 1],
			self.dated_only and ["start_date", "is", "set"],
			self.date_from and ["start_date", ">=", self.date_from],
			self.date_to and ["start_date", "<=", self.date_to],
		]
		return upcoming_filters() + [condition for condition in conditions if condition]

	def city_filter(self) -> list:
		venues = [venue.name for venue in CityPage(city_routes().get(self.city, self.city)).venues]
		# An event without a venue stores "", so an empty list would match every online event
		return ["venue", "in", venues] if venues else ["name", "in", [""]]

	def community_filters(self) -> dict | None:
		if not self.community:
			return None
		team = frappe.db.get_value("Buzz Team", public_team_filters({"slug": self.community}))
		return TeamPage(frappe.get_cached_doc("Buzz Team", team)).event_filters() if team else {"name": ""}

	@cached_property
	def events(self) -> list:
		# ponytail: ends are cut in Python for time zones, so this reads every match; page in SQL if it grows
		events = frappe.get_all(
			"Buzz Event",
			filters=self.filters(),
			or_filters=self.community_filters(),
			fields=EVENT_FIELDS,
			order_by="start_date asc, start_time asc",
		)
		return sorted(exclude_ended_events(events), key=starts_at)

	def page(self, limit: int, offset: int) -> dict:
		limit, offset = min(max(cint(limit), 1), MAX_LIMIT), max(cint(offset), 0)
		rows = self.events[offset : offset + limit]
		co_hosts = co_host_rows([str(row.name) for row in rows], public=True)
		return {
			"events": [PublicEvent(row, co_hosts=co_hosts.get(str(row.name), [])).summary() for row in rows],
			"total": len(self.events),
			"limit": limit,
			"offset": offset,
		}


class PublicEvent:
	"""An event's public facts for machines: never its join link, attendees or private files."""

	def __init__(self, row, page: EventPage | None = None, co_hosts: list | None = None):
		self.row = row
		self.doc = page.event if page else frappe.get_cached_doc("Buzz Event", str(row.name))
		self._page = page
		self._co_hosts = co_hosts

	@classmethod
	def for_route(cls, route: str) -> "PublicEvent":
		page = EventPage(route) if route else not_found()
		doc = page.event
		venue = (
			frappe.get_cached_value(
				"Event Venue",
				doc.venue,
				["venue_name", "city", "venue_country", "latitude", "longitude"],
				as_dict=True,
			)
			if doc.venue and doc.medium != "Online"
			else frappe._dict()
		) or frappe._dict()
		row = frappe._dict(
			name=doc.name,
			title=doc.title,
			route=doc.route,
			start_date=doc.start_date,
			start_time=doc.start_time,
			end_date=doc.end_date,
			end_time=doc.end_time,
			time_zone=doc.time_zone,
			medium=doc.medium,
			venue_name=venue.venue_name,
			city=venue.city,
			country=venue.venue_country,
			latitude=venue.latitude,
			longitude=venue.longitude,
		)
		return cls(row, page=page)

	@property
	def url(self) -> str:
		return get_url(f"/events/{self.doc.route}")

	@cached_property
	def registration(self) -> RegistrationCard:
		return RegistrationCard(self.doc)

	@cached_property
	def page(self) -> EventPage:
		return self._page or EventPage(self.doc.route)

	def summary(self) -> dict:
		row = self.row
		register_url = registration_link(self.doc)
		text = lambda value: str(value) if value else None  # noqa: E731
		return {
			"title": row.title,
			"route": row.route,
			"url": self.url,
			"markdown_url": f"{self.url}.md",
			"description": EventMeta(self.doc, {}).description(),
			"start_date": text(row.start_date),
			"start_time": text(row.start_time),
			"end_date": text(row.end_date or row.start_date),
			"end_time": text(row.end_time),
			"time_zone": str(event_time_zone(self.doc)),
			"medium": row.medium,
			"venue_name": None if row.medium == "Online" else row.venue_name,
			"city": row.city,
			"country": row.country,
			"latitude": row.latitude,
			"longitude": row.longitude,
			"hosts": self.host_names(),
			"topics": [topic.topic for topic in self.doc.topics],
			"is_free": self.is_free(),
			"price_label": self.registration.price_label() if self.registration.ticket_types else None,
			"registration_state": self.registration.state_card()["state"],
			"register_url": get_url(register_url) if register_url else None,
		}

	def details(self) -> dict:
		schedule_url = f"{self.url}/schedule" if self.page.public_schedule.has_sessions else None
		return self.summary() | {
			"short_description": self.doc.short_description or None,
			"about": plain_blocks(self.doc.about),
			"venue": self.venue(),
			"speakers": [{"name": s["name"], "role": s["role"]} for s in self.page.speakers],
			"sponsor_tiers": self.sponsor_tiers(),
			"ticket_types": self.ticket_types(),
			"pages": [
				{"title": page.label, "content": plain_blocks(page.content)} for page in self.page.pages()
			],
			"links": [{"label": link["label"], "url": link["url"]} for link in self.page.links()],
			"schedule_url": schedule_url,
			"schedule_markdown_url": f"{schedule_url}.md" if schedule_url else None,
		}

	def host_names(self) -> list[str]:
		co_hosts = self._co_hosts if self._co_hosts is not None else co_hosts_of(self.doc.name, public=True)
		hosts = [primary_host_of(self.doc.team), *co_hosts]
		return [host.label for host in hosts if host and host.kind != "email"]

	def is_free(self) -> bool:
		types = self.registration.ticket_types
		paid = any(row.prices and row.prices[0].price for row in types)
		return bool(self.doc.free_event) or (bool(types) and not paid)

	def venue(self) -> dict | None:
		venue = self.page.venue()
		if not venue:
			return None
		return {
			"name": venue["name"],
			"address": venue["address"],
			"map_link": venue["link"],
			"locations": [
				{
					"label": place["label"],
					"name": place["venue_name"],
					"address": place["address"],
					"map_link": place.get("map_link"),
				}
				for place in venue["locations"]
			],
		}

	def sponsor_tiers(self) -> list[dict]:
		return [
			{
				"title": tier["title"],
				"sponsors": [
					{"name": s.company_name, "website": web_url(s.website)} for s in tier["sponsors"]
				],
			}
			for tier in self.page.sponsor_tiers
		]

	def ticket_types(self) -> list[dict]:
		remaining = self.registration.remaining_by_type
		return [
			{
				"title": row.title,
				"price": row.prices[0].price if row.prices else 0,
				"currency": row.prices[0].get("currency") if row.prices else None,
				"spots_left": None if (left := remaining.get(str(row.name), -1)) == -1 else left,
			}
			for row in self.registration.ticket_types
		]


def public_cities() -> list[dict]:
	"""Cities with upcoming events, busiest first."""
	counts = Counter(event.city for event in EventSearch().events if event.city and event.medium != "Online")
	routes = {city: route for route, city in city_routes().items()}
	return [
		{"city": city, "url": get_url(f"/{routes[city]}"), "upcoming_events": count}
		for city, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
		if city in routes
	]


def public_communities(query: str | None = None, limit: int = 20) -> list[dict]:
	teams = frappe.get_all(
		"Buzz Team",
		filters=public_team_filters({"team_name": ["like", f"%{query}%"]} if query else None),
		fields=TEAM_FIELDS,
		order_by="is_featured desc, team_name asc",
		limit=min(max(cint(limit), 1), MAX_LIMIT),
	)
	return [
		{
			"name": card["name"],
			"url": get_url(card["url"]),
			"markdown_url": get_url(f"{card['url']}.md"),
			"description": card["description"],
			"upcoming_events": card["event_count"],
			"followers": card["follower_count"],
		}
		for card in community_cards(teams)
	]
