from collections import Counter, defaultdict
from functools import cached_property

import frappe
from frappe import _
from frappe.query_builder.functions import Count
from frappe.utils import comma_and

from buzz.events.doctype.buzz_team.buzz_team import personal_team_owners
from buzz.events.doctype.community_follower.community_follower import follower_counts, is_followable_team

BIO_LENGTH = 140
CITIES_SHOWN = 3


class HostCards:
	"""What an event page says about each host beyond the name and logo.

	Only a host with a public page has a card. Every lookup covers all hosts at once.
	"""

	def __init__(self, hosts: list):
		self.hosts = hosts
		self.teams = [host.host for host in hosts if host.url]

	def as_context(self) -> dict | None:
		"""Cards in the order of the hosts, None for a host without one."""
		if not self.teams:
			return None
		return {
			"is_guest": frappe.session.user == "Guest",
			"labels": {
				"follow": _("Follow"),
				"following": _("Following"),
				"retry": _("Try again"),
				"failed": _("Couldn't save. Try again."),
				"one_follower": _("1 follower"),
				"followers": _("{0} followers"),
			},
			"hosts": [self.card(host.host) if host.url else None for host in self.hosts],
		}

	def card(self, team: str) -> dict:
		row = self.team_rows[team]
		events = self.event_counts[team]
		card = {
			"bio": shorten(self.bio(row)),
			"events": _("1 event") if events == 1 else _("{0} events").format(events) if events else "",
			"cities": city_list(self.city_counts[team]),
		}
		if is_followable_team(row):
			followers = self.followers.get(team, 0)
			card |= {"team": team, "followers": followers, "following": team in self.followed}
		return card

	def bio(self, row) -> str | None:
		if not row.is_personal:
			return row.short_description
		owner = self.owners.get(row.name)
		return owner.bio if owner else None

	@cached_property
	def team_rows(self) -> dict:
		fields = ["name", "short_description", "is_personal", "is_published", "accept_community_submissions"]
		rows = frappe.get_all("Buzz Team", filters={"name": ["in", self.teams]}, fields=fields)
		return {row.name: row for row in rows}

	@cached_property
	def owners(self) -> dict:
		return personal_team_owners([name for name, row in self.team_rows.items() if row.is_personal])

	@cached_property
	def own_events(self) -> list:
		"""Published events per team, medium and city."""
		event, venue = frappe.qb.DocType("Buzz Event"), frappe.qb.DocType("Event Venue")
		return (
			frappe.qb.from_(event)
			.left_join(venue)
			.on(venue.name == event.venue)
			.select(event.team, event.medium, venue.city, Count("*").as_("events"))
			.where((event.is_published == 1) & event.team.isin(self.teams))
			.groupby(event.team, event.medium, venue.city)
		).run(as_dict=True)

	@cached_property
	def event_counts(self) -> Counter:
		"""The number the team's own page shows: its events, and those it lists from other sites."""
		counts = Counter(self.external_event_counts)
		for row in self.own_events:
			counts[row.team] += row.events
		return counts

	@cached_property
	def external_event_counts(self) -> dict[str, int]:
		teams = [name for name, row in self.team_rows.items() if row.accept_community_submissions]
		if not teams:
			return {}
		request = frappe.qb.DocType("Community Event Request")
		return dict(
			frappe.qb.from_(request)
			.select(request.community, Count("*"))
			.where((request.status == "Approved") & (request.is_external_event == 1))
			.where(request.community.isin(teams))
			.groupby(request.community)
			.run()
		)

	@cached_property
	def city_counts(self) -> dict[str, Counter]:
		counts = defaultdict(Counter)
		for row in self.own_events:
			if row.city and row.medium != "Online":
				counts[row.team][row.city] += row.events
		return counts

	@cached_property
	def followers(self) -> dict[str, int]:
		return follower_counts(self.teams)

	@cached_property
	def followed(self) -> set[str]:
		if frappe.session.user == "Guest":
			return set()
		filters = {"user": frappe.session.user, "team": ["in", self.teams]}
		return set(frappe.get_all("Community Follower", filters=filters, pluck="team"))


def shorten(text: str | None) -> str:
	text = " ".join((text or "").split())
	return text if len(text) <= BIO_LENGTH else f"{text[: BIO_LENGTH - 1].rstrip()}…"


def city_list(counts: Counter) -> str:
	"""The busiest cities first: "Pune, Goa and Delhi", or "Pune, Goa and 4 more"."""
	cities = sorted(counts, key=lambda city: (-counts[city], city))
	if len(cities) > CITIES_SHOWN:
		shown = cities[: CITIES_SHOWN - 1]
		cities = [*shown, _("{0} more").format(len(cities) - len(shown))]
	return comma_and(cities, add_quotes=False)
