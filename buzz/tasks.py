import frappe
from frappe import _
from frappe.query_builder.functions import Coalesce
from frappe.utils import add_days, escape_html, formatdate, get_url, today

from buzz.api.booking.cache import invalidate_event_booking_cache
from buzz.api.communications.services import EVENT_UNSUBSCRIBE_METHOD
from buzz.emails import bulk_email_sender, send_bulk_emails
from buzz.events.doctype.payout_account_removal.closing import settle_event


def unpublish_ticket_types_after_last_date():
	# Without "is set", frappe compares an empty date as 0001-01-01, which is always past.
	filters = [
		["is_published", "=", 1],
		["auto_unpublish_after", "is", "set"],
		["auto_unpublish_after", "<", today()],
	]
	rows = frappe.get_all(
		"Event Ticket Type", filters=filters, fields=["name", "event", "auto_unpublish_after"]
	)
	if not rows:
		return
	frappe.db.set_value(
		"Event Ticket Type",
		{"name": ("in", [row.name for row in rows])},
		"is_published",
		False,
	)
	for row in rows:
		frappe.clear_document_cache("Event Ticket Type", str(row.name))
		note_sales_closed(row)
	for event_id in {str(row.event) for row in rows if row.event}:
		invalidate_event_booking_cache(event_id)
		settle_event(event_id)


def note_sales_closed(row) -> None:
	"""db.set_value records no version, so the timeline would not show why the ticket type closed."""
	message = _("Unpublished automatically: sales closed after {0}").format(
		formatdate(row.auto_unpublish_after)
	)
	frappe.get_doc("Event Ticket Type", row.name).add_comment("Info", message)


def send_event_reminders():
	"""Daily: tells each guest of a published event that starts tomorrow."""
	# ponytail: relies on the daily job running once a day; a manual rerun reminds again.
	tomorrow = add_days(today(), 1)
	for event in frappe.get_all(
		"Buzz Event", filters={"is_published": 1, "start_date": tomorrow}, pluck="name"
	):
		email_ticket_holders(
			event,
			_("Reminder: {0} is tomorrow"),
			_("See you tomorrow at {0}. Keep your ticket handy for check-in."),
		)


def send_feedback_requests():
	"""Daily: asks the guests of an event that ended yesterday for feedback, while its form is open."""
	yesterday = add_days(today(), -1)
	event = frappe.qb.DocType("Buzz Event")
	events = (
		frappe.qb.from_(event)
		.select(event.name, event.route)
		.where(event.is_published == 1)
		.where(Coalesce(event.end_date, event.start_date) == yesterday)
	).run(as_dict=True)
	for row in events:
		form_name = frappe.db.get_value("Buzz Form", {"event": row.name, "form_doctype": "Event Feedback"})
		if not (row.route and form_name):
			continue
		form = frappe.get_doc("Buzz Form", form_name)
		if form.is_closed:
			continue
		link = get_url(f"/b/{row.route}/{form.route}")
		email_ticket_holders(
			row.name,
			_("How was {0}?"),
			_(
				'Thanks for coming to {0}. Tell the organizers how it went: <a href="{1}">share your feedback</a>.'
			),
			link,
		)


def email_ticket_holders(
	event_name: str, subject: str, message: str, *message_args, essential: bool = False
) -> None:
	"""`subject` and `message` take the event's title first. Queues one row per guest.

	`essential=True` (date/time/venue changes) skips unsubscribe filtering, sends via the default
	transactional account at priority 1, and omits List-Unsubscribe headers and Buzz Event
	reference fields so Frappe's queue builder never suppresses opted-out guests.
	"""
	filters = {"event": event_name, "docstatus": 1, "attendee_email": ("is", "set")}
	guests = frappe.get_all("Event Ticket", filters=filters, pluck="attendee_email", distinct=True)
	if not guests:
		return
	if essential:
		recipients = list(guests)
	else:
		unsub = frappe.get_all(
			"Email Unsubscribe",
			or_filters=[
				{"global_unsubscribe": 1},
				{"reference_doctype": "Buzz Event", "reference_name": str(event_name)},
			],
			pluck="email",
		)
		unsub_set = {email.strip().lower() for email in unsub if email}
		recipients = [email for email in guests if email.strip().lower() not in unsub_set]
		if not recipients:
			return
	doc = frappe.get_doc("Buzz Event", event_name)
	title = subject.format(doc.title)
	body = message.format(frappe.bold(escape_html(doc.title)), *message_args)
	if not body.lstrip().startswith("<"):
		body = f"<p>{body}</p>"
	# nosemgrep: frappe-ssti
	html = frappe.render_template(
		"buzz/templates/emails/message.html",
		{"title": title, "message": body, "event_doc": doc},
		is_path=True,
	)
	try:
		send_bulk_emails(
			recipients=recipients,
			subject=title,
			html=html,
			sender=None if essential else bulk_email_sender(),
			send_priority=1 if essential else 0,
			reference_doctype=None if essential else "Buzz Event",
			reference_name=None if essential else doc.name,
			auto_submitted="auto-generated",
			unsubscribe_method=None if essential else EVENT_UNSUBSCRIBE_METHOD,
			unsubscribe_params=None if essential else {"event": str(doc.name)},
			log_event=str(doc.name) if essential else None,
		)
	except Exception:
		frappe.log_error(title=f"Could not email: {title}")
