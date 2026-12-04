from datetime import datetime
from functools import cached_property

import frappe
from frappe import _
from frappe.utils import get_url

from buzz.events.default_og_image import static_og_image
from buzz.events.doctype.buzz_team.team_page import EVENT_FIELDS, EventTimeline, group_by_day, starts_at
from buzz.www.discover import card_dates, community_events
from buzz.www.events import LISTING_LIMIT, exclude_ended_events, upcoming_filters
from buzz.www.paging import Paging

PAGE_LENGTH = 30


class AllEvents(EventTimeline):
	"""The /events list: upcoming events a page at a time, searched by title on the server.

	A community's approved external events join the page whose hosted events span their start.
	"""

	def __init__(self, query: str | None = None, page: int | str | None = None):
		self.paging = Paging("/events", query, page, PAGE_LENGTH)

	def event_filters(self) -> dict:
		return {}

	@cached_property
	def rows(self) -> list:
		"""This page's hosted events, plus the first of the next page when there is one."""
		return frappe.get_all(
			"Buzz Event",
			filters=upcoming_filters(
				{"title": ["like", f"%{self.paging.query}%"]} if self.paging.query else None
			),
			fields=EVENT_FIELDS,
			order_by="start_date asc, start_time asc, name asc",
			limit_start=self.paging.offset,
			limit_page_length=PAGE_LENGTH + 1,
		)

	@property
	def has_next(self) -> bool:
		return len(self.rows) > PAGE_LENGTH

	@cached_property
	def upcoming_events(self) -> list:
		hosted = self.rows[:PAGE_LENGTH]
		return sorted(exclude_ended_events(hosted) + self.external_events_on_page(hosted), key=starts_at)

	@cached_property
	def past_events(self) -> list:
		return []

	def external_events_on_page(self, hosted: list) -> list:
		if self.paging.page > 1 and not hosted:
			return []
		start = starts_at(hosted[0]) if self.paging.page > 1 else datetime.min
		end = starts_at(self.rows[PAGE_LENGTH]) if self.has_next else datetime.max
		return [
			event
			for event in community_events(limit=LISTING_LIMIT)
			if self.paging.query.lower() in event.title.lower() and start <= starts_at(event) < end
		]

	def as_context(self) -> dict:
		cards = [self.card(event) | card_dates(event) for event in self.upcoming_events]
		return {
			"title": _("All Events"),
			"query": self.paging.query,
			"live_events": [card for card in cards if card["is_live"]],
			"upcoming_days": group_by_day([card for card in cards if not card["is_live"]]),
			**self.paging.links(self.has_next),
			"meta": {
				"url": get_url(self.paging.url(self.paging.page)),
				"description": _("Live now and coming up across every community."),
				**static_og_image("events"),
			},
		}
