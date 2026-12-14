import frappe
from frappe.mcp.tools import DocumentName, ToolArguments
from frappe.query_builder import Case, Order
from frappe.query_builder.functions import Coalesce, Count, NullIf, Trim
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
	return {**page, "event": event, "event_title": frappe.get_cached_value("Buzz Event", str(event), "title")}


def create_sponsorship_payment_link(enquiry: str, tier: str, currency: str | None) -> dict:
	"""The checkout link, with what it charges for, so the user sees the amount before paying."""
	service = SponsorshipService(enquiry)
	url = service.payment_link(tier, None, currency)
	tier_doc = frappe.get_cached_doc("Sponsorship Tier", tier)
	price = tier_doc.price_for(currency)
	return {
		"enquiry": enquiry,
		"company_name": service.enquiry.company_name,
		"event_title": frappe.get_cached_value("Buzz Event", str(tier_doc.event), "title"),
		"tier": tier,
		"tier_title": tier_doc.title,
		"amount": price.price,
		"currency": price.currency,
		"url": url,
	}


def get_registration_breakdown(event: str, question: str) -> dict:
	"""Confirmed tickets counted by their answer to one registration question.

	A ticket's own answer wins over its booking's; blank answers count as unanswered,
	which sorts last after the most common answers.
	"""
	event_id = str(ensure_event_team_access(event, "guests").name)
	ticket = frappe.qb.DocType("Event Ticket")
	tf = frappe.qb.DocType("Additional Field").as_("tf")
	bf = frappe.qb.DocType("Additional Field").as_("bf")

	ticket_value = (
		frappe.qb.from_(tf)
		.select(tf.value)
		.where((tf.parenttype == "Event Ticket") & (tf.parent == ticket.name) & (tf.fieldname == question))
		.limit(1)
	)
	booking_value = (
		frappe.qb.from_(bf)
		.select(bf.value)
		.where(
			(bf.parenttype == "Event Booking") & (bf.parent == ticket.booking) & (bf.fieldname == question)
		)
		.limit(1)
	)
	answer = Coalesce(NullIf(Trim(ticket_value), ""), NullIf(Trim(booking_value), ""), UNANSWERED)
	answered = (
		frappe.qb.from_(ticket)
		.select(answer.as_("answer"))
		.where((ticket.event == event_id) & (ticket.docstatus == 1))
	)
	count = Count("*")
	rows = (
		frappe.qb.from_(answered)
		.select(answered.answer, count.as_("count"))
		.groupby(answered.answer)
		.orderby(Case().when(answered.answer == UNANSWERED, 1).else_(0), order=Order.asc)
		.orderby(count, order=Order.desc)
		.orderby(answered.answer, order=Order.asc)
	).run(as_dict=True)
	groups = [{"answer": row.answer, "count": row.count} for row in rows]
	total = sum(row.count for row in rows)
	return {"event": event_id, "question": question, "total": total, "groups": groups}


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
