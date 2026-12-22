from collections import Counter
from dataclasses import dataclass
from functools import cached_property

import frappe
from frappe.query_builder.functions import Count
from frappe.utils import cint, get_url

from buzz.api.booking.event_data import get_event_booking_metadata
from buzz.api.events.co_hosts import co_host_rows, co_hosts_of, primary_host_of
from buzz.api.events.services import registration_link
from buzz.events.doctype.buzz_form.form_types import is_registration_closed
from buzz.events.doctype.buzz_team.team_page import TeamPage, starts_at
from buzz.events.doctype.event_venue.city_page import CityPage, city_routes
from buzz.html_lines import plain_blocks
from buzz.ticketing.doctype.event_ticket_type.event_ticket_type import remaining_for
from buzz.ticketing.doctype.ticket_hold.ticket_hold import held_quantities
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
# Read for one page only: `about` is long and EventSearch.events reads every match.
PAGE_FIELDS = [
	"name",
	"team",
	"free_event",
	"external_registration_page",
	"registration_url",
	"short_description",
	"about",
	"enable_waitlist",
]


class PageBatch:
	"""What a page of event summaries needs, read once for the page instead of once per event."""

	def __init__(self, rows: list):
		event_ids = [str(row.name) for row in rows]
		add_page_fields(rows)
		self.booking = {event: get_event_booking_metadata(event) for event in event_ids}
		self.sold = sold_counts_by_event(event_ids)
		self.held = held_quantities(
			[row.name for booking in self.booking.values() for row in booking["ticket_types"]]
		)
		self.topics = topics_by_event(event_ids)
		self.co_hosts = co_host_rows(event_ids, public=True)
		self.primary_hosts = {team: primary_host_of(team) for team in {row.team for row in rows}}

	def registration(self, event) -> "SummaryRegistration":
		booking = self.booking[str(event.name)]
		visible = [row for row in booking["ticket_types"] if not row.is_hidden]
		remaining = {str(row.name): remaining_for(row, self.sold, self.held) for row in visible}
		available = [row for row in visible if remaining[str(row.name)] or has_waitlist(row, event)]
		state = self.registration_state(event, booking["form_data"]["reg_form"], visible, available)
		return SummaryRegistration(event, available, remaining, state)

	def registration_state(self, event, form, visible: list, available: list) -> str:
		"""The state RegistrationCard.state_card gives, from the page's data."""
		if is_registration_closed(form, event):
			return "closed"
		if event.external_registration_page or available or not visible:
			return "open"
		return "reserved" if any(self.held.get(str(row.name)) for row in visible) else "sold-out"


class SummaryRegistration(RegistrationCard):
	"""A registration card whose tickets and state are already known."""

	def __init__(self, event, ticket_types: list, remaining: dict[str, int], state: str):
		super().__init__(event)
		self._ticket_availability = (ticket_types, remaining, set())
		self.state = state

	def state_card(self) -> dict:
		return {"state": self.state}


def has_waitlist(ticket_type, event) -> bool:
	return bool(ticket_type.max_tickets_available and (ticket_type.enable_waitlist or event.enable_waitlist))


def add_page_fields(rows: list) -> None:
	events = frappe.get_all(
		"Buzz Event", filters={"name": ["in", [row.name for row in rows]]}, fields=PAGE_FIELDS
	)
	fields_by_event = {event.name: event for event in events}
	for row in rows:
		row.update(fields_by_event[row.name])


def sold_counts_by_event(event_ids: list[str]) -> dict[str, int]:
	"""Tickets sold per ticket type. Filtering by event alone keeps MariaDB on the
	(event, docstatus, ticket_type) index; a long ticket type list moves it off."""
	ticket = frappe.qb.DocType("Event Ticket")
	rows = (
		frappe.qb.from_(ticket)
		.select(ticket.ticket_type, Count("*"))
		.where(ticket.event.isin(event_ids) & (ticket.docstatus == 1))
		.groupby(ticket.event, ticket.ticket_type)
	).run()
	return {str(ticket_type): count for ticket_type, count in rows}


def topics_by_event(event_ids: list[str]) -> dict[str, list[str]]:
	filters = {"parenttype": "Buzz Event", "parentfield": "topics", "parent": ["in", event_ids]}
	links = frappe.get_all("Event Topic Link", filters=filters, fields=["parent", "topic"], order_by="idx")
	by_event: dict[str, list[str]] = {}
	for link in links:
		by_event.setdefault(str(link.parent), []).append(link.topic)
	return by_event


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
		batch = PageBatch(rows) if rows else None
		return {
			"events": [PublicEvent(row, batch=batch).summary() for row in rows],
			"total": len(self.events),
			"limit": limit,
			"offset": offset,
		}


class PublicEvent:
	"""An event's public facts for machines: never its join link, attendees or private files."""

	def __init__(self, row, page: EventPage | None = None, batch: PageBatch | None = None):
		"""`page` for one event in full, or `batch` for a summary in a list."""
		self.row = row
		self.page = page
		self.batch = batch
		self.doc = page.event if page else row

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
		return self.batch.registration(self.doc) if self.batch else RegistrationCard(self.doc)

	def topics(self) -> list[str]:
		if self.batch:
			return self.batch.topics.get(str(self.row.name), [])
		return [topic.topic for topic in self.doc.topics]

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
			"topics": self.topics(),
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
		if self.batch:
			primary = self.batch.primary_hosts[self.doc.team]
			co_hosts = self.batch.co_hosts.get(str(self.doc.name), [])
		else:
			primary, co_hosts = primary_host_of(self.doc.team), co_hosts_of(self.doc.name, public=True)
		hosts = [primary, *co_hosts]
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
