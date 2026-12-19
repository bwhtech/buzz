from datetime import datetime

import frappe
from frappe.query_builder import Criterion
from frappe.query_builder.functions import Count
from frappe.utils import escape_html, get_url, validate_email_address

from buzz.api.communications.exceptions import CannotSendCommunication, UnknownAudience
from buzz.api.communications.schemas import (
	CommunicationItem,
	EventCommunicationsResponse,
	RecipientCount,
)
from buzz.api.events.guest_zones import GuestConditions
from buzz.api.events.services import ensure_event_team_access, guest_filter_fields
from buzz.api.filters.conditions import ListConditions
from buzz.api.filters.schemas import FilterField
from buzz.api.proposals.services import proposal_filter_fields
from buzz.api.sponsorships.sponsors import sponsor_filter_fields
from buzz.api.teams.exceptions import CannotEditTeam
from buzz.permissions import can_manage_members, has_section_permission
from buzz.users import user_full_name, user_full_names

EVENT_UNSUBSCRIBE_METHOD = "/api/method/buzz.api.communications.email_unsubscribe"


def _exclude_suppressed_and_unsubscribed(query, email_col, event_id: str):
	suppressed = frappe.qb.DocType("Buzz Suppressed Email")
	suppressed_rows = frappe.qb.from_(suppressed).select(suppressed.email).where(suppressed.email.isnotnull())
	unsub = frappe.qb.DocType("Email Unsubscribe")
	unsub_rows = (
		frappe.qb.from_(unsub)
		.select(unsub.email)
		.where(
			unsub.email.isnotnull()
			& (
				(unsub.global_unsubscribe == 1)
				| ((unsub.reference_doctype == "Buzz Event") & (unsub.reference_name == str(event_id)))
			)
		)
	)
	return query.where(email_col.notin(suppressed_rows) & email_col.notin(unsub_rows))


def _recipient_query(event: str, audience: str, filters: str | None, *, count_only: bool = False):
	event_id = str(event)
	if audience == "Guests":
		fields, answer_parents = guest_filter_fields(event_id)
		ticket = frappe.qb.DocType("Event Ticket")
		standard_filters, extra_criteria = GuestConditions(
			event_id, fields, answer_parents
		).split_qb_criteria(filters, ticket)
		select_fields = [Count(ticket.attendee_email).distinct()] if count_only else ["attendee_email"]
		query = frappe.qb.get_query(
			"Event Ticket",
			fields=select_fields,
			filters=[
				["event", "=", event_id],
				["docstatus", "=", 1],
				["attendee_email", "is", "set"],
				*standard_filters,
			],
			distinct=not count_only,
			order_by=None if count_only else "attendee_email asc",
			ignore_permissions=True,
		)
		if extra_criteria:
			query = query.where(Criterion.all(extra_criteria))
		return _exclude_suppressed_and_unsubscribed(query, ticket.attendee_email, event_id)

	if audience == "Speakers":
		proposal = frappe.qb.DocType("Talk Proposal")
		speaker = frappe.qb.DocType("Proposal Speaker")
		standard_filters, extra_criteria = ListConditions(
			"Talk Proposal", proposal_filter_fields(event_id), event=event_id
		).split_qb_criteria(filters, proposal)
		query = (
			frappe.qb.get_query(
				"Talk Proposal",
				fields=[Count(speaker.email).distinct()] if count_only else [speaker.email],
				filters=[["event", "=", event_id], *standard_filters],
				distinct=not count_only,
				ignore_permissions=True,
			)
			.join(speaker)
			.on(speaker.parent == proposal.name)
			.where(
				Criterion.all(
					[
						speaker.parenttype == "Talk Proposal",
						speaker.email.isnotnull(),
						speaker.email != "",
						*extra_criteria,
					]
				)
			)
		)
		if not count_only:
			query = query.orderby(speaker.email)
		return _exclude_suppressed_and_unsubscribed(query, speaker.email, event_id)

	if audience == "Sponsors":
		sponsor = frappe.qb.DocType("Event Sponsor")
		standard_filters, extra_criteria = ListConditions(
			"Event Sponsor", sponsor_filter_fields(event_id)
		).split_qb_criteria(filters, sponsor)
		select_fields = [Count(sponsor.contact_email).distinct()] if count_only else ["contact_email"]
		query = frappe.qb.get_query(
			"Event Sponsor",
			fields=select_fields,
			filters=[["event", "=", event_id], ["contact_email", "is", "set"], *standard_filters],
			distinct=not count_only,
			order_by=None if count_only else "contact_email asc",
			ignore_permissions=True,
		)
		if extra_criteria:
			query = query.where(Criterion.all(extra_criteria))
		return _exclude_suppressed_and_unsubscribed(query, sponsor.contact_email, event_id)

	UnknownAudience.throw(audience=audience)


def recipients_of(event: str, audience: str, filters: str | None) -> list[str]:
	"""Each address once, whichever audience it comes from."""
	return _recipient_query(event, audience, filters).run(pluck=True)


def filter_fields_by_audience(event: str, team: str | None = None) -> dict[str, list[FilterField]]:
	"""The same filters each audience's own list page offers."""
	return {
		"Guests": guest_filter_fields(event)[0],
		"Speakers": proposal_filter_fields(event),
		"Sponsors": sponsor_filter_fields(event, team=team),
	}


def count_recipients(event: str, audience: str, filters: str | None):
	ensure_event_team_access(event, "communications")
	rows = _recipient_query(event, audience, filters, count_only=True).run()
	return RecipientCount(count=rows[0][0] if rows else 0)


def team_of(event: str) -> str:
	return frappe.get_cached_value("Buzz Event", str(event), "team")


def send_communication(
	event: str,
	audience: str,
	message: str,
	subject: str,
	filters: str,
	scheduled_at: datetime | None,
) -> CommunicationItem:
	"""Insert the record; its controller resolves the recipients and hands them to sendmail."""
	event_doc = ensure_event_team_access(event, "communications")
	if not has_section_permission(
		event, "communications", "write", frappe.session.user, team=event_doc.team or ""
	):
		CannotSendCommunication.throw()

	doc = frappe.get_doc(
		{
			"doctype": "Event Communication",
			"event": event,
			"audience": audience,
			"filters": filters,
			"subject": subject,
			"message": message,
			"scheduled_at": scheduled_at,
		}
	).insert(ignore_permissions=True)
	return item_of(doc.as_dict(), sent_by=user_full_name(doc.owner))


def item_of(row, sent_by: str) -> CommunicationItem:
	return CommunicationItem(
		name=row.name,
		audience=row.audience,
		filters=row.filters or "",
		subject=row.subject or "",
		message=row.message or "",
		recipient_count=row.recipient_count or 0,
		scheduled_at=row.scheduled_at,
		sent_by=sent_by,
		creation=row.creation,
	)


def event_communications(event: str) -> EventCommunicationsResponse:
	doc = ensure_event_team_access(event, "communications")
	event_id = str(doc.name)
	team = doc.team or ""
	rows = frappe.get_all(
		"Event Communication",
		filters={"event": event_id},
		fields=[
			"name",
			"audience",
			"filters",
			"subject",
			"message",
			"recipient_count",
			"scheduled_at",
			"owner",
			"creation",
		],
		order_by="creation desc, name desc",
		ignore_permissions=True,
	)
	full_names = user_full_names(row.owner for row in rows)
	settings = frappe.get_cached_doc("Buzz Team Settings", team)
	return EventCommunicationsResponse(
		title=doc.title,
		can_write=has_section_permission(event_id, "communications", "write", frappe.session.user, team=team),
		can_edit_settings=can_manage_members(team),
		support_email=settings.support_email or None,
		filter_fields=filter_fields_by_audience(event_id, team=team),
		communications=[item_of(row, full_names.get(row.owner) or row.owner or "") for row in rows],
	)


def update_support_email(event: str, support_email: str) -> None:
	doc = ensure_event_team_access(event, "communications")
	team = doc.team or ""
	if not can_manage_members(team):
		CannotEditTeam.throw()
	update_team_support_email(team, support_email)


def update_team_support_email(team: str, support_email: str) -> None:
	support_email = support_email.strip()
	if support_email:
		validate_email_address(support_email, throw=True)
	frappe.db.set_value("Buzz Team Settings", team, "support_email", support_email or None)
	frappe.clear_document_cache("Buzz Team Settings", team)


def email_unsubscribe(event: str, email: str) -> None:
	"""Unsubscribe `email` from non-essential updates/communications for `event`."""
	address = email.strip().lower()
	existing = frappe.db.exists(
		"Email Unsubscribe",
		{"email": address, "reference_doctype": "Buzz Event", "reference_name": str(event)},
	)
	if not existing:
		try:
			frappe.get_doc(
				{
					"doctype": "Email Unsubscribe",
					"email": address,
					"reference_doctype": "Buzz Event",
					"reference_name": str(event),
				}
			).insert(ignore_permissions=True)
		except frappe.DuplicateEntryError:
			frappe.clear_last_message()
	if not frappe.in_test:
		frappe.db.commit()  # nosemgrep: frappe-manual-commit
	request = getattr(frappe.local, "request", None)
	if getattr(request, "method", "GET") == "POST":
		frappe.response["message"] = "ok"
		return
	event_title = escape_html(frappe.db.get_value("Buzz Event", str(event), "title") or str(event))
	manage_link = f'<a href="{get_url("/b/manage/events")}">{frappe._("My tickets")}</a>'
	frappe.respond_as_web_page(
		frappe._("Unsubscribed"),
		frappe._("You will get no more update emails for {0}. Visit {1} for your tickets.").format(
			frappe.bold(event_title), manage_link
		),
		indicator_color="green",
	)
