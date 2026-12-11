import json
from collections import Counter

import frappe
from frappe.mcp.tools import DocumentName, ToolArguments
from pydantic import Field

from buzz.api.events.services import ensure_event_team_access
from buzz.api.sponsorships.enquiries import event_enquiries
from buzz.api.sponsorships.services import SponsorshipService
from buzz.mcp.tools import PageArguments, read_only_tool, write_tool

UNANSWERED = "Not answered"


class EnquiriesArguments(PageArguments):
	event: DocumentName = Field(description="The event name from list_my_events")
	search: str | None = Field(default=None, description="Matches the company name")
	filters: str | None = Field(
		default=None, description='JSON list of [field, operator, value], such as [["status", "=", "New"]]'
	)


class PaymentLinkArguments(ToolArguments):
	enquiry: str = Field(min_length=1, description="An enquiry name from list_my_sponsorship_enquiries")
	tier: str = Field(min_length=1, description="The sponsorship tier to pay for, from the same list")
	currency: str | None = Field(
		default=None, min_length=3, max_length=3, description="Default: the tier's first price"
	)


class BreakdownArguments(ToolArguments):
	event: DocumentName = Field(description="The event name from list_my_events")
	question: str = Field(
		min_length=1,
		description="A registration or attendee question fieldname from get_form, such as company",
	)


def list_sponsorship_enquiries(
	event: str, search: str | None, filters: str | None, start: int, limit: int
) -> dict:
	page = event_enquiries(event, search, filters, "desc", start, limit).__json__()
	return {**page, "event": event, "event_title": frappe.db.get_value("Buzz Event", event, "title")}


def create_sponsorship_payment_link(enquiry: str, tier: str, currency: str | None) -> dict:
	"""The checkout link, with what it charges for, so the user sees the amount before paying."""
	url = SponsorshipService(enquiry).payment_link(tier, None, currency)
	tier_doc = frappe.get_cached_doc("Sponsorship Tier", tier)
	price = tier_doc.price_for(currency)
	return {
		"enquiry": enquiry,
		"company_name": frappe.db.get_value("Sponsorship Enquiry", enquiry, "company_name"),
		"event_title": frappe.db.get_value("Buzz Event", tier_doc.event, "title"),
		"tier": tier,
		"tier_title": tier_doc.title,
		"amount": price.price,
		"currency": price.currency,
		"url": url,
	}


def get_registration_breakdown(event: str, question: str) -> dict:
	"""Confirmed attendees counted by their answer to one registration question."""
	event_id = str(ensure_event_team_access(event, "guests").name)
	attendee = frappe.qb.DocType("Event Booking Attendee")
	booking = frappe.qb.DocType("Event Booking")
	rows = (
		frappe.qb.from_(attendee)
		.join(booking)
		.on(booking.name == attendee.parent)
		.select(attendee.custom_fields, attendee.parent)
		.where((booking.event == event_id) & (booking.docstatus == 1))
		.run(as_dict=True)
	)
	booking_answers = booking_answers_for(question, {row.parent for row in rows})
	counts = Counter(answer_of(row, question, booking_answers) for row in rows)
	# Most common first; the attendees who skipped the question go last.
	ranked = sorted(counts.items(), key=lambda item: (item[0] == UNANSWERED, -item[1]))
	groups = [{"answer": answer, "count": count} for answer, count in ranked]
	return {"event": event_id, "question": question, "total": len(rows), "groups": groups}


def booking_answers_for(question: str, bookings: set[str]) -> dict[str, str]:
	"""Answers asked once per booking live in its Additional Field rows."""
	if not bookings:
		return {}
	rows = frappe.get_all(
		"Additional Field",
		filters={"parenttype": "Event Booking", "parent": ["in", list(bookings)], "fieldname": question},
		fields=["parent", "value"],
	)
	return {row.parent: row.value for row in rows}


def answer_of(row: dict, question: str, booking_answers: dict[str, str]) -> str:
	"""The attendee's own answer, else the booking's."""
	for value in (parse_answers(row.custom_fields).get(question), booking_answers.get(row.parent)):
		if value not in (None, ""):
			return str(value).strip()
	return UNANSWERED


def parse_answers(stored) -> dict:
	if isinstance(stored, dict):
		return stored
	try:
		answers = json.loads(stored or "{}")
	except ValueError:
		return {}
	return answers if isinstance(answers, dict) else {}


LIST_SPONSORSHIP_ENQUIRIES = read_only_tool(
	name="list_sponsorship_enquiries",
	description=(
		"One page of an event's sponsorship enquiries, newest first, with company, tier, price and status. "
		"event: the event name from list_my_events."
	),
	arguments=EnquiriesArguments,
	handler=list_sponsorship_enquiries,
)

GET_REGISTRATION_BREAKDOWN = read_only_tool(
	name="get_registration_breakdown",
	description=(
		"Count an event's confirmed attendees by their answer to one registration question, such as "
		"company or city. question: a fieldname from get_form."
	),
	arguments=BreakdownArguments,
	handler=get_registration_breakdown,
)

CREATE_SPONSORSHIP_PAYMENT_LINK = write_tool(
	name="create_sponsorship_payment_link",
	description=(
		"Open a checkout for the user's own approved sponsorship enquiry and return its payment link "
		"and amount. Confirm the tier and amount with the user first."
	),
	arguments=PaymentLinkArguments,
	handler=create_sponsorship_payment_link,
	open_world=True,
)

SPONSOR_READ_TOOLS = (LIST_SPONSORSHIP_ENQUIRIES, GET_REGISTRATION_BREAKDOWN)
APPLICANT_TOOLS = (CREATE_SPONSORSHIP_PAYMENT_LINK,)
