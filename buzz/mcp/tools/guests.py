from typing import Literal

import frappe
from frappe.mcp.tools import DocumentName, ToolArguments
from pydantic import Field

from buzz.api.booking.requests import approve_request, decline_request, get_requests
from buzz.mcp.tools import PageArguments, read_only_tool, write_tool


class RequestPageArguments(PageArguments):
	event: DocumentName = Field(description="The event name from list_my_events")
	request_type: Literal["Approval", "Waitlist"]


class BookingArguments(ToolArguments):
	booking: str = Field(min_length=1, description="A request name from list_registration_requests")


class DeclineArguments(BookingArguments):
	message: str | None = Field(default=None, description="Optional note for the guest's email")


def list_registration_requests(event: str, request_type: str, start: int, limit: int) -> dict:
	rows = get_requests(event, request_type)
	page = [without_emails(row.__json__()) for row in rows[start : start + limit]]
	return {"requests": page, "total": len(rows), "has_next_page": start + limit < len(rows)}


def without_emails(row: dict) -> dict:
	row.pop("buyer_email", None)
	for attendee in row["attendees"]:
		attendee.pop("email", None)
	return row


def approve_registration_request(booking: str) -> dict:
	approve_request(booking)
	return booking_status(booking)


def decline_registration_request(booking: str, message: str | None) -> dict:
	decline_request(booking, message=message)
	return booking_status(booking)


def booking_status(booking: str) -> dict:
	return {"booking": booking, "status": frappe.db.get_value("Event Booking", booking, "status")}


LIST_REGISTRATION_REQUESTS = read_only_tool(
	name="list_registration_requests",
	description=(
		"One page of an event's approval or waitlist requests, oldest first, open and decided, "
		"with status, queue position, attendees and form answers, without contact details."
	),
	arguments=RequestPageArguments,
	handler=list_registration_requests,
)

APPROVE_REGISTRATION_REQUEST = write_tool(
	name="approve_registration_request",
	description=(
		"Approve an open approval or waitlist request. A free request is confirmed and its tickets "
		"issued; a paid one is held and the guest is emailed a payment link."
	),
	arguments=BookingArguments,
	handler=approve_registration_request,
	open_world=True,
)

DECLINE_REGISTRATION_REQUEST = write_tool(
	name="decline_registration_request",
	description=(
		"Decline an open approval or waitlist request and email the guest, with the optional message. "
		"Confirm with the user first."
	),
	arguments=DeclineArguments,
	handler=decline_registration_request,
	destructive=True,
	open_world=True,
)

GUEST_WRITE_TOOLS = (
	LIST_REGISTRATION_REQUESTS,
	APPROVE_REGISTRATION_REQUEST,
	DECLINE_REGISTRATION_REQUEST,
)
