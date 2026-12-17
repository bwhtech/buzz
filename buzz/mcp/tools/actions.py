from typing import Literal

import frappe
from frappe import _
from frappe.mcp.tools import DocumentName, ToolArguments
from frappe.utils import get_datetime
from pydantic import Field, model_validator

from buzz.api.booking.requests import approve_request, decline_request
from buzz.api.communications.services import count_recipients, send_communication
from buzz.api.proposals.services import accept_proposal, reject_proposal
from buzz.api.schemas import jsonify_value
from buzz.mcp.tools import Audience, require, write_tool


class ReviewSubmissionsArguments(ToolArguments):
	kind: Literal["registration_request", "proposal"]
	id: str = Field(
		min_length=1,
		description="Booking or proposal name from list_event_records.",
	)
	decision: Literal["approve", "decline"]
	message: str | None = Field(
		default=None,
		description="Optional email note when declining a registration_request.",
	)

	@model_validator(mode="after")
	def validate_message(self):
		require(
			self.message is None or (self.kind == "registration_request" and self.decision == "decline"),
			"message is only valid when declining a registration_request",
		)
		return self


class SendAnnouncementArguments(ToolArguments):
	event: DocumentName = Field(description="The event name from get_my_buzz(resource='events').")
	audience: Audience
	filters: str | None = Field(
		default=None, description="JSON list of [field, operator, value], matching the preview."
	)
	subject: str = Field(min_length=1)
	message: str = Field(min_length=1, description="Markdown")
	expected_recipient_count: int = Field(
		ge=1,
		description="Count from get_event_view(view='announcement_preview') that the user confirmed.",
	)
	scheduled_at: str | None = Field(
		default=None,
		pattern=r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$",
		description="YYYY-MM-DD HH:MM:SS to send later; omit to send immediately.",
	)


def review_submissions(kind: str, id: str, decision: str, message: str | None) -> dict:
	if kind == "registration_request":
		if decision == "approve":
			approve_request(id)
		else:
			decline_request(id, message=message)
		return {"booking": id, "status": frappe.db.get_value("Event Booking", id, "status")}
	if decision == "approve":
		return jsonify_value(accept_proposal(id))
	return jsonify_value(reject_proposal(id))


def send_announcement(
	event: str,
	audience: str,
	filters: str | None,
	subject: str,
	message: str,
	expected_recipient_count: int,
	scheduled_at: str | None,
) -> dict:
	actual = count_recipients(event, audience, filters).count
	if actual != expected_recipient_count:
		frappe.throw(
			_(
				"Recipient count changed: expected {0}, but {1} recipients match. "
				"Call get_event_view(view='announcement_preview') and confirm with the user."
			).format(expected_recipient_count, actual)
		)
	send_at = get_datetime(scheduled_at) if scheduled_at else None
	return jsonify_value(send_communication(event, audience, message, subject, filters or "", send_at))


REVIEW_SUBMISSIONS = write_tool(
	name="review_submissions",
	description=(
		"Approve or decline an open registration/waitlist request or talk proposal. "
		"Approving a paid request emails a payment link; approving a proposal creates an Event Talk."
	),
	arguments=ReviewSubmissionsArguments,
	handler=review_submissions,
	open_world=True,
)

SEND_ANNOUNCEMENT = write_tool(
	name="send_announcement",
	description=(
		"Email an announcement to an event's guests, speakers or sponsors, now or at scheduled_at. "
		"Needs expected_recipient_count from get_event_view(view='announcement_preview')."
	),
	arguments=SendAnnouncementArguments,
	handler=send_announcement,
	open_world=True,
)

ACTION_WRITE_TOOLS = (REVIEW_SUBMISSIONS, SEND_ANNOUNCEMENT)
