from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cached_property

import frappe
from frappe.query_builder.functions import Count, Sum
from frappe.utils import cint, get_url, now_datetime

from buzz.api.booking.event_data import PUBLIC_PRICE_FIELDS, PUBLIC_TICKET_TYPE_FIELDS
from buzz.api.events.co_hosts import co_host_rows, co_hosts_of, primary_host_of
from buzz.api.events.services import registration_link
from buzz.events.doctype.buzz_form.form_types import REGISTRATION_FORM_DOCTYPE, is_registration_closed
from buzz.events.doctype.buzz_team.buzz_team import personal_team_owner
from buzz.events.doctype.buzz_team.team_page import TeamPage, starts_at
from buzz.events.doctype.event_venue.city_page import CityPage, city_routes
from buzz.html_lines import plain_blocks
from buzz.ticketing.doctype.event_ticket_type.event_ticket_type import remaining_for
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
	"team",
	"free_event",
	"external_registration_page",
	"registration_url",
	"short_description",
	"about",
	"enable_waitlist",
	"requires_approval",
	"venue.venue_name as venue_name",
	"venue.city as city",
	"venue.venue_country as country",
	"venue.latitude as latitude",
	"venue.longitude as longitude",
	*TIME_FIELDS,
]


@dataclass
class PageBatch:
	"""Preloaded per-page metadata so EventSearch.page avoids N+1 queries."""

	reg_forms: dict[str, frappe._dict]
	ticket_types: dict[str, list[frappe._dict]]
	sold: dict[str, int]
	held: dict[str, int]
	topics: dict[str, list[str]]
	primary_hosts: dict[str, str]
	co_hosts: dict[str, list]

	@classmethod
	def load(cls, rows: list) -> "PageBatch":
		if not rows:
			return cls({}, {}, {}, {}, {}, {}, {})
		event_ids = [str(row.name) for row in rows]
		team_ids = list({str(row.team) for row in rows if row.team})

		reg_forms = _load_reg_forms(event_ids)
		ticket_types = _load_ticket_types(event_ids)
		all_type_names = [str(tt.name) for tts in ticket_types.values() for tt in tts]
		limited_names = [
			str(tt.name) for tts in ticket_types.values() for tt in tts if tt.max_tickets_available
		]
		sold = _load_sold_counts(event_ids, limited_names)
		held = _load_held_quantities(all_type_names)
		topics = _load_topics(event_ids)
		primary_hosts = _load_primary_host_names(team_ids)
		co_hosts = co_host_rows(event_ids, public=True)
		return cls(
			reg_forms=reg_forms,
			ticket_types=ticket_types,
			sold=sold,
			held=held,
			topics=topics,
			primary_hosts=primary_hosts,
			co_hosts=co_hosts,
		)

	def availability(self, row) -> tuple[list[frappe._dict], dict[str, int], str]:
		event_id = str(row.name)
		return _compute_availability(
			row,
			self.ticket_types.get(event_id, []),
			self.reg_forms.get(event_id),
			self.sold,
			self.held,
		)


def _compute_availability(
	row,
	ticket_types: list[frappe._dict],
	reg_form: frappe._dict | None,
	sold: dict[str, int],
	held: dict[str, int],
	categories: list[dict] | None = None,
) -> tuple[list[frappe._dict], dict[str, int], str]:
	visible = [tt for tt in ticket_types if not tt.is_hidden]
	available = []
	remaining_by_type: dict[str, int] = {}
	event_waitlist = bool(row.enable_waitlist)
	for tt in visible:
		key = str(tt.name)
		rem = remaining_for(tt, sold, held)
		has_waitlist = bool(tt.max_tickets_available and (tt.enable_waitlist or event_waitlist))
		if has_waitlist or rem == -1 or rem >= 1:
			available.append(tt)
			remaining_by_type[key] = rem

	if categories and available:
		position = {category["name"]: index for index, category in enumerate(categories)}
		available = sorted(available, key=lambda tt: position.get(tt.category, len(position)))

	if is_registration_closed(reg_form, row):
		return available, remaining_by_type, "closed"
	if row.external_registration_page or available or not visible:
		return available, remaining_by_type, "open"
	if any(held.get(str(tt.name), 0) for tt in visible):
		return available, remaining_by_type, "reserved"
	return available, remaining_by_type, "sold-out"


def _load_reg_forms(event_ids: list[str]) -> dict[str, frappe._dict]:
	form = frappe.qb.DocType("Buzz Form")
	rows = (
		frappe.qb.from_(form)
		.select(form.event, form.publish, form.auto_close_at)
		.where(form.event.isin(event_ids) & (form.form_doctype == REGISTRATION_FORM_DOCTYPE))
	).run(as_dict=True)
	result: dict[str, frappe._dict] = {}
	for row in rows:
		result.setdefault(str(row.event), row)
	return result


def _load_ticket_types(event_ids: list[str]) -> dict[str, list[frappe._dict]]:
	tt = frappe.qb.DocType("Event Ticket Type")
	rows = (
		frappe.qb.from_(tt)
		.select(*(tt[field] for field in PUBLIC_TICKET_TYPE_FIELDS))
		.where(tt.event.isin(event_ids) & (tt.is_published == 1))
		.orderby(tt.creation, order=frappe.qb.desc)
	).run(as_dict=True)
	if not rows:
		return {}

	price = frappe.qb.DocType("Buzz Price")
	price_rows = (
		frappe.qb.from_(price)
		.select(*(price[field] for field in PUBLIC_PRICE_FIELDS))
		.where(
			(price.parenttype == "Event Ticket Type")
			& (price.parentfield == "prices")
			& price.parent.isin([str(row.name) for row in rows])
		)
		.orderby(price.idx)
	).run(as_dict=True)
	prices_by_parent: dict[str, list[frappe._dict]] = defaultdict(list)
	for pr in price_rows:
		cleaned = frappe._dict({k: v for k, v in pr.items() if v is not None}, doctype="Buzz Price")
		prices_by_parent[str(pr.parent)].append(cleaned)

	by_event: dict[str, list[frappe._dict]] = defaultdict(list)
	for row in rows:
		row["prices"] = prices_by_parent.get(str(row.name), [])
		by_event[str(row.event)].append(row)
	return by_event


def _load_sold_counts(event_ids: list[str], ticket_types: list[str]) -> dict[str, int]:
	if not ticket_types:
		return {}
	ticket = frappe.qb.DocType("Event Ticket")
	# Group by (event, ticket_type) without a large ticket_type IN list so MariaDB uses the
	# covering (event, docstatus, ticket_type) index instead of scanning ticket_type lookups.
	rows = (
		frappe.qb.from_(ticket)
		.select(ticket.ticket_type, Count("*"))
		.where(ticket.event.isin(event_ids) & (ticket.docstatus == 1))
		.groupby(ticket.event, ticket.ticket_type)
	).run()
	counts: dict[str, int] = {}
	for ticket_type, count in rows:
		key = str(ticket_type)
		counts[key] = counts.get(key, 0) + count
	return counts


def _load_held_quantities(ticket_types: list[str]) -> dict[str, int]:
	if not ticket_types:
		return {}
	hold = frappe.qb.DocType("Ticket Hold")
	rows = (
		frappe.qb.from_(hold)
		.select(hold.ticket_type, Sum(hold.quantity))
		.where(hold.ticket_type.isin(ticket_types) & (hold.expires_at > now_datetime()))
		.groupby(hold.ticket_type)
	).run()
	return {str(ticket_type): int(qty) for ticket_type, qty in rows if qty}


def _load_topics(event_ids: list[str]) -> dict[str, list[str]]:
	link = frappe.qb.DocType("Event Topic Link")
	rows = (
		frappe.qb.from_(link)
		.select(link.parent, link.topic)
		.where(
			(link.parenttype == "Buzz Event") & (link.parentfield == "topics") & link.parent.isin(event_ids)
		)
		.orderby(link.idx)
	).run()
	by_event: dict[str, list[str]] = defaultdict(list)
	for parent, topic in rows:
		by_event[str(parent)].append(topic)
	return by_event


def _load_primary_host_names(team_ids: list[str]) -> dict[str, str]:
	if not team_ids:
		return {}
	team = frappe.qb.DocType("Buzz Team")
	rows = (
		frappe.qb.from_(team)
		.select(team.name, team.team_name, team.is_personal)
		.where(team.name.isin(team_ids))
	).run(as_dict=True)
	names: dict[str, str] = {}
	for row in rows:
		if row.is_personal:
			owner = personal_team_owner(row.name)
			if owner:
				names[str(row.name)] = owner.full_name
				continue
		names[str(row.name)] = row.team_name or row.name
	return names


class _SummaryRegistration(RegistrationCard):
	"""RegistrationCard backed by PageBatch data for summary-only discovery listings."""

	def __init__(
		self, event, ticket_types: list[frappe._dict], remaining_by_type: dict[str, int], state: str
	):
		self.event = event
		self._batch_types = ticket_types
		self._batch_remaining = remaining_by_type
		self._batch_state = state

	@property
	def ticket_types(self) -> list:
		return self._batch_types

	@property
	def remaining_by_type(self) -> dict[str, int]:
		return self._batch_remaining

	def state_card(self) -> dict:
		return {"state": self._batch_state}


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
		batch = PageBatch.load(rows)
		return {
			"events": [PublicEvent(row, batch=batch).summary() for row in rows],
			"total": len(self.events),
			"limit": limit,
			"offset": offset,
		}


class PublicEvent:
	"""An event's public facts for machines: never its join link, attendees or private files."""

	def __init__(
		self,
		row,
		page: EventPage | None = None,
		co_hosts: list | None = None,
		batch: PageBatch | None = None,
	):
		self.row = row
		self._batch = batch
		self.doc = (
			page.event
			if page
			else (row if batch is not None else frappe.get_cached_doc("Buzz Event", str(row.name)))
		)
		self._page = page
		self._co_hosts = batch.co_hosts.get(str(row.name), []) if batch is not None else co_hosts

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
		if self._batch is not None:
			types, remaining, state = self._batch.availability(self.row)
			return _SummaryRegistration(self.doc, types, remaining, state)
		return RegistrationCard(self.doc)

	@cached_property
	def page(self) -> EventPage:
		return self._page or EventPage(self.doc.route)

	def summary(self) -> dict:
		row = self.row
		register_url = registration_link(self.doc)
		text = lambda value: str(value) if value else None  # noqa: E731
		topics = (
			self._batch.topics.get(str(row.name), [])
			if self._batch is not None
			else [topic.topic for topic in self.doc.topics]
		)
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
			"topics": topics,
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
		if self._batch is not None:
			primary = self._batch.primary_hosts.get(str(self.doc.team)) if self.doc.team else None
			names = [primary] if primary else []
			names.extend(host.label for host in co_hosts if host and host.kind != "email")
			return names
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
