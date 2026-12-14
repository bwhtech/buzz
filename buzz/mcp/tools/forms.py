from typing import Literal

from frappe.mcp.tools import DocumentName, ToolArguments
from pydantic import Field

from buzz.api.forms.manage import (
	add_form_field,
	get_form,
	list_event_forms,
	remove_form_field,
	set_form_state,
	update_form_field,
	update_form_settings,
)
from buzz.mcp.tools import read_only_tool, write_tool

DATETIME_OR_EMPTY = r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})?$"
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


def set_form_state_from(event: str, form_type: str, closed: bool) -> dict:
	return get_form(set_form_state(event, form_type, closed)["form"])


class EventArguments(ToolArguments):
	event: DocumentName = Field(description="The event name from list_my_events")


class FormArguments(ToolArguments):
	form: str = Field(min_length=1, description="A form name from list_event_forms")


class FormStateArguments(EventArguments):
	form_type: Literal["registration", "talk_proposal", "sponsorship", "feedback"]
	closed: bool


class FormSettingsArguments(FormArguments):
	title: str | None = Field(default=None, min_length=1)
	description: str | None = None
	auto_close_at: str | None = Field(
		default=None,
		pattern=DATETIME_OR_EMPTY,
		description="YYYY-MM-DD HH:MM:SS in the event's time zone; an empty string removes the cutoff",
	)
	closed_title: str | None = None
	closed_message: str | None = None
	success_title: str | None = None
	success_message: str | None = Field(default=None, description="Markdown")
	submit_label: str | None = None
	redirect_url: str | None = Field(
		default=None, description="http(s) URL to send people to after submitting"
	)
	login_required: bool | None = None


class QuestionAttributes(ToolArguments):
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


class AddFieldArguments(FormArguments, QuestionAttributes):
	label: str = Field(min_length=1)
	fieldtype: FieldType
	fieldname: str | None = Field(
		default=None, pattern=r"^[a-z][a-z0-9_]*$", description="Made from the label when left out"
	)


class UpdateFieldArguments(FormArguments, QuestionAttributes):
	fieldname: str = Field(min_length=1, description="A question fieldname from get_form")
	label: str | None = Field(default=None, min_length=1)
	fieldtype: FieldType | None = Field(default=None, description="Custom questions only")


class FieldArguments(FormArguments):
	fieldname: str = Field(min_length=1, description="A question fieldname from get_form")


LIST_EVENT_FORMS = read_only_tool(
	name="list_event_forms",
	description=(
		"The forms of an event you can see: registration, attendee details, talk proposal, "
		"sponsorship enquiry and feedback, with whether each is closed."
	),
	arguments=EventArguments,
	handler=list_event_forms,
)

GET_FORM = read_only_tool(
	name="get_form",
	description="One form's settings and its questions in order. form: a name from list_event_forms.",
	arguments=FormArguments,
	handler=get_form,
)

SET_FORM_STATE = write_tool(
	name="set_form_state",
	description=(
		"Open or close an event's registration, talk proposal, sponsorship or feedback form. "
		"Opening a talk proposal, sponsorship or feedback form needs a published event. "
		"Returns the form with its questions."
	),
	arguments=FormStateArguments,
	handler=set_form_state_from,
	idempotent=True,
)

UPDATE_FORM_SETTINGS = write_tool(
	name="update_form_settings",
	description=(
		"Change a form's title, auto-close time, closed and success messages, submit label, "
		"redirect URL or login requirement; settings left out keep their value."
	),
	arguments=FormSettingsArguments,
	handler=update_form_settings,
	idempotent=True,
)

ADD_FORM_FIELD = write_tool(
	name="add_form_field",
	description="Add a custom question to a form, last unless position is given. Returns the updated form.",
	arguments=AddFieldArguments,
	handler=add_form_field,
	destructive=False,
)

UPDATE_FORM_FIELD = write_tool(
	name="update_form_field",
	description=(
		"Change or move one question; attributes left out keep their value. Standard questions "
		"keep their type, and required ones such as name and email cannot be hidden."
	),
	arguments=UpdateFieldArguments,
	handler=update_form_field,
	idempotent=True,
)

REMOVE_FORM_FIELD = write_tool(
	name="remove_form_field",
	description=(
		"Remove a custom question from a form. Standard questions cannot be removed; "
		"hide them with update_form_field and enabled false."
	),
	arguments=FieldArguments,
	handler=remove_form_field,
)

FORM_READ_TOOLS = (LIST_EVENT_FORMS, GET_FORM)
FORM_WRITE_TOOLS = (
	SET_FORM_STATE,
	UPDATE_FORM_SETTINGS,
	ADD_FORM_FIELD,
	UPDATE_FORM_FIELD,
	REMOVE_FORM_FIELD,
)
