from datetime import datetime, timedelta

import frappe
from frappe import _
from frappe.utils import get_url

from buzz.events.default_og_image import static_og_image
from buzz.events.og_image import HEIGHT, WIDTH
from buzz.html_lines import plain_text
from buzz.www.event.index import EventPage, not_found
from buzz.www.event.meta import EventMeta, event_time_zone
from buzz.www.site_header import apply_site_context, vary_on_accept
from buzz.www.structured_data import breadcrumbs, compact, discover_crumb

no_cache = 1


def get_context(context):
	page = EventPage(frappe.form_dict.event_route)
	if not page.schedule:
		not_found()
	apply_site_context(context, page.event.theme)
	vary_on_accept()
	context.update(page.as_context())
	event_url = context["meta"]["url"]
	context["meta"] = context["meta"] | schedule_meta(page, event_url)
	context.update(
		schedule=page.schedule,
		schedule_tracks=page.public_schedule.filter_tracks,
		event_time_zone=page.time_zone,
		markdown_url=f"{page.schedule_url}.md",
		structured_data=schedule_structured_data(page, context, event_url),
	)


def schedule_structured_data(page: EventPage, context: dict, event_url: str) -> list[dict]:
	trail = breadcrumbs(
		discover_crumb(), (page.event.title, event_url), (_("Schedule"), context["meta"]["url"])
	)
	parent = context["structured_data"]
	if not parent:
		return [trail]
	zone = event_time_zone(page.event)
	parent_location = parent.get("location")
	sessions = [
		session(day["key"], row, zone, parent_location)
		for day in page.schedule
		for row in day["rows"]
		if row["people"] or row["abstract"]
	]
	event = (parent | {"subEvent": sessions}) if sessions else parent
	return [event, trail]


def session(date: str, row: dict, zone, parent_location) -> dict:
	midnight = datetime.fromisoformat(date).replace(tzinfo=zone)
	end_date = (
		(midnight + timedelta(minutes=row["end_minutes"])).isoformat()
		if row["end_minutes"] != row["start_minutes"]
		else None
	)
	return compact(
		{
			"@type": "Event",
			"name": row["title"],
			"startDate": (midnight + timedelta(minutes=row["start_minutes"])).isoformat(),
			"endDate": end_date,
			"description": plain_text(row["abstract"], " "),
			"performer": [{"@type": "Person", "name": person["name"]} for person in row["people"]],
			"location": {"@type": "Place", "name": row["track"]} if row["track"] else parent_location,
		}
	)


def schedule_meta(page: EventPage, event_url: str) -> dict:
	title = f"{_('Schedule')} · {page.event.title}"
	return {
		"url": f"{event_url}/schedule",
		"title": title,
		"description": _("Schedule of {0}").format(page.event.title),
		**schedule_image_meta(page, title),
	}


def schedule_image_meta(page: EventPage, title: str) -> dict:
	if schedule_og := public_schedule_og_image(page.event.name):
		return {
			"image": get_url(schedule_og),
			"image_size": (WIDTH, HEIGHT),
			"image_alt": title,
			"card": "summary_large_image",
		}
	if EventMeta(page.event, {}).raw_image():
		return {"image_alt": title}
	return {"image": "", "image_size": None, "card": "summary"} | static_og_image(
		"schedule", "buzz", alt=title
	)


def public_schedule_og_image(event_name) -> str | None:
	url = frappe.db.get_value("Buzz Schedule", {"event": event_name, "is_published": 1}, "og_image")
	return url if url and not url.startswith("/private/") else None
