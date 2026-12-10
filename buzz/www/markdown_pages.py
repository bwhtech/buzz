import json
import re
from collections.abc import Callable

import frappe
from frappe import _
from frappe.utils import fmt_money, get_url
from frappe.website.page_renderers.base_renderer import BaseRenderer
from werkzeug.wrappers import Response

from buzz.api.discovery.services import PublicEvent
from buzz.api.followers.services import follow_status
from buzz.events.doctype.buzz_team.team_page import TeamPage
from buzz.events.online_meeting import OnlineMeeting
from buzz.html_lines import plain_blocks
from buzz.www.communities import public_team_filters
from buzz.www.event.date_range import EventDateRange
from buzz.www.event.index import EventPage, not_found, public_links
from buzz.www.event.public_schedule import join_names
from buzz.www.event.registration import ProposalCard

CACHE_TTL = 300
HEADERS = {
	"Content-Type": "text/markdown; charset=utf-8",
	"Cache-Control": f"public, max-age={CACHE_TTL}",
}
PAST_EVENTS_LIMIT = 10


def one_line(text: str | None) -> str:
	return " ".join((text or "").split())


def md_label(text: str | None) -> str:
	# Prevent user-authored brackets or newlines from breaking Markdown links or lists
	return one_line(text).replace("[", r"\[").replace("]", r"\]")


def frontmatter(fields: dict) -> str:
	"""YAML frontmatter; each value is written as JSON, which YAML reads as is."""
	lines = [
		f"{key}: {json.dumps(value, default=str)}"
		for key, value in fields.items()
		if value not in (None, "", [])
	]
	return "\n".join(["---", *lines, "---"])


def document(fields: dict, sections: list[str | None]) -> str:
	return "\n\n".join([frontmatter(fields), *(section for section in sections if section)]) + "\n"


def section(heading: str, body: str | None) -> str | None:
	return f"## {heading}\n\n{body}" if body else None


def bullets(heading: str, lines: list[str]) -> str | None:
	return section(heading, "\n".join(f"- {line}" for line in lines)) if lines else None


def link(label: str, url: str | None) -> str:
	escaped = md_label(label)
	return f"[{escaped}]({url})" if url else escaped


def joined(*parts) -> str:
	return " · ".join(str(part) for part in parts if part)


def format_when(page: EventPage) -> str:
	doc = page.event
	event_date = page.event_date()
	if not doc.start_date:
		return event_date["full_date"]
	date_range = EventDateRange(doc).as_dict()
	date_part = (
		date_range["date_range_with_weekdays"] if date_range["is_multi_day"] else event_date["full_date"]
	)
	tz = page.timezone_label_with_offset()
	if doc.start_time:
		return joined(date_part, page.time_range(), tz)
	return joined(date_part, tz)


def format_where(doc, venue: dict | None) -> str | None:
	if doc.medium == "Online":
		return OnlineMeeting(doc).label or _("Online")
	if not venue:
		return None
	title = link(venue["name"], venue["map_link"])
	address = one_line(venue["address"])
	return joined(title, address if address != one_line(venue["name"]) else None)


def event_details(public: PublicEvent, event: dict) -> str | None:
	page, doc = public.page, public.doc
	hosts = ", ".join(
		link(host.label, get_url(host.url) if host.get("url") else None)
		for host in page.hosts()
		if host and host.kind != "email"
	)
	state_card = public.registration.state_card()
	register = (
		link(_("Register"), event["register_url"])
		if state_card["state"] == "open" and event["register_url"]
		else None
	)
	proposal = ProposalCard(doc).as_dict()
	details = [
		(_("When"), format_when(page)),
		(_("Where"), format_where(doc, event["venue"])),
		(_("Hosted by"), hosts),
		(_("Topics"), ", ".join(one_line(topic) for topic in event["topics"] if topic)),
		(_("Registration"), joined(state_card["title"], event["price_label"], register)),
		(
			_("Call for proposals"),
			proposal
			and joined(proposal["subtitle"], link(proposal["action_label"], get_url(proposal["action_url"]))),
		),
	]
	lines = [f"- **{label}:** {value}" for label, value in details if value]
	return "\n".join(lines) if lines else None


def format_ticket(ticket: dict) -> str:
	price = (
		fmt_money(ticket["price"], currency=ticket["currency"], precision=0) if ticket["price"] else _("Free")
	)
	spots = ticket["spots_left"]
	spots_label = None
	if spots is not None:
		spots_label = _("1 spot left") if spots == 1 else _("{0} spots left").format(spots)
	return f"**{md_label(ticket['title'])}** — {joined(price, spots_label)}"


def format_sponsors(sponsor_tiers: list[dict]) -> str | None:
	if not sponsor_tiers:
		return None
	blocks = []
	for tier in sponsor_tiers:
		items = "\n".join(f"- {link(sponsor['name'], sponsor['website'])}" for sponsor in tier["sponsors"])
		blocks.append(f"### {one_line(tier['title'])}\n\n{items}")
	return section(_("Sponsors"), "\n\n".join(blocks))


def format_locations(venue: dict | None) -> str | None:
	if not (venue and venue["locations"]):
		return None
	lines = [
		joined(
			one_line(loc["label"]),
			link(loc["name"], loc.get("map_link")),
			one_line(loc["address"]) if one_line(loc["address"]) != one_line(loc["name"]) else None,
		)
		for loc in venue["locations"]
	]
	return bullets(_("Locations"), lines)


def event_markdown(route: str) -> str:
	public = PublicEvent.for_route(route)
	event, page, doc = public.details(), public.page, public.doc
	fields = {
		"title": event["title"],
		"url": event["url"],
		**{key: event[key] for key in ("start_date", "start_time", "end_date", "end_time", "time_zone")},
		"medium": event["medium"],
		"venue": event["venue"] and event["venue"]["name"],
		"address": event["venue"] and event["venue"]["address"],
		"city": event["city"],
		"country": event["country"],
		"registration_url": event["register_url"],
		"registration_state": event["registration_state"],
		"price": event["price_label"],
		"hosts": event["hosts"],
		"topics": event["topics"],
	}
	schedule = event["schedule_markdown_url"] and section(
		_("Schedule"),
		joined(page.schedule_summary(), link(_("Full schedule"), event["schedule_markdown_url"])),
	)
	speakers = [
		f"**{md_label(speaker['name'])}** — {one_line(speaker['role'])}"
		if speaker["role"]
		else f"**{md_label(speaker['name'])}**"
		for speaker in event["speakers"]
	]
	additional_pages = [
		section(one_line(extra["title"]), extra["content"]) for extra in event["pages"] if extra["content"]
	]
	return document(
		fields,
		[
			f"# {one_line(event['title'])}",
			one_line(doc.short_description) or None,
			event_details(public, event),
			format_locations(event["venue"]),
			section(_("About"), event["about"]),
			bullets(_("Tickets"), [format_ticket(ticket) for ticket in event["ticket_types"]]),
			schedule,
			bullets(_("Speakers"), speakers),
			format_sponsors(event["sponsor_tiers"]),
			*additional_pages,
			bullets(_("Links"), [link(item["label"], item["url"]) for item in event["links"]]),
		],
	)


def schedule_markdown(route: str) -> str:
	page = EventPage(route)
	if not page.schedule:
		not_found()
	url = get_url(f"/events/{page.event.route}")
	fields = {
		"title": page.event.title,
		"url": f"{url}/schedule",
		"event_url": url,
		"time_zone": page.time_zone,
	}
	subtitle = joined(
		f"{_('Event')}: {link(page.event.title, url)}",
		f"{_('Time zone')}: {page.timezone_label_with_offset()}",
	)
	days = [format_schedule_day(day) for day in page.schedule]
	return document(fields, [f"# {_('Schedule')} · {one_line(page.event.title)}", subtitle, *days])


def format_schedule_day(day: dict) -> str:
	parts = [f"## {one_line(day['day'])}"]
	if day.get("caption"):
		parts.append(one_line(day["caption"]))
	parts.append("\n".join(session(row) for row in day["rows"]))
	return "\n\n".join(parts)


def session(row: dict) -> str:
	meta = joined(row["type"], row["duration"], row["track"])
	speakers = join_names(
		[
			f"{one_line(person['name'])} ({one_line(person['role'])})"
			if person.get("role")
			else one_line(person["name"])
			for person in row["people"]
		]
	)
	line = f"- **{row['time']}** · **{one_line(row['title'])}**"
	if meta:
		line += f" ({meta})"
	if speakers:
		line += f" — {speakers}"
	abstract = plain_blocks(row["abstract"])
	if not abstract:
		return line
	indented = [f"  {text}" if text else "" for text in abstract.splitlines()]
	return "\n".join([line, *indented])


def event_card_line(card: dict) -> str:
	when = f"{card['date']} {card['time'] or ''}".strip()
	return joined(
		when,
		link(card["title"], get_url(card["url"])),
		one_line(card["place"]),
		one_line(card.get("host_names")),
	)


def community_markdown(slug: str) -> str:
	team = frappe.db.get_value("Buzz Team", public_team_filters({"slug": slug})) or not_found()
	page = TeamPage(frappe.get_cached_doc("Buzz Team", team))
	upcoming = [page.card(event) for event in page.upcoming_events]
	past = [page.card(event) for event in page.past_events[:PAST_EVENTS_LIMIT]]
	followers = follow_status(page.team.name, "Guest").follower_count
	fields = {
		"title": page.team.team_name,
		"url": get_url(f"/{page.team.route}"),
		"description": page.share_description(),
		"upcoming_events": len(upcoming),
		"events_hosted": page.hosted_count,
		"followers": followers,
	}
	return document(
		fields,
		[
			f"# {one_line(page.team.team_name)}",
			one_line(page.team.short_description) or None,
			section(_("About"), plain_blocks(page.team.about)),
			bullets(_("Links"), [link(item["label"], item["url"]) for item in public_links(page.team.links)]),
			bullets(_("Upcoming events"), [event_card_line(card) for card in upcoming]),
			bullets(_("Past events"), [event_card_line(card) for card in past]),
		],
	)


MD_ROUTES = [
	(re.compile(r"events/([^/]+)/schedule\.md"), schedule_markdown),
	(re.compile(r"events/([^/]+)\.md"), event_markdown),
	(re.compile(r"community/([^/]+)\.md"), community_markdown),
]

ACCEPT_ROUTES = [
	(re.compile(r"events/([^/]+)/schedule"), schedule_markdown),
	(re.compile(r"events/([^/]+)"), event_markdown),
	(re.compile(r"community/([^/]+)"), community_markdown),
]


def wants_markdown() -> bool:
	request = getattr(frappe.local, "request", None)
	return bool(request and "text/markdown" in request.headers.get("Accept", ""))


def match_route(routes: list[tuple[re.Pattern, Callable]], path: str):
	return next(((build, match[1]) for pattern, build in routes if (match := pattern.fullmatch(path))), None)


class MarkdownPageRenderer(BaseRenderer):
	"""Serves `<page>.md` and `Accept: text/markdown` views built directly from Buzz data."""

	def can_render(self) -> bool:
		# Route rules turn /events/<route>.md into the "event" endpoint; the requested path survives here
		path = (getattr(frappe.local, "path", None) or self.path).strip("/ ")
		self.negotiated = False
		self.page = match_route(MD_ROUTES, path)
		if not self.page and wants_markdown():
			self.page = match_route(ACCEPT_ROUTES, path)
			self.negotiated = bool(self.page)
		return bool(self.page)

	def render(self):
		build, key = self.page
		headers = HEADERS | ({"Vary": "Accept"} if self.negotiated else {})
		return Response(build(key), headers=headers)
