import frappe
from frappe import _
from frappe.utils import get_url

from buzz.events.default_og_image import static_og_image
from buzz.events.og_image import HEIGHT, WIDTH
from buzz.www.event.index import EventPage, not_found
from buzz.www.event.meta import EventMeta
from buzz.www.site_header import apply_site_context

no_cache = 1


def get_context(context):
	page = EventPage(frappe.form_dict.event_route)
	if not page.schedule:
		not_found()
	apply_site_context(context, page.event.theme)
	context.update(page.as_context())
	context["meta"] = context["meta"] | schedule_meta(page, context["meta"]["url"])
	context.update(
		schedule=page.schedule,
		schedule_tracks=page.public_schedule.filter_tracks,
		event_time_zone=page.time_zone,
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
		return {}
	fallback = static_og_image("schedule", "buzz")
	image = fallback.get("image", "")
	return {
		"image": image,
		"image_size": fallback.get("image_size"),
		"image_alt": title if image else "",
		"card": fallback.get("card", "summary"),
	}


def public_schedule_og_image(event_name) -> str | None:
	url = frappe.db.get_value("Buzz Schedule", {"event": event_name, "is_published": 1}, "og_image")
	return url if url and not url.startswith("/private/") else None
