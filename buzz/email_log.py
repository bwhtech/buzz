"""Who each guest-facing email went to, and what became of it.

Frappe deletes its Email Queue after 30 days, so a `Buzz Email Log` row per recipient outlives it.
"""

import json
from collections import defaultdict
from contextlib import contextmanager
from email import policy
from email.parser import HeaderParser

import frappe
from frappe.core.doctype.communication.email import update_communication_as_read
from frappe.query_builder.functions import Count
from frappe.utils import create_batch, now_datetime, parse_addr

from buzz.permissions import DOCTYPE_SECTION
from buzz.playground import is_playground

DOCTYPE = "Buzz Email Log"
RETENTION_DAYS = 90
ANNOUNCEMENT_DOCTYPES = ("Event Communication", "Community Communication")
# Emails about these are logged, with the event section that may read them. A community's
# announcement belongs to its team, not to an event.
LOGGED_DOCTYPES = {
	doctype: DOCTYPE_SECTION.get(doctype)
	for doctype in (
		*ANNOUNCEMENT_DOCTYPES,
		"Buzz Event",
		"Event Ticket",
		"Event Booking",
		"Talk Proposal",
		"Sponsorship Enquiry",
	)
}
UNSENT_STATUSES = ("Queued", "Failed")
TRACK_OPEN_URL = "/api/method/buzz.api.email_log.track_open"
# Splits our own parameter from the signed ones Frappe appends after a "?".
SIGNED_QUERY_MARKER = "&signed=?"
UPDATE_BATCH_SIZE = 1000


def bare_address(address: str | None) -> str:
	return (parse_addr(address or "")[1] or address or "").strip().lower()


@contextmanager
def without_email_log():
	"""For emails to the team about a logged record, which are not emails to its guest or speaker."""
	previous, frappe.flags.skip_email_log = frappe.flags.skip_email_log, True
	try:
		yield
	finally:
		frappe.flags.skip_email_log = previous


def log_queued_email(queue, method=None) -> None:
	if frappe.flags.skip_email_log:
		return
	if queue.reference_doctype in LOGGED_DOCTYPES and queue.reference_name:
		log_email(queue, queue.reference_doctype, queue.reference_name)


def log_email(queue, reference_doctype: str, reference_name: str) -> None:
	"""A failure to log is reported but never stops the email."""
	frappe.db.savepoint("buzz_email_log")
	try:
		insert_logs(queue, reference_doctype, str(reference_name))
		marker = SIGNED_QUERY_MARKER.removesuffix("?")
		queue.db_set(
			"email_read_tracker_url", f"{TRACK_OPEN_URL}?queue={queue.name}{marker}", update_modified=False
		)
	except Exception:
		frappe.db.rollback(save_point="buzz_email_log")
		frappe.log_error("Could not log an email", reference_doctype="Email Queue", reference_name=queue.name)


def insert_logs(queue, reference_doctype: str, reference_name: str) -> None:
	values = {
		"doctype": DOCTYPE,
		"subject": None if reference_doctype in ANNOUNCEMENT_DOCTYPES else subject_of(queue.message),
		"event": event_of_reference(reference_doctype, reference_name),
		"reference_doctype": reference_doctype,
		"reference_name": reference_name,
		"email_queue": queue.name,
	}
	for recipient in sorted(recipients_of(queue)):
		frappe.get_doc({**values, "recipient": recipient}).insert(ignore_permissions=True, ignore_links=True)


def recipients_of(queue) -> set[str]:
	"""Leaves out the archive address an Email Account copies on every email."""
	recipients = {bare_address(row.recipient) for row in queue.recipients}
	always_bcc = queue.email_account and frappe.db.get_value(
		"Email Account", queue.email_account, "always_bcc", cache=True
	)
	return recipients - {bare_address(always_bcc)} or recipients


def subject_of(message: str | None) -> str:
	headers = HeaderParser(policy=policy.default).parsestr(message or "", headersonly=True)
	return str(headers["Subject"] or "")[:140]


def event_of_reference(doctype: str, name: str) -> str | None:
	if doctype == "Buzz Event":
		return name
	# A community may announce another team's event, and that team must not see its emails.
	if doctype == "Community Communication":
		return None
	event = frappe.db.get_value(doctype, name, "event", cache=True)
	return str(event) if event else None


def sync_statuses() -> None:
	"""Copies what Frappe's queue did with each email. The queue writes its statuses straight to the
	database, so no document hook sees them."""
	sent, failed = [], defaultdict(list)
	# The playground cancels a queued email once it has put a copy in the inbox.
	cancelled_is_sent = is_playground()
	for row in changed_in_queue():
		if bare_address(row.queue_recipient) != row.recipient:
			continue
		if row.recipient_status == "Sent" or (cancelled_is_sent and row.queue_status == "Cancelled"):
			sent.append(row.name)
		else:
			failed[last_line(row.queue_error)].append(row.name)

	set_unsent_status(sent, "Sent", None)
	for error, names in failed.items():
		set_unsent_status(names, "Failed", error)
	set_unsent_status(
		removed_from_queue(), "Failed", frappe._("Removed from the email queue before it was sent")
	)


def changed_in_queue() -> list[frappe._dict]:
	log, queue = frappe.qb.DocType(DOCTYPE), frappe.qb.DocType("Email Queue")
	recipient = frappe.qb.DocType("Email Queue Recipient")
	return (
		frappe.qb.from_(log)
		.join(queue)
		.on(queue.name == log.email_queue)
		.join(recipient)
		.on(recipient.parent == queue.name)
		.select(
			log.name,
			log.recipient,
			recipient.recipient.as_("queue_recipient"),
			recipient.status.as_("recipient_status"),
			queue.status.as_("queue_status"),
			queue.error.as_("queue_error"),
		)
		.where(
			(log.status.isin(UNSENT_STATUSES) & (recipient.status == "Sent"))
			| ((log.status == "Queued") & queue.status.isin(["Error", "Cancelled"]))
		)
	).run(as_dict=True)


def removed_from_queue() -> list[int]:
	log, queue = frappe.qb.DocType(DOCTYPE), frappe.qb.DocType("Email Queue")
	return (
		frappe.qb.from_(log)
		.left_join(queue)
		.on(queue.name == log.email_queue)
		.select(log.name)
		.where((log.status == "Queued") & queue.name.isnull())
	).run(pluck=True)


def set_unsent_status(names: list[int], status: str, error: str | None) -> None:
	log = frappe.qb.DocType(DOCTYPE)
	for batch in create_batch(names, UPDATE_BATCH_SIZE):
		(
			frappe.qb.update(log)
			.set(log.status, status)
			.set(log.error, error)
			.set(log.modified, now_datetime())
			.where(log.name.isin(batch) & log.status.isin(UNSENT_STATUSES))
		).run()


def keep_scheduled_emails() -> None:
	"""Frappe deletes queued emails by age, unsent ones too, so an announcement scheduled further ahead
	would never go out. Run daily, this counts waiting emails as created today."""
	queue = frappe.qb.DocType("Email Queue")
	names = (
		frappe.qb.from_(queue)
		.select(queue.name)
		.where(
			(queue.status == "Not Sent")
			& (queue.send_after > now_datetime())
			& queue.reference_doctype.isin(list(LOGGED_DOCTYPES))
		)
	).run(pluck=True)
	for batch in create_batch(names, UPDATE_BATCH_SIZE):
		for doctype, fieldname in (
			("Email Queue", "name"),
			("Email Queue Recipient", "parent"),
			(DOCTYPE, "email_queue"),
		):
			table = frappe.qb.DocType(doctype)
			(
				frappe.qb.update(table)
				.set(table.creation, now_datetime())
				.where(table[fieldname].isin(batch))
			).run()


def last_line(traceback: str | None) -> str:
	lines = (traceback or "").strip().splitlines()
	return lines[-1].strip() if lines else ""


def mark_opened(queue: str, recipient: str) -> None:
	log = frappe.qb.DocType(DOCTYPE)
	(
		frappe.qb.update(log)
		.set(log.opened_at, now_datetime())
		.where(
			(log.email_queue == queue) & (log.recipient == bare_address(recipient)) & log.opened_at.isnull()
		)
	).run()
	# This image replaces the one Frappe adds to mark a Communication as read.
	if frappe.db.exists(DOCTYPE, {"email_queue": queue, "recipient": bare_address(recipient)}):
		update_communication_as_read(frappe.db.get_value("Email Queue", queue, "communication"))


def empty_stats() -> dict[str, int]:
	return dict.fromkeys(("total", "queued", "sent", "delivered", "opened", "bounced", "spam", "failed"), 0)


def count_logs(*criteria) -> dict[tuple[str, str], dict[str, int]]:
	"""Totals per record. `sent` counts every email that left, whatever happened to it next."""
	log = frappe.qb.DocType(DOCTYPE)
	query = (
		frappe.qb.from_(log)
		.select(log.reference_doctype, log.reference_name, log.status, Count("*"), Count(log.opened_at))
		.groupby(log.reference_doctype, log.reference_name, log.status)
	)
	for criterion in criteria:
		query = query.where(criterion)

	stats = defaultdict(empty_stats)
	for doctype, name, status, count, opened in query.run():
		record = stats[doctype, name]
		record["total"] += count
		record["opened"] += opened
		if status not in UNSENT_STATUSES:
			record["sent"] += count
		if status != "Sent":
			record[status.lower()] += count
	return stats


def email_stats(doctype: str, name: str) -> dict[str, int]:
	"""An announcement's totals, counting the logs already deleted."""
	log = frappe.qb.DocType(DOCTYPE)
	live = count_logs((log.reference_doctype == doctype) & (log.reference_name == name))
	return add_stats(deleted_stats(doctype, name), live[doctype, name])


def deleted_stats(doctype: str, name: str) -> dict[str, int]:
	return frappe.parse_json(frappe.db.get_value(doctype, name, "email_stats") or "{}")


def add_stats(*parts: dict[str, int]) -> dict[str, int]:
	return {key: sum(part.get(key, 0) for part in parts) for key in empty_stats()}


def keep_totals(cutoff) -> None:
	"""Adds the logs older than `cutoff` to their announcement's totals, before they are deleted."""
	log = frappe.qb.DocType(DOCTYPE)
	expiring = count_logs((log.creation < cutoff) & log.reference_doctype.isin(ANNOUNCEMENT_DOCTYPES))
	for (doctype, name), stats in expiring.items():
		totals = json.dumps(add_stats(deleted_stats(doctype, name), stats))
		frappe.db.set_value(doctype, name, "email_stats", totals, update_modified=False)
