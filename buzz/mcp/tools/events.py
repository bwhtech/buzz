from typing import Literal

import frappe
from frappe.mcp.tools import DocumentName, ToolArguments
from frappe.utils import get_url
from pydantic import Field

from buzz.api.events.schemas import EventDetail, NewEvent
from buzz.api.events.services import create_event, event_detail, update_event
from buzz.api.events.ticket_types import create_ticket_type, update_ticket_type
from buzz.mcp.tools import write_tool
from buzz.permissions import event_section_permissions

DATE = r"^\d{4}-\d{2}-\d{2}$"
TIME = r"^\d{2}:\d{2}:\d{2}$"


class EventSchedule(ToolArguments):
	start_date: str | None = Field(default=None, pattern=DATE, description="YYYY-MM-DD")
	end_date: str | None = Field(default=None, pattern=DATE, description="YYYY-MM-DD")
	start_time: str | None = Field(default=None, pattern=TIME, description="HH:MM:SS, 24-hour")
	end_time: str | None = Field(default=None, pattern=TIME, description="HH:MM:SS, 24-hour")
	time_zone: str | None = Field(default=None, description="IANA name, such as Asia/Kolkata")
	about: str | None = Field(default=None, description="Event description, HTML allowed")
	venue: str | None = Field(
		default=None, description="A saved Event Venue name from find_venues or create_venue"
	)


class CreateEventArguments(EventSchedule):
	team: str = Field(min_length=1, description="A team name from list_my_teams")
	title: str = Field(min_length=1)


class UpdateEventArguments(EventSchedule):
	event: DocumentName = Field(description="The event name from list_my_events")
	title: str | None = Field(default=None, min_length=1)
	medium: Literal["In Person", "Online"] | None = None
	meeting_link: str | None = Field(default=None, description="Online meeting URL")
	is_published: bool | None = Field(default=None, description="Publish or unpublish the event page")
	show_countdown: bool | None = Field(
		default=None, description="Show or hide the countdown on the event page"
	)


class TicketPrice(ToolArguments):
	currency: str = Field(min_length=3, max_length=3, description="ISO code, such as INR or USD")
	price: float = Field(ge=0)


class TicketTypeFields(ToolArguments):
	description: str | None = None
	prices: list[TicketPrice] | None = Field(
		default=None,
		description="Replaces every price. Free in all currencies or paid in all. Default: free in INR.",
	)
	max_tickets_available: int | None = Field(default=None, ge=0, description="0 means no limit")
	category: str | None = Field(default=None, description="A category name from list_ticket_types")
	auto_unpublish_after: str | None = Field(default=None, pattern=DATE, description="YYYY-MM-DD")
	is_published: bool | None = None
	is_hidden: bool | None = Field(default=None, description="Hidden tiers are reachable only by link")
	requires_approval: bool | None = None
	enable_waitlist: bool | None = None


class CreateTicketTypeArguments(TicketTypeFields):
	event: DocumentName = Field(description="The event name from list_my_events")
	title: str = Field(min_length=1)


class UpdateTicketTypeArguments(TicketTypeFields):
	ticket_type: DocumentName = Field(description="A ticket type name from list_ticket_types")
	title: str | None = Field(default=None, min_length=1)


def create_event_from(**fields) -> dict:
	return event_overview(create_event(NewEvent(**fields)).name)


def update_event_from(event: str, **fields) -> dict:
	return event_overview_from(update_event(event, **fields))


def event_overview(event: str) -> dict:
	return event_overview_from(event_detail(event))


def event_overview_from(detail: EventDetail) -> dict:
	"""The event's details, with the team name, tier count and dashboard link its card shows."""
	event = detail.name
	can_see_tiers = event_section_permissions(event, "ticketing", team=detail.team or "")["can_read"]
	return {
		**detail.__json__(),
		"team_name": detail.primary_host.label if detail.primary_host else None,
		"ticket_type_count": frappe.db.count("Event Ticket Type", {"event": event})
		if can_see_tiers
		else None,
		"manage_url": get_url(f"/b/manage/events/{event}"),
	}


CREATE_EVENT = write_tool(
	name="create_event",
	description=(
		"Create an event for a team; change it afterwards with update_event. "
		"team: a team name from list_my_teams. Returns the new event."
	),
	arguments=CreateEventArguments,
	handler=create_event_from,
	destructive=False,
)

UPDATE_EVENT = write_tool(
	name="update_event",
	description=(
		"Change an event's details; fields left out keep their value. "
		"event: the event name from list_my_events. Returns the updated event."
	),
	arguments=UpdateEventArguments,
	handler=update_event_from,
	idempotent=True,
)

CREATE_TICKET_TYPE = write_tool(
	name="create_ticket_type",
	description="Add a ticket tier to an event. event: the event name from list_my_events.",
	arguments=CreateTicketTypeArguments,
	handler=create_ticket_type,
	destructive=False,
)

UPDATE_TICKET_TYPE = write_tool(
	name="update_ticket_type",
	description=(
		"Change a ticket tier; fields left out keep their value. A price cannot change in a "
		"currency once tickets are sold in it. ticket_type: a name from list_ticket_types."
	),
	arguments=UpdateTicketTypeArguments,
	handler=update_ticket_type,
	idempotent=True,
)

EVENT_WRITE_TOOLS = (CREATE_EVENT, UPDATE_EVENT, CREATE_TICKET_TYPE, UPDATE_TICKET_TYPE)
