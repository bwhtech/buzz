import frappe
from frappe import _
from frappe.query_builder import Case, Order
from frappe.query_builder.functions import Coalesce, Count, NullIf, Trim

from buzz.api.events.services import ensure_event_team_access
from buzz.api.filters.conditions import form_questions_by_doctype
from buzz.api.forms.answers import LAYOUT_TYPES
from buzz.events.doctype.buzz_form.form_types import ATTENDEE_FORM_DOCTYPE, REGISTRATION_FORM_DOCTYPE

UNANSWERED = "Not answered"


def get_registration_breakdown(event: str, question: str) -> dict:
	"""Confirmed tickets counted by their answer to one registration question.

	A ticket's own answer wins over its booking's; blank answers count as unanswered,
	which sorts last after the most common answers.
	"""
	event_id = str(ensure_event_team_access(event, "guests").name)
	ensure_custom_question(event_id, question)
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


def ensure_custom_question(event: str, question: str) -> None:
	"""Answers are stored only for custom questions; a standard field would count everyone as unanswered."""
	forms = form_questions_by_doctype(event, (REGISTRATION_FORM_DOCTYPE, ATTENDEE_FORM_DOCTYPE))
	# Contact questions would list every guest's email or phone number in one result.
	fieldnames = [
		row.fieldname
		for rows in forms.values()
		for row in rows
		if row.fieldtype not in LAYOUT_TYPES and row.fieldtype not in ("Email", "Phone")
	]
	if question not in fieldnames:
		frappe.throw(
			_("{0} cannot be broken down. Pick a custom registration question: {1}").format(
				question, ", ".join(fieldnames) or _("none (this event has no custom questions)")
			)
		)
