"""Sends Community Communications to the followers who want them at the moment of sending."""

import frappe
from frappe.utils import get_url, now_datetime

from buzz.api.followers.services import UNSUBSCRIBE_METHOD, emailable_followers_of
from buzz.emails import bulk_email_sender, send_bulk_emails
from buzz.events.doctype.buzz_team_settings.buzz_team_settings import get_team_settings
from buzz.users import email_of

DOCTYPE = "Community Communication"
CATEGORY_BY_TRIGGER = {
	"Manual": "announcements",
	"Event Published": "new_events",
	"Event Approved": "new_events",
	"Event Reminder": "event_reminders",
	"Digest": "event_digests",
}


def team_context(team: str) -> dict:
	row = frappe.get_cached_value("Buzz Team", team, ["team_name", "route"], as_dict=True)
	return {"team_name": row.team_name, "team_url": get_url(f"/{row.route}") if row.route else None}


def render(doc) -> str:
	# The footer's unsubscribe placeholder lives here, not in `message`, which Text Editor sanitizes.
	# nosemgrep: frappe-ssti
	return frappe.render_template(
		"buzz/templates/emails/community_communication.html",
		{
			"message": doc.message,
			"event_doc": frappe.get_cached_doc("Buzz Event", str(doc.event)) if doc.event else None,
			**team_context(doc.team),
		},
		is_path=True,
	)


def reply_to(doc) -> str | None:
	"""Automations run as Administrator, whose address frappe rejects, dropping the whole email."""
	return get_team_settings(doc.team).support_email or email_of(doc.owner)


def dispatch_due_communications() -> None:
	due = frappe.get_all(
		DOCTYPE,
		filters={"status": "Scheduled"},
		or_filters=[["scheduled_at", "is", "not set"], ["scheduled_at", "<=", now_datetime()]],
		pluck="name",
		order_by="scheduled_at asc",
	)
	for name in due:
		dispatch_communication(name)


def claim(name: str) -> bool:
	"""Scheduled -> Sending in one statement, so two workers never send the same row."""
	return move_scheduled(name, "Sending")


def move_scheduled(name: str, status: str) -> bool:
	"""Set a Scheduled row's status in one conditional update; False if it had already moved on."""
	communication = frappe.qb.DocType(DOCTYPE)
	(
		frappe.qb.update(communication)
		.set(communication.status, status)
		.set(communication.modified, now_datetime())
		.where((communication.name == name) & (communication.status == "Scheduled"))
	).run()
	return frappe.db._cursor.rowcount == 1


AUTOMATED_EVENT_TRIGGERS = ("Event Published", "Event Approved", "Event Reminder")


def dispatch_communication(name: str) -> None:
	if not claim(name):
		return
	doc = frappe.get_doc(DOCTYPE, name)
	# If an organizer unpublished or deleted the event during the grace window, cancel instead of emailing a 404.
	if (
		doc.trigger_type in AUTOMATED_EVENT_TRIGGERS
		and doc.event
		and not frappe.db.get_value("Buzz Event", str(doc.event), "is_published")
	):
		doc.db_set("status", "Cancelled")
		if not frappe.in_test:
			frappe.db.commit()  # nosemgrep: frappe-manual-commit
		return
	frappe.db.savepoint("dispatch_communication")
	try:
		recipients = emailable_followers_of(
			doc.team,
			CATEGORY_BY_TRIGGER[doc.trigger_type],
			exclude_event=doc.event if doc.exclude_registered else None,
		)
		sent_count = 0
		if recipients:
			sent_count = send_bulk_emails(
				recipients=recipients,
				subject=doc.subject,
				html=render(doc),
				sender=bulk_email_sender(),
				reply_to=reply_to(doc),
				reference_doctype=doc.doctype,
				reference_name=doc.name,
				# Automated digests/reminders/new-event alerts carry RFC 3834 Auto-Submitted.
				auto_submitted="auto-generated" if doc.trigger_type != "Manual" else None,
				unsubscribe_method=UNSUBSCRIBE_METHOD,
				unsubscribe_params={"team": doc.team},
			)
		doc.db_set({"status": "Sent", "recipient_count": sent_count, "sent_at": now_datetime()})
	except Exception:
		frappe.db.rollback(save_point="dispatch_communication")
		doc.db_set("status", "Failed")
		frappe.log_error(
			f"Community Communication {name} failed", reference_doctype=DOCTYPE, reference_name=name
		)
	if not frappe.in_test:
		frappe.db.commit()  # nosemgrep: frappe-manual-commit
