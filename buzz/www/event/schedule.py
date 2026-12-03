import frappe
from frappe import _

from buzz.www.event.index import EventPage, not_found
from buzz.www.site_header import apply_site_context

no_cache = 1


def get_context(context):
	page = EventPage(frappe.form_dict.event_route)
	if not page.schedule:
		not_found()
	apply_site_context(context, page.event.theme)
	context.update(page.as_context())
	context["meta"] = context["meta"] | schedule_meta(page.event.title, context["meta"]["url"])
	context.update(
		schedule=page.schedule,
		schedule_tracks=page.public_schedule.filter_tracks,
		event_time_zone=page.time_zone,
	)


def schedule_meta(event_title: str, event_url: str) -> dict:
	return {
		"url": f"{event_url}/schedule",
		"title": f"{_('Schedule')} · {event_title}",
		"description": _("Schedule of {0}").format(event_title),
	}
