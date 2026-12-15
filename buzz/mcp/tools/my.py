from typing import Literal

from pydantic import Field, model_validator

from buzz.api.booking import get_booking_details
from buzz.api.booking.my_bookings import my_bookings_page
from buzz.api.events import get_my_events
from buzz.api.schemas import jsonify_value
from buzz.api.teams import get_my_teams
from buzz.api.tickets import get_ticket_details
from buzz.mcp.tools import PageArguments, only, read_only_tool, require

MY_ALLOWED = {
	"events": frozenset({"resource", "when", "role", "start", "limit"}),
	"bookings": frozenset({"resource", "start", "limit"}),
	"booking": frozenset({"resource", "id"}),
	"ticket": frozenset({"resource", "id"}),
	"teams": frozenset({"resource"}),
}


class MyBuzzArguments(PageArguments):
	resource: Literal["events", "bookings", "booking", "ticket", "teams"]
	id: str | None = Field(
		default=None,
		min_length=1,
		description="Booking or ticket name when resource is booking or ticket.",
	)
	when: Literal["upcoming", "past"] = Field(
		default="upcoming", description="Filter when resource is events."
	)
	role: Literal["hosting", "attending"] | None = Field(
		default=None, description="Optional role filter when resource is events."
	)

	@model_validator(mode="after")
	def validate_resource(self):
		only(self, MY_ALLOWED[self.resource], self.resource)
		if self.resource in ("booking", "ticket"):
			require(bool(self.id), f"id is required when resource is {self.resource}")
		return self


def get_my_buzz(
	resource: str,
	id: str | None,
	when: str,
	role: str | None,
	start: int,
	limit: int,
) -> dict:
	if resource == "events":
		events = getattr(get_my_events({"role": [role]} if role else None), when)
		return {
			"events": [jsonify_value(event) for event in events[start : start + limit]],
			"has_next_page": len(events) > start + limit,
		}
	if resource == "bookings":
		return jsonify_value(my_bookings_page(start=start, limit=limit))
	if resource == "booking":
		return jsonify_value(get_booking_details(id))
	if resource == "ticket":
		return jsonify_value(get_ticket_details(id))
	return {"teams": [jsonify_value(team) for team in get_my_teams()]}


GET_MY_BUZZ = read_only_tool(
	name="get_my_buzz",
	description=(
		"Read the signed-in user's own events, bookings, one booking, one ticket, or teams. "
		"resource='events' lists events hosted or attended; 'bookings' pages bookings; "
		"'booking' and 'ticket' fetch one record by id; 'teams' lists teams for creating events."
	),
	arguments=MyBuzzArguments,
	handler=get_my_buzz,
)

ATTENDEE_TOOLS = (GET_MY_BUZZ,)
