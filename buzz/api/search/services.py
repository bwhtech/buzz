import frappe
from frappe.query_builder import Criterion
from frappe.utils import getdate, today

from buzz.api.events.exceptions import CannotManageEvent
from buzz.api.search.exceptions import UnknownSearchSection
from buzz.api.search.schemas import EventSearchResponse, PaletteEvent, PaletteEventsResponse, SearchGroup
from buzz.api.search.sources import SOURCES
from buzz.permissions import (
	HUMAN_MEMBER_FILTERS,
	SECTIONS,
	co_host_access_by_event,
	get_section_access,
	higher_level,
	team_role_access,
)

MINIMUM_TERM_LENGTH = 2


def palette_events(user: str) -> PaletteEventsResponse:
	teams = team_roles(user)
	collaborations = delegated_access_levels(user)
	if not teams and not collaborations:
		return PaletteEventsResponse(events=[])
	event = frappe.qb.DocType("Buzz Event")
	team = frappe.qb.DocType("Buzz Team")
	branches = []
	if teams:
		branches.append(event.team.isin(list(teams)))
	if collaborations:
		branches.append(event.name.isin(list(collaborations)))
	rows = (
		frappe.qb.from_(event)
		.left_join(team)
		.on(team.name == event.team)
		.select(event.name, event.title, event.team, event.start_date, event.end_date, team.team_name)
		.where(Criterion.any(branches))
	).run(as_dict=True)
	return PaletteEventsResponse(
		events=[palette_event(row, teams, collaborations) for row in sorted_for_palette(rows)]
	)


def team_roles(user: str) -> dict[str, str]:
	rows = frappe.get_all(
		"Buzz Team Membership",
		filters={**HUMAN_MEMBER_FILTERS, "user": user},
		fields=["team", "team_role"],
		as_list=True,
	)
	return dict(rows)


def delegated_access_levels(user: str) -> dict[str, dict[str, str | None]]:
	rows = frappe.get_all(
		"Buzz Event Collaborator",
		filters={"user": user, "status": "Accepted"},
		fields=["event", *(f"{section}_access" for section in SECTIONS)],
	)
	levels = co_host_access_by_event(user)
	for row in rows:
		current = levels.setdefault(str(row.event), dict.fromkeys(SECTIONS))
		for section in SECTIONS:
			current[section] = higher_level(current[section], row[f"{section}_access"] or None)
	return {event: access for event, access in levels.items() if any(access.values())}


def palette_event(row, teams: dict, collaborations: dict) -> PaletteEvent:
	if team_role := teams.get(row.team):
		access = team_role_access(team_role)
	else:
		access = collaborations.get(str(row.name), dict.fromkeys(SECTIONS))
	return PaletteEvent(
		name=str(row.name),
		title=row.title,
		team_title=row.team_name,
		access=access,
	)


def sorted_for_palette(events: list) -> list:
	today_date = getdate(today())
	upcoming, past = [], []
	for event in events:
		(upcoming if (event.end_date or today_date) >= today_date else past).append(event)
	upcoming.sort(key=lambda event: event.start_date or today_date)
	past.sort(key=lambda event: event.start_date or today_date, reverse=True)
	return upcoming + past


class EventSearch:
	"""Searches one event's records across the sections the session user can read."""

	def __init__(self, event: str, section: str | None = None):
		if section and section not in SECTIONS:
			UnknownSearchSection.throw(section=section)
		# No existence check: an unknown event and someone else's read the same, so ids cannot be probed.
		self.event = event
		self.access = get_section_access(frappe.session.user, event)
		sources = [source for source in SOURCES if not section or source.section == section]
		self.sources = [source for source in sources if self.can_read(source.section)]
		if not any(self.access.values()):
			CannotManageEvent.throw()

	def can_read(self, section: str) -> bool:
		return bool(self.access.get(section))

	def run(self, term: str) -> EventSearchResponse:
		term = (term or "").strip()
		if len(term) < MINIMUM_TERM_LENGTH:
			return EventSearchResponse(groups=[])
		groups = [
			SearchGroup(key=source.key, records=source.search(self.event, term)) for source in self.sources
		]
		return EventSearchResponse(groups=[group for group in groups if group.records])
