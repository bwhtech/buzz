from typing import TYPE_CHECKING

import frappe
from frappe import _

from buzz.api.events.exceptions import CannotManageEvent
from buzz.api.events.services import get_event_doc, set_registration_state
from buzz.api.forms.exceptions import FormNotAvailable
from buzz.api.proposals.services import set_proposal_state
from buzz.events.doctype.buzz_form.form_types import (
	ATTENDEE_FORM_DOCTYPE,
	EVENT_FEEDBACK_FORM_DOCTYPE,
	REGISTRATION_FORM_DOCTYPE,
	SPONSORSHIP_FORM_DOCTYPE,
	TALK_PROPOSAL_FORM_DOCTYPE,
	event_form,
	form_type,
)
from buzz.permissions import form_section, has_section_permission

if TYPE_CHECKING:
	from buzz.events.doctype.buzz_form.buzz_form import BuzzForm

FORM_DOCTYPE_BY_TYPE = {
	"registration": REGISTRATION_FORM_DOCTYPE,
	"talk_proposal": TALK_PROPOSAL_FORM_DOCTYPE,
	"sponsorship": SPONSORSHIP_FORM_DOCTYPE,
	"feedback": EVENT_FEEDBACK_FORM_DOCTYPE,
}
ALL_FORM_DOCTYPES = {**FORM_DOCTYPE_BY_TYPE, "attendee": ATTENDEE_FORM_DOCTYPE}
FORM_SUMMARY_FIELDS = ("name", "form_doctype", "title", "route", "publish", "auto_close_at")
FORM_SETTING_FIELDS = (
	"title",
	"description",
	"auto_close_at",
	"closed_title",
	"closed_message",
	"success_title",
	"success_message",
	"submit_label",
	"redirect_url",
	"login_required",
)
QUESTION_FIELDS = (
	"fieldname",
	"label",
	"fieldtype",
	"is_standard",
	"enabled",
	"mandatory",
	"width",
	"options",
	"placeholder",
	"default_value",
	"description",
)
EDITABLE_QUESTION_FIELDS = tuple(
	field for field in QUESTION_FIELDS if field not in ("fieldname", "is_standard")
)


def can_access_form(event: str, form_doctype: str, ptype: str) -> bool:
	# Collaborators hold no Buzz Form role permission, so the form's section is the gate.
	return has_section_permission(event, form_section(form_doctype), ptype)


def load_form(form: str, ptype: str = "write") -> "BuzzForm":
	doc = frappe.get_doc("Buzz Form", form)
	if not can_access_form(doc.event, doc.form_doctype, ptype):
		CannotManageEvent.throw()
	doc.flags.ignore_permissions = True
	return doc


def list_event_forms(event: str) -> list[dict]:
	forms = frappe.get_all(
		"Buzz Form", filters={"event": event}, fields=["event", *FORM_SUMMARY_FIELDS], order_by="creation asc"
	)
	readable = [form for form in forms if can_access_form(event, form.form_doctype, "read")]
	if not readable:
		CannotManageEvent.throw()
	return [form_summary(form) for form in readable]


def form_summary(form) -> dict:
	summary = {field: form.get(field) for field in FORM_SUMMARY_FIELDS}
	return summary | {"is_closed": form_type(form.form_doctype).is_closed(form)}


def get_form(form: str) -> dict:
	return form_detail(load_form(form, "read"))


def resolve_form_name(event: str, form_type: str, ptype: str = "read") -> str:
	"""Resolve an event's form name by type after verifying event existence and section access."""
	doc = get_event_doc(event)
	form_doctype = ALL_FORM_DOCTYPES[form_type]
	if not can_access_form(str(doc.name), form_doctype, ptype):
		CannotManageEvent.throw()
	form = event_form(str(doc.name), form_doctype)
	if not form:
		FormNotAvailable.throw()
	return str(form.name)


def form_detail(doc: "BuzzForm") -> dict:
	settings = {field: doc.get(field) for field in FORM_SETTING_FIELDS}
	standard = form_type(doc.form_doctype).standard_fields(doc.form_doctype)
	return {
		**form_summary(doc),
		**settings,
		"event": str(doc.event),
		"questions": [question_detail(row, standard) for row in doc.questions],
	}


def question_detail(row, standard: dict) -> dict:
	# A check set in this request is still a bool on the row; send 0/1 as a saved row has.
	question = {field: as_stored(row.get(field)) for field in QUESTION_FIELDS}
	# Standard rows store no fieldtype of their own; the doctype field they stand for has it.
	if row.is_standard and not question["fieldtype"] and row.fieldname in standard:
		question["fieldtype"] = standard[row.fieldname].fieldtype
	return question


def as_stored(value):
	return int(value) if isinstance(value, bool) else value


def form_state_target(form: str) -> tuple[str, str]:
	"""The event and form type a form's state is set through; set_form_state checks permission."""
	row = frappe.db.get_value("Buzz Form", form, ["event", "form_doctype"], as_dict=True)
	if not row:
		FormNotAvailable.throw()
	state_type = next(
		(name for name, doctype in FORM_DOCTYPE_BY_TYPE.items() if doctype == row.form_doctype), None
	)
	if not state_type:
		frappe.throw(_("This form opens and closes with registration."))
	return str(row.event), state_type


def set_form_state(event: str, form_type: str, closed: bool) -> dict:
	form_doctype = FORM_DOCTYPE_BY_TYPE[form_type]
	if form_type == "registration":
		set_registration_state(event, closed)
	elif form_type == "talk_proposal":
		set_proposal_state(event, closed)
	else:
		set_page_form_state(event, form_doctype, closed)
	form = event_form(event, form_doctype)
	if not form:
		FormNotAvailable.throw()
	return {"form": form.name, "form_type": form_type, "closed": form.is_closed}


def set_page_form_state(event: str, form_doctype: str, closed: bool):
	if not can_access_form(event, form_doctype, "write"):
		CannotManageEvent.throw()
	form = event_form(event, form_doctype)
	if not form:
		FormNotAvailable.throw()
	form.flags.ignore_permissions = True
	form.set_closed(closed)


def update_form_settings(form: str, **fields) -> dict:
	"""None leaves a setting as is; an empty auto_close_at clears the cutoff."""
	doc = load_form(form)
	changes = {field: fields[field] for field in FORM_SETTING_FIELDS if fields.get(field) is not None}
	if changes.get("auto_close_at") == "":
		changes["auto_close_at"] = None
	doc.update(changes)
	doc.save()
	return form_detail(doc)


def add_form_field(form: str, label: str, fieldtype: str, position: int | None = None, **attributes) -> dict:
	doc = load_form(form)
	values = {field: value for field, value in attributes.items() if value is not None}
	row = doc.append("questions", {"enabled": 1, **values, "label": label, "fieldtype": fieldtype})
	row.is_standard = 0
	move_question(doc, row, position)
	doc.save()
	return form_detail(doc)


def update_form_field(form: str, fieldname: str, position: int | None = None, **attributes) -> dict:
	doc = load_form(form)
	row = find_question(doc, fieldname)
	changes = {
		field: attributes[field] for field in EDITABLE_QUESTION_FIELDS if attributes.get(field) is not None
	}
	if row.is_standard and changes.get("fieldtype", row.fieldtype) != row.fieldtype:
		frappe.throw(_("A standard field's type cannot be changed."))
	row.update(changes)
	move_question(doc, row, position)
	doc.save()
	return form_detail(doc)


def remove_form_field(form: str, fieldname: str) -> dict:
	doc = load_form(form)
	row = find_question(doc, fieldname)
	if row.is_standard:
		frappe.throw(
			_("{0} is a standard field and cannot be removed. Hide it with enabled set to false.").format(
				fieldname
			)
		)
	doc.remove(row)
	doc.save()
	return form_detail(doc)


def find_question(doc: "BuzzForm", fieldname: str):
	row = next((row for row in doc.questions if row.fieldname == fieldname), None)
	if not row:
		frappe.throw(_("This form has no question {0}.").format(fieldname))
	return row


def move_question(doc: "BuzzForm", row, position: int | None):
	"""Move `row` to the 1-based `position`; past the end means last."""
	if position is None:
		return
	questions = [question for question in doc.questions if question is not row]
	questions.insert(position - 1, row)
	doc.set("questions", questions)
