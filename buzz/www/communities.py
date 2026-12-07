from collections import Counter
from functools import cached_property

import frappe
from frappe import _
from frappe.utils import get_url

from buzz.events.default_og_image import static_og_image
from buzz.events.doctype.community_follower.community_follower import follower_counts
from buzz.playground import listing_filters
from buzz.www.events import TIME_FIELDS, exclude_ended_events, upcoming_filters
from buzz.www.paging import Paging
from buzz.www.site_header import apply_site_context

no_cache = 1
PAGE_LENGTH = 24
TEAM_FIELDS = ["name", "team_name", "logo", "short_description", "route"]


def get_context(context):
	apply_site_context(context)
	context.update(CommunityDirectory(frappe.form_dict.q, frappe.form_dict.page).as_context())


def public_team_filters(extra: dict | None = None) -> dict:
	"""Published teams with a page, only the viewer's own sandbox on a playground."""
	filters = {"is_published": 1, "route": ["is", "set"]} | (extra or {})
	if sandbox_teams := listing_filters().get("team"):
		filters["name"] = sandbox_teams
	return filters


def upcoming_counts(teams: list[str]) -> Counter:
	events = frappe.get_all(
		"Buzz Event",
		filters=upcoming_filters({"team": ["in", teams or [""]]}),
		fields=["team", "start_date", *TIME_FIELDS],
	)
	return Counter(event.team for event in exclude_ended_events(events))


def community_cards(teams: list) -> list[dict]:
	names = [team.name for team in teams]
	counts = upcoming_counts(names)
	followers = follower_counts(names)
	return [
		{
			"name": team.team_name,
			"url": f"/{team.route}",
			"logo": team.logo,
			"description": team.short_description,
			"event_count": counts.get(team.name, 0),
			"follower_count": followers.get(team.name, 0),
		}
		for team in teams
	]


class CommunityDirectory:
	"""The /communities list: every public team a page at a time, featured ones first, searched by name."""

	def __init__(self, query: str | None = None, page: int | str | None = None):
		self.paging = Paging("/communities", query, page, PAGE_LENGTH)

	@cached_property
	def rows(self) -> list:
		"""This page's teams, plus the first of the next page when there is one."""
		query = self.paging.query
		return frappe.get_all(
			"Buzz Team",
			filters=public_team_filters({"team_name": ["like", f"%{query}%"]} if query else None),
			fields=TEAM_FIELDS,
			order_by="is_featured desc, team_name asc, name asc",
			limit_start=self.paging.offset,
			limit_page_length=PAGE_LENGTH + 1,
		)

	def as_context(self) -> dict:
		return {
			"title": _("All Communities"),
			"query": self.paging.query,
			"communities": community_cards(self.rows[:PAGE_LENGTH]),
			**self.paging.links(has_next=len(self.rows) > PAGE_LENGTH),
			"meta": {
				"url": get_url(self.paging.url(self.paging.page)),
				"description": _("The groups that host events on Buzz."),
				**static_og_image("communities"),
			},
		}
