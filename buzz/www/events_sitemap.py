import frappe
from frappe.query_builder.functions import Coalesce
from frappe.utils import get_url, nowdate

from buzz.events.doctype.buzz_team.buzz_team import personal_teams_enabled
from buzz.events.doctype.event_venue.city_page import city_for_route, city_routes
from buzz.playground import listing_filters
from buzz.www.event.meta import EventMeta

no_cache = 1
base_template_path = "www/sitemap.xml"


def get_context(context):
	filters = listing_filters()
	events = frappe.get_all(
		"Buzz Event",
		filters={"is_published": 1, "route": ["is", "set"]} | filters,
		fields=["name", "route", "modified", "team", "venue.city as city"],
	)
	urls = {str(event.name): EventMeta(event, {}).url() for event in events}
	links = [sitemap_link(urls[str(event.name)], event.modified) for event in events]
	links += schedule_links(events, urls)
	links += city_links(events)
	if frappe.db.get_single_value("Buzz Settings", "enable_communities"):
		links.append({"loc": get_url("/community"), "lastmod": nowdate()})
	if personal_teams_enabled():
		team_filter = filters.get("team")
		allowed_teams = team_filter[1] if isinstance(team_filter, list) and len(team_filter) == 2 else None
		links += profile_links(events, allowed_teams)
	return {"links": links}


def sitemap_link(url: str, modified) -> dict:
	return {"loc": url, "lastmod": f"{modified:%Y-%m-%d}"}


def schedule_links(events: list, urls: dict[str, str]) -> list[dict]:
	"""Schedules the public page shows: published, with at least one session on an event day."""
	event_dt = frappe.qb.DocType("Buzz Event")
	schedule, item = frappe.qb.DocType("Buzz Schedule"), frappe.qb.DocType("Buzz Schedule Item")
	scheduled = (
		frappe.qb.from_(schedule)
		.join(event_dt)
		.on(event_dt.name == schedule.event)
		.join(item)
		.on((item.parent == schedule.name) & (item.parenttype == "Buzz Schedule"))
		.select(schedule.event)
		.distinct()
		.where(
			(schedule.is_published == 1)
			& schedule.event.isin(list(urls) or [""])
			& event_dt.start_date.isnotnull()
			& (item.date >= event_dt.start_date)
			& (item.date <= Coalesce(event_dt.end_date, event_dt.start_date))
		)
	).run(pluck=True)
	scheduled = {str(name) for name in scheduled}
	return [
		sitemap_link(f"{urls[str(event.name)]}/schedule", event.modified)
		for event in events
		if str(event.name) in scheduled
	]


def city_links(events: list) -> list[dict]:
	"""City pages with at least one listed event, dated by their latest change."""
	latest = {event.city: event.modified for event in sorted(events, key=lambda e: e.modified) if event.city}
	return [
		sitemap_link(get_url(f"/{route}"), latest[city])
		for route, city in city_routes().items()
		if city in latest and city_for_route(route)
	]


def profile_links(events: list, allowed_teams: list[str] | None) -> list[dict]:
	"""Profiles of enabled users with a personal team who hosted a listed event or wrote a bio."""
	user, team = frappe.qb.DocType("User"), frappe.qb.DocType("Buzz Team")
	membership = frappe.qb.DocType("Buzz Team Membership")
	hosting_teams = list({event.team for event in events if event.team}) or [""]
	query = (
		frappe.qb.from_(user)
		.join(membership)
		.on((membership.user == user.name) & (membership.team_role == "Owner"))
		.join(team)
		.on((team.name == membership.team) & (team.is_personal == 1))
		.select(user.username, user.modified)
		.distinct()
		.where((user.enabled == 1) & user.username.isnotnull() & (user.username != ""))
		.where(team.name.isin(hosting_teams) | (user.bio.isnotnull() & (user.bio != "")))
	)
	if allowed_teams is not None:
		query = query.where(team.name.isin(allowed_teams or [""]))
	return [sitemap_link(get_url(f"/@{row.username}"), row.modified) for row in query.run(as_dict=True)]
