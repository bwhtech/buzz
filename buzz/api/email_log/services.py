from urllib.parse import parse_qs

import frappe
from frappe.database.utils import commit_after_response
from frappe.utils import get_imaginary_pixel_response

from buzz.api.comments.services import EMAIL_RECIPIENTS
from buzz.api.community_communications.services import ensure_team_access
from buzz.api.email_log.schemas import AnnouncementEmails, EmailLogItem, EmailStats
from buzz.api.events.services import ensure_event_team_access
from buzz.api.exceptions import ResourceNotFound
from buzz.email_log import (
	DOCTYPE,
	LOGGED_DOCTYPES,
	SIGNED_QUERY_MARKER,
	bare_address,
	email_stats,
	mark_opened,
)
from buzz.emails import verify_signed_query
from buzz.permissions import has_section_permission

MAX_PAGE_LENGTH = 100
ITEM_FIELDS = list(EmailLogItem.model_fields)


def sponsor_contact_emails(enquiry: str) -> list[str]:
	email = frappe.get_doc("Sponsorship Enquiry", enquiry).contact_recipient
	return [email] if email else []


PERSON_EMAILS = {**EMAIL_RECIPIENTS, "Sponsorship Enquiry": sponsor_contact_emails}


def announcement_emails(
	doctype: str, name: str, status: str | None, search: str | None, page: int, page_length: int
) -> AnnouncementEmails:
	ensure_announcement_access(doctype, name)
	filters = {"reference_doctype": doctype, "reference_name": name}
	if status:
		filters["status"] = status
	if search:
		filters["recipient"] = ["like", f"%{search.strip()}%"]
	page_length = min(max(page_length, 1), MAX_PAGE_LENGTH)
	rows = frappe.get_all(
		DOCTYPE,
		filters=filters,
		fields=ITEM_FIELDS,
		order_by="recipient asc, name asc",
		limit_start=(max(page, 1) - 1) * page_length,
		limit_page_length=page_length,
	)
	return AnnouncementEmails(stats=EmailStats(**email_stats(doctype, name)), emails=items_of(rows))


def ensure_announcement_access(doctype: str, name: str) -> None:
	if doctype == "Event Communication":
		ensure_event_team_access(event_of(doctype, name), "communications")
	elif doctype == "Community Communication" and (team := frappe.db.get_value(doctype, name, "team")):
		ensure_team_access(team, "read")
	else:
		ResourceNotFound.throw()


def event_of(doctype: str, name: str) -> str:
	event = frappe.db.get_value(doctype, name, "event")
	if not event:
		ResourceNotFound.throw()
	return str(event)


def person_emails(doctype: str, name: str) -> list[EmailLogItem]:
	if doctype not in PERSON_EMAILS:
		ResourceNotFound.throw()
	event = event_of(doctype, name)
	team = ensure_event_team_access(event, LOGGED_DOCTYPES[doctype]).team or ""
	addresses = {bare_address(email) for email in PERSON_EMAILS[doctype](name)}
	if not addresses:
		return []
	# A guest may also be a speaker, whose emails a collaborator on guests must not see.
	readable = [
		logged
		for logged, section in LOGGED_DOCTYPES.items()
		if section and has_section_permission(event, section, "read", team=team)
	]
	rows = frappe.get_all(
		DOCTYPE,
		filters={
			"event": event,
			"recipient": ["in", list(addresses)],
			"reference_doctype": ["in", readable],
		},
		fields=ITEM_FIELDS,
		order_by="creation desc, name desc",
		limit_page_length=MAX_PAGE_LENGTH,
	)
	return items_of(rows)


def items_of(rows: list[frappe._dict]) -> list[EmailLogItem]:
	subjects = announcement_subjects(rows)
	return [
		EmailLogItem(
			**{**row, "subject": row.subject or subjects.get((row.reference_doctype, row.reference_name), "")}
		)
		for row in rows
	]


def announcement_subjects(rows: list[frappe._dict]) -> dict[tuple[str, str], str]:
	names = {(row.reference_doctype, row.reference_name) for row in rows if not row.subject}
	return {(doctype, name): announcement_subject(doctype, name) for doctype, name in names}


def announcement_subject(doctype: str, name: str) -> str:
	if doctype not in ("Event Communication", "Community Communication"):
		return ""
	row = frappe.db.get_value(doctype, name, ["subject", "event"], as_dict=True)
	if not row:
		return ""
	return row.subject or frappe.db.get_value("Buzz Event", str(row.event), "title") or ""


def track_open() -> None:
	query = frappe.safe_decode(frappe.request.query_string)
	own_part, _, signed_part = query.partition(SIGNED_QUERY_MARKER)
	frappe.local.flags.signed_query_string = signed_part
	if verify_signed_query(allow_post=False):
		queue = parse_qs(own_part).get("queue", [""])[0]
		recipient = parse_qs(signed_part).get("recipient_email", [""])[0]
		# Frappe rolls back a GET request, so the open is saved after the response.
		commit_after_response(lambda: mark_opened(queue, recipient))
	# A refused link left a web page here.
	frappe.local.response.clear()
	frappe.local.response.update(get_imaginary_pixel_response())
