from frappe.mcp.tools import ToolArguments
from pydantic import Field

from buzz.api.maps.venues import create_venue, find_venues
from buzz.mcp.tools import read_only_tool, write_tool


class FindVenuesArguments(ToolArguments):
	team: str = Field(min_length=1, description="A team name from list_my_teams")
	query: str | None = Field(
		default=None,
		description="Place name or address to filter saved venues and search Google Places when enabled",
	)


class CreateVenueArguments(ToolArguments):
	team: str = Field(min_length=1, description="A team name from list_my_teams")
	venue_name: str | None = Field(
		default=None,
		min_length=1,
		description="Display name of the venue (optional only if map_link carries a place name)",
	)
	place_id: str | None = Field(default=None, min_length=1, description="Google Place ID from find_venues")
	session_token: str | None = Field(
		default=None, min_length=1, description="session_token from find_venues when using place_id"
	)
	map_link: str | None = Field(
		default=None,
		min_length=1,
		description="Google Maps link (with coordinates, short link, or embed URL) or OpenStreetMap link",
	)
	address: str | None = Field(
		default=None,
		min_length=1,
		description="Street address (needed if neither place_id nor map_link is given)",
	)


FIND_VENUES = read_only_tool(
	name="find_venues",
	description=(
		"List a team's saved venues and, when Google Places is enabled on the site, search Google "
		"Places for query in the same call. create_event and update_event take a venue from this "
		"list. Without Google Places, create_venue adds one from a Google Maps or OpenStreetMap "
		"link, or an address."
	),
	arguments=FindVenuesArguments,
	handler=find_venues,
	open_world=True,
)

CREATE_VENUE = write_tool(
	name="create_venue",
	description=(
		"Save a venue on a team and return its name to pass as venue on create_event or update_event. "
		"Use place_id + session_token from find_venues when Google Places is enabled; otherwise pass "
		"a Google Maps link, an OpenStreetMap link, or a street address."
	),
	arguments=CreateVenueArguments,
	handler=create_venue,
	destructive=False,
	open_world=True,
)

VENUE_READ_TOOLS = (FIND_VENUES,)
VENUE_WRITE_TOOLS = (CREATE_VENUE,)
