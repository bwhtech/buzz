import json
import re

import frappe
from frappe import _
from frappe.utils import get_url
from frappe.website.page_renderers.base_renderer import BaseRenderer

from buzz.api.discovery.services import PublicEvent, markdown
from buzz.events.doctype.buzz_team.team_page import TeamPage
from buzz.www.communities import public_team_filters
from buzz.www.event.index import EventPage, not_found
from buzz.www.event.public_schedule import join_names

HEADERS = {"Content-Type": "text/markdown; charset=utf-8"}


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


def bullets(heading: str, lines: list[str]) -> str | None:
	return "\n".join([f"## {heading}", "", *(f"- {line}" for line in lines)]) if lines else None


def link(label: str, url: str | None) -> str:
	return f"[{label}]({url})" if url else label


def joined(*parts) -> str:
	return " · ".join(str(part) for part in parts if part)


def event_markdown(route: str) -> str:
	event = PublicEvent.for_route(route).details()
	fields = {
		"title": event["title"],
		"url": event["url"],
		**{key: event[key] for key in ("start_date", "start_time", "end_date", "end_time", "time_zone")},
		"medium": event["medium"],
		"venue": event["venue"] and event["venue"]["name"],
		"address": event["venue"] and event["venue"]["address"],
		"city": event["city"],
		"registration_url": event["register_url"],
		"registration_state": event["registration_state"],
		"price": event["price_label"],
		"hosts": event["hosts"],
		"topics": event["topics"],
	}
	sponsors = [
		joined(tier["title"], link(sponsor["name"], sponsor["website"]))
		for tier in event["sponsor_tiers"]
		for sponsor in tier["sponsors"]
	]
	schedule = (
		event["schedule_markdown_url"]
		and f"## {_('Schedule')}\n\n{link(_('Full schedule'), event['schedule_markdown_url'])}"
	)
	return document(
		fields,
		[
			f"# {event['title']}",
			event["about_markdown"] or event["description"],
			bullets(
				_("Speakers"), [joined(speaker["name"], speaker["role"]) for speaker in event["speakers"]]
			),
			bullets(_("Sponsors"), sponsors),
			bullets(_("Links"), [link(item["label"], item["url"]) for item in event["links"]]),
			schedule,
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
	days = [f"## {day['day']}\n\n" + "\n".join(session(row) for row in day["rows"]) for day in page.schedule]
	return document(fields, [f"# {_('Schedule')} · {page.event.title}", *days])


def session(row: dict) -> str:
	speakers = join_names([person["name"] for person in row["people"]])
	line = f"- **{row['time']}** {joined(row['title'], row['track'], speakers)}"
	abstract = markdown(row["abstract"])
	if not abstract:
		return line
	return "\n".join([line, *(f"  {text}" for text in abstract.splitlines())])


def community_markdown(slug: str) -> str:
	team = frappe.db.get_value("Buzz Team", public_team_filters({"slug": slug})) or not_found()
	page = TeamPage(frappe.get_cached_doc("Buzz Team", team))
	cards = [page.card(event) for event in page.upcoming_events]
	fields = {
		"title": page.team.team_name,
		"url": get_url(f"/{page.team.route}"),
		"description": page.share_description(),
		"upcoming_events": len(cards),
	}
	upcoming = [
		joined(
			f"{card['date']} {card['time'] or ''}".strip(),
			link(card["title"], get_url(card["url"])),
			card["place"],
		)
		for card in cards
	]
	return document(
		fields,
		[f"# {page.team.team_name}", markdown(page.team.about), bullets(_("Upcoming events"), upcoming)],
	)


ROUTES = [
	(re.compile(r"events/([^/]+)/schedule\.md"), schedule_markdown),
	(re.compile(r"events/([^/]+)\.md"), event_markdown),
	(re.compile(r"community/([^/]+)\.md"), community_markdown),
]


class MarkdownPageRenderer(BaseRenderer):
	"""Serves `<page>.md`: the event, schedule and community pages as Markdown for LLM fetchers."""

	def can_render(self) -> bool:
		# Route rules turn /events/<route>.md into the "event" endpoint; the requested path survives here
		path = getattr(frappe.local, "path", None) or self.path
		self.page = next(
			((build, match[1]) for pattern, build in ROUTES if (match := pattern.fullmatch(path))), None
		)
		return bool(self.page)

	def render(self):
		build, key = self.page
		return self.build_response(build(key), headers=HEADERS)
