from typing import Literal

import frappe
from frappe import _
from frappe.mcp.tools import DocumentName, ToolArguments
from frappe.utils import get_datetime
from pydantic import Field

from buzz.api.communications.services import count_recipients, send_communication
from buzz.mcp.tools import read_only_tool, write_tool

Audience = Literal["Guests", "Speakers", "Sponsors"]


class RecipientArguments(ToolArguments):
	event: DocumentName = Field(description="The event name from list_my_events")
	audience: Audience
	filters: str | None = Field(
		default=None, description="JSON list of [field, operator, value], as the audience's list page uses"
	)


class DraftArguments(RecipientArguments):
	subject: str | None = Field(
		default=None, description="The draft subject, shown to the user with the count"
	)
	message: str | None = Field(
		default=None, description="The draft message in Markdown, shown with the count"
	)


class AnnouncementArguments(RecipientArguments):
	subject: str = Field(min_length=1)
	message: str = Field(min_length=1, description="Markdown")
	expected_recipient_count: int = Field(
		ge=1, description="The count from count_announcement_recipients that the user confirmed"
	)
	scheduled_at: str | None = Field(
		default=None,
		pattern=r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$",
		description="YYYY-MM-DD HH:MM:SS to send later; left out sends now",
	)


def count_announcement_recipients(
	event: str, audience: str, filters: str | None, subject: str | None, message: str | None
) -> dict:
	"""The count, with the draft it is for, so the user sees both before anything is sent."""
	draft = {"event": event, "audience": audience, "filters": filters, "subject": subject, "message": message}
	return {**count_recipients(event, audience, filters).__json__(), **draft}


def send_event_announcement(
	event: str,
	audience: str,
	filters: str | None,
	subject: str,
	message: str,
	expected_recipient_count: int,
	scheduled_at: str | None,
):
	actual = count_recipients(event, audience, filters).count
	if actual != expected_recipient_count:
		frappe.throw(
			_(
				"Recipient count changed: expected {0}, but {1} recipients match. "
				"Call count_announcement_recipients and confirm with the user."
			).format(expected_recipient_count, actual)
		)
	send_at = get_datetime(scheduled_at) if scheduled_at else None
	return send_communication(event, audience, message, subject, filters or "", send_at)


COUNT_ANNOUNCEMENT_RECIPIENTS = read_only_tool(
	name="count_announcement_recipients",
	description=(
		"How many distinct addresses an announcement to this audience and filters would reach. "
		"Pass the draft subject and message so the user can review them with the count."
	),
	arguments=DraftArguments,
	handler=count_announcement_recipients,
)

SEND_EVENT_ANNOUNCEMENT = write_tool(
	name="send_event_announcement",
	description=(
		"Email an announcement to an event's guests, speakers or sponsors, now or at scheduled_at. "
		"Needs expected_recipient_count from count_announcement_recipients."
	),
	arguments=AnnouncementArguments,
	handler=send_event_announcement,
	open_world=True,
)

COMMUNICATION_READ_TOOLS = (COUNT_ANNOUNCEMENT_RECIPIENTS,)
COMMUNICATION_WRITE_TOOLS = (SEND_EVENT_ANNOUNCEMENT,)
