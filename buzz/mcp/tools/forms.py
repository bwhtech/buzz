from typing import Literal

import frappe
from frappe.mcp.tools import DocumentName, ToolArguments
from pydantic import Field, model_validator

from buzz.api.forms.manage import (
	add_form_field,
	form_detail,
	form_state_target,
	remove_form_field,
	resolve_form_name,
	set_form_state,
	update_form_field,
	update_form_settings,
)
from buzz.mcp.tools import FormType, only, require, write_tool

DATETIME_OR_EMPTY = r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})?$"
STATE_FORM_TYPES = ("registration", "talk_proposal", "sponsorship", "feedback")
FIELD_TARGETS = frozenset({"action", "form", "event", "form_type", "field"})
FORM_ALLOWED = {
	"set_state": frozenset({"action", "form", "event", "form_type", "closed", "auto_close_at"}),
	"add_field": FIELD_TARGETS,
	"update_field": FIELD_TARGETS,
	"remove_field": FIELD_TARGETS,
}
FieldType = Literal[
	"Data",
	"Check",
	"Small Text",
	"Phone",
	"Email",
	"Select",
	"Date",
	"Number",
	"Multi Select",
	"Rating",
	"Attach",
	"Attach Image",
	"URL",
	"Radio",
	"Heading",
	"Paragraph",
	"Divider",
	"Page Break",
]


class FormFieldInput(ToolArguments):
	fieldname: str | None = Field(
		default=None,
		min_length=1,
		pattern=r"^[a-z][a-z0-9_]*$",
		description="Question fieldname from get_event_view(view='form'). Required for update_field/remove_field.",
	)
	label: str | None = Field(default=None, min_length=1)
	fieldtype: FieldType | None = Field(
		default=None, description="Required for add_field; custom questions only on update_field."
	)
	enabled: bool | None = Field(default=None, description="false hides the question")
	mandatory: bool | None = None
	width: Literal["Full", "Half"] | None = None
	options: str | None = Field(
		default=None, description="Choices for Select, Radio and Multi Select, one per line"
	)
	placeholder: str | None = None
	default_value: str | None = None
	description: str | None = None
	position: int | None = Field(default=None, ge=1, description="1-based place in the question order")


class ManageFormArguments(ToolArguments):
	action: Literal["set_state", "add_field", "update_field", "remove_field"]
	event: DocumentName | None = Field(
		default=None, description="Event name; pass with form_type instead of form."
	)
	form_type: FormType | None = Field(
		default=None, description="Form type to edit; pass with event instead of form."
	)
	form: str | None = Field(
		default=None, min_length=1, description="Buzz Form name from list_event_records(resource='forms')."
	)
	closed: bool | None = Field(default=None, description="Open or close the form, for action='set_state'.")
	auto_close_at: str | None = Field(
		default=None,
		pattern=DATETIME_OR_EMPTY,
		description="YYYY-MM-DD HH:MM:SS in event time zone (empty string clears), for action='set_state'.",
	)
	field: FormFieldInput | None = Field(
		default=None, description="Question payload for add_field, update_field or remove_field."
	)

	@model_validator(mode="after")
	def validate_action(self):
		only(self, FORM_ALLOWED[self.action], self.action)
		has_form = self.form is not None
		has_event_type = self.event is not None and self.form_type is not None
		require(
			(has_form and self.event is None and self.form_type is None) or (has_event_type and not has_form),
			"Pass either form, or both event and form_type",
		)
		if self.action == "set_state":
			require(
				has_form or self.form_type in STATE_FORM_TYPES,
				"set_state takes form_type registration, talk_proposal, sponsorship or feedback",
			)
			require(
				self.closed is not None or self.auto_close_at is not None,
				"set_state requires closed and/or auto_close_at",
			)
			require(
				not (self.closed is True and self.auto_close_at is not None),
				"Cannot set auto_close_at when closing a form",
			)
			return self

		if self.action == "add_field":
			require(
				self.field is not None and bool(self.field.label) and self.field.fieldtype is not None,
				"add_field requires field with label and fieldtype",
			)
		elif self.action == "update_field":
			require(
				self.field is not None and bool(self.field.fieldname),
				"update_field requires field with fieldname",
			)
		else:
			require(
				self.field is not None and bool(self.field.fieldname),
				"remove_field requires field with fieldname",
			)
			only(self.field, {"fieldname"}, "remove_field.field")
		return self


def manage_form(
	action: str,
	event: str | None,
	form_type: str | None,
	form: str | None,
	closed: bool | None,
	auto_close_at: str | None,
	field: dict | None,
) -> dict:
	if action == "set_state":
		if form:
			event, form_type = form_state_target(form)
		if closed is not None:
			form_name = set_form_state(event, form_type, closed)["form"]
		else:
			form_name = resolve_form_name(event, form_type, "write")
		if auto_close_at is not None:
			return update_form_settings(form_name, auto_close_at=auto_close_at)
		# Opening registration is a ticketing permission, so the result skips the form's guests check.
		return form_detail(frappe.get_doc("Buzz Form", form_name))

	form_name = form or resolve_form_name(event, form_type, "write")
	if action == "add_field":
		return add_form_field(form_name, **field)
	if action == "update_field":
		return update_form_field(form_name, **field)
	return remove_form_field(form_name, fieldname=field["fieldname"])


MANAGE_FORM = write_tool(
	name="manage_form",
	description=(
		"Open/close or schedule auto-close on an event form, or add, update, hide, reorder, or remove "
		"a question on a form. Pass either form or (event, form_type). Standard questions cannot be "
		"removed; hide them with update_field and enabled=false."
	),
	arguments=ManageFormArguments,
	handler=manage_form,
)

FORM_WRITE_TOOLS = (MANAGE_FORM,)
