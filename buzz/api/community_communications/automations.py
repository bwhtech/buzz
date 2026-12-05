"""Automated follower emails. Each one carries a dedupe key, so a retry or a re-publish never mails twice."""

from datetime import date, timedelta

import frappe
from frappe import _
from frappe.utils import (
	add_days,
	add_to_date,
	format_date,
	format_datetime,
	get_url,
	getdate,
	now_datetime,
	today,
)

from buzz.api.community_communications.dispatcher import team_context
from buzz.api.followers.services import count_emailable_followers
from buzz.events.doctype.buzz_team_settings.buzz_team_settings import get_team_settings
from buzz.events.doctype.community_follower.community_follower import is_followable_team

DOCTYPE = "Community Communication"
# Time to unpublish an event published by mistake before followers hear of it.
GRACE_MINUTES = 5


def create_communication(team: str, dedupe_key: str, **values) -> None:
	try:
		frappe.get_doc({"doctype": DOCTYPE, "team": team, "dedupe_key": dedupe_key, **values}).insert(
			ignore_permissions=True
		)
	except (frappe.DuplicateEntryError, frappe.UniqueValidationError):
		# Already created by an earlier run: the dedupe key is the guard.
		frappe.clear_last_message()


def render(template: str, context: dict) -> str:
	# nosemgrep: frappe-ssti
	return frappe.render_template(f"buzz/templates/emails/{template}.html", context, is_path=True)


def event_url(event) -> str | None:
	return get_url(f"/events/{event.route}") if event.route else None


def is_past(start, end=None) -> bool:
	return getdate(end or start) < getdate(today())


def on_event_published(doc, method=None) -> None:
	if not doc.is_published or not (doc.flags.in_insert or doc.has_value_changed("is_published")):
		return
	if not doc.team or not is_followable_team(doc.team) or is_past(doc.start_date, doc.end_date):
		return
	settings = get_team_settings(doc.team)
	if not settings.auto_notify_new_event or not count_emailable_followers(doc.team, "new_events"):
		return

	context = {
		"event_doc": doc,
		"event_title": doc.title,
		"event_url": event_url(doc),
		**team_context(doc.team),
	}
	create_communication(
		doc.team,
		f"event_published:{doc.team}:{doc.name}",
		event=doc.name,
		trigger_type="Event Published",
		subject=_("New event: {0}").format(doc.title),
		message=render("community_new_event", context),
		scheduled_at=add_to_date(now_datetime(), minutes=GRACE_MINUTES),
	)


def on_community_event_approved(request) -> None:
	community = request.community
	if request.is_external_event:
		start, end, event_doc = request.start_datetime, request.end_datetime, None
	else:
		event_doc = frappe.get_cached_doc("Buzz Event", str(request.event))
		start, end = event_doc.start_date, event_doc.end_date
	if is_past(start, end) or not get_team_settings(community).auto_notify_approved_events:
		return
	if not count_emailable_followers(community, "new_events"):
		return

	from buzz.api.communities.notifications import external_event

	context = {
		"event_doc": event_doc,
		"external_event": external_event(request),
		"event_title": request.event_title,
		"event_url": event_url(event_doc) if event_doc else request.event_url,
		**team_context(community),
	}
	create_communication(
		community,
		f"event_approved:{community}:{request.name}",
		event=request.event if event_doc else None,
		trigger_type="Event Approved",
		subject=_("New event: {0}").format(request.event_title),
		message=render("community_new_event", context),
		scheduled_at=add_to_date(now_datetime(), minutes=GRACE_MINUTES),
	)


def schedule_event_reminders() -> None:
	teams = frappe.get_all(
		"Buzz Team Settings",
		filters={"auto_remind_before_days": [">", 0]},
		fields=["team", "auto_remind_before_days"],
	)
	for row in teams:
		if not is_followable_team(row.team):
			continue
		days = row.auto_remind_before_days
		events = frappe.get_all(
			"Buzz Event",
			filters={"team": row.team, "is_published": 1, "start_date": add_days(today(), days)},
			pluck="name",
		)
		for name in events:
			if not count_emailable_followers(row.team, "event_reminders", exclude_event=str(name)):
				continue
			event = frappe.get_cached_doc("Buzz Event", str(name))
			context = {
				"event_doc": event,
				"event_title": event.title,
				"event_url": event_url(event),
				"days": days,
				**team_context(row.team),
			}
			subject = (
				_("{0} is tomorrow").format(event.title)
				if days == 1
				else _("{0} is in {1} days").format(event.title, days)
			)
			create_communication(
				row.team,
				f"event_reminder:{row.team}:{name}:{days}d",
				event=name,
				trigger_type="Event Reminder",
				exclude_registered=1,
				subject=subject,
				message=render("community_event_reminder", context),
			)


def digest_window(frequency: str, run_date: date) -> tuple[int, str] | None:
	"""(days ahead, dedupe suffix) when the digest is due on `run_date`, else None."""
	if frequency == "Weekly" and run_date.weekday() == 0:
		year, week, _weekday = run_date.isocalendar()
		return 7, f"{year}-W{week:02d}"
	if frequency == "Monthly" and run_date.day == 1:
		return 31, f"{run_date.year}-{run_date.month:02d}"
	return None


def digest_events(team: str, start: date, end: date) -> list[dict]:
	"""The team's own published events and the approved community events in [start, end]."""
	own = frappe.get_all(
		"Buzz Event",
		filters={"team": team, "is_published": 1, "start_date": ["between", [start, end]]},
		fields=["name"],
	)
	listed = frappe.get_all(
		"Community Event Request",
		filters={"community": team, "status": "Approved"},
		fields=[
			"name",
			"is_external_event",
			"event",
			"event_title",
			"event_url",
			"event_location",
			"start_datetime",
		],
	)
	events = []
	seen = set()
	for name in [row.name for row in own] + [row.event for row in listed if row.event]:
		if name in seen:
			continue
		seen.add(name)
		event = frappe.get_cached_doc("Buzz Event", name)
		if not event.is_published or not event.start_date or not start <= getdate(event.start_date) <= end:
			continue
		events.append(
			{
				"sort": getdate(event.start_date),
				"title": event.title,
				"url": event_url(event),
				"when": format_date(event.start_date, "EEE, d MMM"),
				"place": event.get_venue_name() or (_("Online") if event.medium == "Online" else None),
			}
		)
	for row in listed:
		if row.is_external_event and row.start_datetime and start <= getdate(row.start_datetime) <= end:
			events.append(
				{
					"sort": getdate(row.start_datetime),
					"title": row.event_title,
					"url": row.event_url,
					"when": format_datetime(row.start_datetime, "EEE, d MMM"),
					"place": row.event_location,
				}
			)
	return sorted(events, key=lambda event: event["sort"])


def schedule_event_digests(run_date: date | None = None) -> None:
	run_date = getdate(run_date or today())
	teams = frappe.get_all(
		"Buzz Team Settings",
		filters={"event_digest_frequency": ["in", ["Weekly", "Monthly"]]},
		fields=["team", "event_digest_frequency"],
	)
	for row in teams:
		if not is_followable_team(row.team):
			continue
		window = digest_window(row.event_digest_frequency, run_date)
		if not window:
			continue
		days, period = window
		events = digest_events(row.team, run_date, run_date + timedelta(days=days))
		if not events or not count_emailable_followers(row.team, "event_digests"):
			continue
		context = {"events": events, "frequency": row.event_digest_frequency, **team_context(row.team)}
		create_communication(
			row.team,
			f"digest:{row.team}:{period}",
			trigger_type="Digest",
			subject=_("Upcoming events at {0}").format(context["team_name"]),
			message=render("community_event_digest", context),
		)
