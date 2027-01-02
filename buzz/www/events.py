from datetime import datetime
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import (
	add_days,
	get_datetime_in_timezone,
	get_system_timezone,
	get_time,
	get_url,
	getdate,
	today,
)

from buzz.events.default_og_image import static_og_image
from buzz.playground import listing_filters
from buzz.www.event.date_range import format_day
from buzz.www.event.index import not_found
from buzz.www.site_header import apply_site_context

no_cache = 1
sitemap = 1
LISTING_LIMIT = 60
CARD_FIELDS = [
	"title",
	"route",
	"start_date",
	"medium",
	"venue.venue_name as venue_name",
	"card_image",
	"banner_image",
]
# `payout_removal` closes registration, which every card with these fields may show.
TIME_FIELDS = ["start_time", "end_date", "end_time", "time_zone", "payout_removal"]


def get_context(context):
	apply_site_context(context)
	context.update(page_for(frappe.form_dict).as_context())
	context.show_hosting_banner = hosting_banner_visible(context.is_guest)


def page_for(form_dict):
	if form_dict.category:
		return CategoryListing(form_dict.category)
	if form_dict.topic:
		return TopicListing(form_dict.topic)
	# Imported here: the timeline it builds on reaches back into this module
	from buzz.www.all_events import AllEvents

	return AllEvents(form_dict.q, form_dict.page)


def hosting_banner_visible(is_guest: bool) -> bool:
	return is_guest and bool(frappe.db.get_single_value("Buzz Settings", "show_hosting_banner"))


def upcoming_filters(extra: dict | None = None) -> list:
	# A day of slack for events in timezones behind the site's; exclude_ended_events makes the exact cut.
	# An event without a date has not been announced yet, so it stays upcoming.
	event = frappe.qb.DocType("Buzz Event")
	not_over = (event.end_date >= add_days(today(), -1)) | event.start_date.isnull()
	return [not_over, {"is_published": 1, "route": ["is", "set"]} | listing_filters() | (extra or {})]


def current_time_in_event_timezone(event) -> datetime:
	return get_datetime_in_timezone(event.time_zone or get_system_timezone()).replace(tzinfo=None)


def has_started(event) -> bool:
	if not event.start_date:
		return False
	return datetime.combine(
		getdate(event.start_date), get_time(event.start_time)
	) <= current_time_in_event_timezone(event)


def has_ended(event) -> bool:
	if not event.start_date:
		return False
	# A one-day event leaves `end_date` blank, and getdate(None) would read it as today.
	return datetime.combine(
		getdate(event.end_date or event.start_date), get_time(event.end_time)
	) < current_time_in_event_timezone(event)


def exclude_ended_events(events: list) -> list:
	return [event for event in events if not has_ended(event)]


def listed_communities() -> list[str]:
	filters = {"is_published": 1, "accept_community_submissions": 1}
	if sandbox_teams := listing_filters().get("team"):
		filters["name"] = sandbox_teams
	return frappe.get_all("Buzz Team", filters=filters, pluck="name")


def enabled_categories() -> list:
	return frappe.get_all(
		"Event Category",
		filters={"enabled": 1, "slug": ["is", "set"]},
		fields=["name", "slug", "icon_svg"],
		order_by="name",
	)


def enabled_topics() -> list:
	return frappe.get_all(
		"Event Topic",
		filters={"enabled": 1},
		fields=["name", "icon_svg", "route", "is_published"],
		order_by="name",
	)


def topic_url(topic: str) -> str:
	return f"/events?topic={quote(topic)}"


def events_with_topic(topic: str) -> list[str]:
	return frappe.get_all(
		"Event Topic Link",
		filters={"parenttype": "Buzz Event", "parentfield": "topics", "topic": topic},
		pluck="parent",
	)


def topic_page_url(topic) -> str:
	"""A published topic has its own page; the rest filter the events listing."""
	return f"/{topic.route}" if topic.is_published else topic_url(topic.name)


def category_url(slug: str) -> str:
	return f"/events?category={quote(slug)}"


def tab(label: str, url: str, current: bool) -> dict:
	return {"label": label, "url": url, "current": current}


def icon_url(icon_svg: str | None) -> str:
	# Loaded through <img>, where browsers do not run scripts inside the SVG.
	return f"data:image/svg+xml,{quote(icon_svg)}" if icon_svg else ""


def event_card(event) -> dict:
	return {
		"title": event.title,
		"url": f"/events/{event.route}",
		"date": format_day(event.start_date),
		"is_live": has_started(event) and not has_ended(event),
		"place": _("Online") if event.medium == "Online" else event.venue_name or _("Venue to be announced"),
		"image": event.card_image or event.banner_image,
	}


class EventListing:
	"""Upcoming events narrowed by `event_filters()`, with tabs to switch between siblings."""

	listing: frappe._dict

	def as_context(self) -> dict:
		return {
			"title": self.listing.name,
			"listing": self.listing,
			"tabs": self.tabs(),
			"events": [event_card(event) for event in self.events()],
			"meta": {
				"url": get_url(self.url()),
				"description": self.listing.get("description") or "",
				**static_og_image("events"),
			},
		}

	def events(self) -> list:
		events = frappe.get_all(
			"Buzz Event",
			filters=upcoming_filters(self.event_filters()),
			fields=CARD_FIELDS + TIME_FIELDS,
			order_by="start_date asc",
			limit=LISTING_LIMIT,
		)
		return exclude_ended_events(events)


class CategoryListing(EventListing):
	def __init__(self, slug: str):
		self.listing = (
			frappe.db.get_value(
				"Event Category",
				{"slug": slug, "enabled": 1},
				["name", "slug", "description", "banner_image"],
				as_dict=True,
			)
			or not_found()
		)

	def url(self) -> str:
		return category_url(self.listing.slug)

	def event_filters(self) -> dict:
		return {"category": self.listing.name}

	def tabs(self) -> list[dict]:
		return [
			tab(category.name, category_url(category.slug), category.name == self.listing.name)
			for category in enabled_categories()
		]


class TopicListing(EventListing):
	def __init__(self, topic: str):
		self.listing = (
			frappe.db.get_value(
				"Event Topic", {"name": topic, "enabled": 1}, ["name", "is_published", "route"], as_dict=True
			)
			or not_found()
		)
		if self.listing.is_published and self.listing.route:
			frappe.local.flags.redirect_location = f"/{self.listing.route}"
			raise frappe.Redirect(302)

	def url(self) -> str:
		return topic_url(self.listing.name)

	def event_filters(self) -> dict:
		return {"name": ["in", events_with_topic(self.listing.name) or [""]]}

	def tabs(self) -> list[dict]:
		return [
			tab(topic.name, topic_url(topic.name), topic.name == self.listing.name)
			for topic in enabled_topics()
		]
