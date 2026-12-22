from typing import Literal

import frappe
from frappe.mcp.tools import DocumentName, ToolArguments
from frappe.utils import add_days, getdate
from pydantic import Field, model_validator

from buzz.api.booking.requests import get_requests
from buzz.api.communications.services import count_recipients
from buzz.api.events import (
	get_event_coupons,
	get_event_guests,
	get_event_registration_trend,
	get_event_ticket_types,
)
from buzz.api.events.analytics import get_registration_breakdown
from buzz.api.events.exceptions import CannotManageEvent
from buzz.api.forms.manage import get_form, list_event_forms, resolve_form_name
from buzz.api.maps.venues import find_venues
from buzz.api.proposals import get_event_proposals
from buzz.api.schedule.services import get_event_schedule
from buzz.api.schemas import jsonify_value
from buzz.api.sponsorships.enquiries import event_enquiries
from buzz.api.tickets.exceptions import TicketNotFound
from buzz.api.transactions import get_transaction_summary
from buzz.mcp.registry import lists_tool
from buzz.mcp.schemas import Guest, GuestPage, ProposalPage, RequestRow
from buzz.mcp.tools import Audience, FormType, PageArguments, only, read_only_tool, require
from buzz.mcp.tools.events import event_overview
from buzz.permissions import has_section_permission

COMMON_VIEW_FIELDS = frozenset({"event", "view"})
VIEW_ALLOWED = {
	"overview": COMMON_VIEW_FIELDS,
	"tickets": COMMON_VIEW_FIELDS,
	"coupons": COMMON_VIEW_FIELDS,
	"schedule": COMMON_VIEW_FIELDS,
	"sales": COMMON_VIEW_FIELDS,
	"form": COMMON_VIEW_FIELDS | {"form", "form_type"},
	"trend": COMMON_VIEW_FIELDS | {"days"},
	"breakdown": COMMON_VIEW_FIELDS | {"question"},
	"sponsors": COMMON_VIEW_FIELDS | {"search", "filters", "start", "limit"},
	"announcement_preview": COMMON_VIEW_FIELDS | {"audience", "filters", "subject", "message"},
}

PAGED_SEARCH_RECORDS = frozenset({"resource", "event", "search", "start", "limit"})
EVENT_PAGED_RECORDS = frozenset({"resource", "event", "start", "limit"})
CONTACT_FIELDTYPES = ("Email", "Phone")
RECORD_ALLOWED = {
	"guests": PAGED_SEARCH_RECORDS,
	"proposals": PAGED_SEARCH_RECORDS,
	"approval_requests": EVENT_PAGED_RECORDS,
	"waitlist_requests": EVENT_PAGED_RECORDS,
	"guest": frozenset({"resource", "event", "id"}),
	"forms": frozenset({"resource", "event"}),
}


class EventViewArguments(PageArguments):
	event: DocumentName = Field(description="An event name from get_my_buzz(resource='events').")
	view: Literal[
		"overview",
		"tickets",
		"coupons",
		"form",
		"schedule",
		"sales",
		"trend",
		"breakdown",
		"sponsors",
		"announcement_preview",
	]
	form: str | None = Field(default=None, min_length=1, description="A Buzz Form name, for view='form'.")
	form_type: FormType | None = Field(default=None, description="Form type to look up, for view='form'.")
	days: int = Field(default=14, ge=2, le=90, description="Lookback days, for view='trend'.")
	question: str | None = Field(
		default=None, min_length=1, description="Question fieldname, for view='breakdown'."
	)
	search: str | None = Field(default=None, description="Company search query, for view='sponsors'.")
	filters: str | None = Field(
		default=None,
		description="JSON list of [field, operator, value] filters, for view='sponsors' or 'announcement_preview'.",
	)
	audience: Audience | None = Field(
		default=None, description="Target audience, for view='announcement_preview'."
	)
	subject: str | None = Field(
		default=None, description="Draft subject shown with the recipient count on announcement_preview."
	)
	message: str | None = Field(
		default=None,
		description="Draft Markdown message shown with the recipient count on announcement_preview.",
	)

	@model_validator(mode="after")
	def validate_view(self):
		only(self, VIEW_ALLOWED[self.view], self.view)
		if self.view == "form":
			require(bool(self.form) ^ bool(self.form_type), "Pass either form or form_type when view is form")
		elif self.view == "breakdown":
			require(bool(self.question), "question is required when view is breakdown")
		elif self.view == "announcement_preview":
			require(self.audience is not None, "audience is required when view is announcement_preview")
		return self


class EventRecordsArguments(PageArguments):
	resource: Literal[
		"guests",
		"guest",
		"approval_requests",
		"waitlist_requests",
		"proposals",
		"forms",
	]
	event: DocumentName = Field(description="Event name from get_my_buzz(resource='events').")
	id: str | None = Field(
		default=None,
		min_length=1,
		description="Guest ticket name from list_event_records(resource='guests'), for resource='guest'.",
	)
	search: str | None = Field(
		default=None,
		description="Search term for guests or proposals.",
	)

	@model_validator(mode="after")
	def validate_resource(self):
		only(self, RECORD_ALLOWED[self.resource], self.resource)
		if self.resource == "guest":
			require(bool(self.id), "id is required when resource is guest")
		return self


def get_event_view(
	event: str,
	view: str,
	form: str | None,
	form_type: str | None,
	days: int,
	question: str | None,
	search: str | None,
	filters: str | None,
	audience: str | None,
	subject: str | None,
	message: str | None,
	start: int,
	limit: int,
) -> dict:
	if view == "overview":
		return event_overview(event)
	if view == "tickets":
		return jsonify_value(get_event_ticket_types(event))
	if view == "coupons":
		return jsonify_value(get_event_coupons(event))
	if view == "schedule":
		return jsonify_value(get_event_schedule(event))
	if view == "form":
		form_name = form or resolve_form_name(event, form_type, "read")
		detail = get_form(form_name)
		if detail["event"] != str(event):
			CannotManageEvent.throw()
		return detail
	if view == "sales":
		return jsonify_value(get_transaction_summary(event))
	if view == "trend":
		return registration_trend(event, days)
	if view == "breakdown":
		return get_registration_breakdown(event, question)
	if view == "sponsors":
		page = jsonify_value(event_enquiries(event, search, filters, "desc", start, limit))
		return {
			**page,
			"event": str(event),
			"event_title": frappe.get_cached_value("Buzz Event", str(event), "title"),
		}
	return {
		**jsonify_value(count_recipients(event, audience, filters)),
		"event": str(event),
		"audience": audience,
		"filters": filters,
		"subject": subject,
		"message": message,
		"can_send": lists_tool("send_announcement")
		and has_section_permission(event, "communications", "write", frappe.session.user),
	}


def registration_trend(event: str, days: int) -> dict:
	"""Only days with registrations; the card fills the quiet days from since and days."""
	trend = jsonify_value(get_event_registration_trend(event, days=days))
	return {
		**trend,
		"per_day": [row for row in trend["per_day"] if row["count"]],
		"since": str(add_days(getdate(), 1 - days)),
		"days": days,
	}


def list_event_records(
	resource: str,
	event: str,
	id: str | None,
	search: str | None,
	start: int,
	limit: int,
) -> dict:
	# Contact details stay out of bulk lists; resource="guest" returns them for one guest at a time.
	if resource == "guests":
		return GuestPage.shape(get_event_guests(event, search=search, start=start, limit=limit))
	if resource == "guest":
		guests = get_event_guests(event, name=id).guests
		if not guests:
			TicketNotFound.throw()
		return Guest.shape(guests[0])
	if resource in ("approval_requests", "waitlist_requests"):
		request_type = "Approval" if resource == "approval_requests" else "Waitlist"
		rows = get_requests(event, request_type)
		page = without_contact_answers([RequestRow.shape(row) for row in rows[start : start + limit]])
		return {"requests": page, "total": len(rows), "has_next_page": start + limit < len(rows)}
	if resource == "proposals":
		return ProposalPage.shape(get_event_proposals(event, search=search, start=start, limit=limit))
	return {"forms": list_event_forms(event)}


def without_contact_answers(rows: list[dict]) -> list[dict]:
	"""Emails and phone numbers typed into form questions stay out of bulk lists too."""
	contact = frappe.get_all(
		"Additional Field",
		filters={
			"parenttype": "Event Booking",
			"parent": ("in", [row["name"] for row in rows] or [""]),
			"fieldtype": ("in", CONTACT_FIELDTYPES),
		},
		fields=["parent", "label"],
	)
	hidden = {(answer.parent, answer.label) for answer in contact}
	for row in rows:
		row["answers"] = [answer for answer in row["answers"] if (row["name"], answer["label"]) not in hidden]
	return rows


class FindVenuesArguments(ToolArguments):
	team: str = Field(min_length=1, description="Team name from get_my_buzz(resource='teams').")
	search: str | None = Field(
		default=None,
		description="Venue name, address or city. Searches saved venues, and Google Places when enabled.",
	)


def find_team_venues(team: str, search: str | None) -> dict:
	return find_venues(team, query=search)


GET_EVENT_VIEW = read_only_tool(
	name="get_event_view",
	description=(
		"Inspect one view of an event: overview, ticket tiers and add-ons, coupons, form questions, "
		"schedule with tracks and accepted talks, sales, registration trend, answer breakdown, "
		"sponsorship enquiries, or an announcement's recipient count."
	),
	arguments=EventViewArguments,
	handler=get_event_view,
)

LIST_EVENT_RECORDS = read_only_tool(
	name="list_event_records",
	description=(
		"List an event's guests, approval or waitlist requests, talk proposals or forms, "
		"or look up one guest with email via resource='guest'. Bulk lists omit email addresses."
	),
	arguments=EventRecordsArguments,
	handler=list_event_records,
)

FIND_VENUES = read_only_tool(
	name="find_venues",
	description=(
		"Find a venue or location for a team's event: lists the team's saved venues and, when "
		"Google Places is enabled, matching places. Use before manage_event to set or create a venue."
	),
	arguments=FindVenuesArguments,
	handler=find_team_venues,
	open_world=True,
)

ORGANIZER_READ_TOOLS = (GET_EVENT_VIEW, LIST_EVENT_RECORDS, FIND_VENUES)
