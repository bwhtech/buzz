from typing import Literal

import frappe
from frappe.mcp.tools import DocumentName, ToolArguments
from frappe.utils import get_url
from pydantic import Field, model_validator

from buzz.api.events.coupons import create_coupon, update_coupon
from buzz.api.events.schemas import NewEvent
from buzz.api.events.services import create_event, event_detail, manageable_event, update_event
from buzz.api.events.ticket_types import (
	create_add_on,
	create_ticket_type,
	update_add_on,
	update_ticket_type,
)
from buzz.api.maps.venues import create_venue
from buzz.api.schedule.services import update_event_schedule
from buzz.api.schemas import jsonify_value
from buzz.mcp.registry import lists_tool
from buzz.mcp.tools import only, require, write_tool
from buzz.permissions import event_section_permissions

DATE = r"^\d{4}-\d{2}-\d{2}$"
DATE_OR_EMPTY = r"^(\d{4}-\d{2}-\d{2})?$"
TIME = r"^\d{2}:\d{2}:\d{2}$"
CouponType = Literal["Promo Code", "Automatic", "Access Code"]
DiscountType = Literal["Percentage", "Flat Amount", "None"]
MinimumRequirement = Literal["None", "Minimum Order Amount", "Minimum Ticket Count"]
NEW_EVENT_FIELDS = ("start_date", "end_date", "start_time", "end_time", "time_zone", "about", "venue")
POST_CREATE_UPDATE_FIELDS = ("medium", "meeting_link", "is_published", "show_countdown")

COMMON_EVENT_FIELDS = frozenset(
	{"action", "venue", "new_venue", "title", *NEW_EVENT_FIELDS, *POST_CREATE_UPDATE_FIELDS}
)
EVENT_ALLOWED = {
	"create": COMMON_EVENT_FIELDS | {"team"},
	"update": COMMON_EVENT_FIELDS | {"event"},
	"create_venue": frozenset({"action", "team", "new_venue"}),
}
TICKETING_ALLOWED = {
	"create_ticket": frozenset({"action", "event", "ticket"}),
	"update_ticket": frozenset({"action", "ticket_type", "ticket"}),
	"create_coupon": frozenset({"action", "event", "coupon_data"}),
	"update_coupon": frozenset({"action", "coupon", "coupon_data"}),
	"create_add_on": frozenset({"action", "event", "add_on_data"}),
	"update_add_on": frozenset({"action", "add_on", "add_on_data"}),
}


class VenueInput(ToolArguments):
	venue_name: str | None = Field(
		default=None,
		min_length=1,
		description="Display name of the venue (optional only if map_link carries a place name).",
	)
	place_id: str | None = Field(default=None, min_length=1, description="Google Place ID from find_venues.")
	session_token: str | None = Field(
		default=None,
		min_length=1,
		description="session_token from find_venues when using place_id.",
	)
	map_link: str | None = Field(
		default=None,
		min_length=1,
		description="Google Maps link (coordinates, short link, or embed URL) or OpenStreetMap link.",
	)
	address: str | None = Field(
		default=None,
		min_length=1,
		description="Street address (needed if neither place_id nor map_link is given).",
	)


class ScheduleDayInput(ToolArguments):
	date: str = Field(pattern=DATE, description="YYYY-MM-DD")
	label: str = Field(default="", description="Day heading, such as Day 1 or Workshop Day")


class ScheduleTrackCreateInput(ToolArguments):
	title: str = Field(min_length=1)
	color: str | None = Field(default=None, description="Theme color (such as blue) or #RRGGBB")
	capacity: int | None = Field(default=None, ge=0)
	sequence: int | None = Field(default=None, ge=0)


class ScheduleTrackUpdateInput(ToolArguments):
	track: str = Field(min_length=1, description="Track name or title from get_event_view(view='schedule').")
	title: str | None = Field(default=None, min_length=1)
	color: str | None = Field(default=None, description="Theme color (such as blue) or #RRGGBB")
	capacity: int | None = Field(default=None, ge=0)
	sequence: int | None = Field(default=None, ge=0)


class ScheduleItemFields(ToolArguments):
	end_time: str | None = Field(default=None, pattern=TIME, description="HH:MM:SS, 24-hour")
	duration_minutes: int | None = Field(
		default=None, ge=1, description="Minutes; pass either end_time or duration_minutes"
	)
	type: str | None = Field(
		default=None, min_length=1, description="Schedule item type name (such as Talk, Break, Lunch)"
	)
	title: str | None = Field(
		default=None, min_length=1, description="Defaults from talk or type when omitted"
	)
	all_tracks: bool | None = Field(default=None, description="true spans all tracks (breaks, lunch)")
	track: str | None = Field(
		default=None, min_length=1, description="Track name or title from get_event_view(view='schedule')."
	)

	@model_validator(mode="after")
	def validate_exclusions(self):
		require(
			not (self.end_time is not None and self.duration_minutes is not None),
			"Pass either end_time or duration_minutes, not both",
		)
		require(
			not (self.all_tracks is True and self.track is not None),
			"Cannot set track when all_tracks is true",
		)
		return self


class ScheduleItemCreateInput(ScheduleItemFields):
	date: str = Field(pattern=DATE, description="YYYY-MM-DD, matching one of the schedule days")
	start_time: str = Field(pattern=TIME, description="HH:MM:SS, 24-hour")
	talk: DocumentName | None = Field(
		default=None, description="Accepted Event Talk name from get_event_view(view='schedule')."
	)


class ScheduleItemUpdateInput(ScheduleItemFields):
	name: str = Field(
		min_length=1, description="Schedule item row name from get_event_view(view='schedule')."
	)
	date: str | None = Field(default=None, pattern=DATE, description="YYYY-MM-DD")
	start_time: str | None = Field(default=None, pattern=TIME, description="HH:MM:SS, 24-hour")
	talk: str | None = Field(
		default=None, description="Event Talk name to link; pass empty string to unlink."
	)


class UpdateScheduleArguments(ToolArguments):
	event: DocumentName = Field(description="Event name from get_my_buzz(resource='events').")
	is_published: bool | None = Field(default=None, description="Publish or unpublish the public schedule")
	days: list[ScheduleDayInput] | None = Field(
		default=None, description="Replaces schedule days (ordered list of {date, label})"
	)
	add_tracks: list[ScheduleTrackCreateInput] | None = None
	update_tracks: list[ScheduleTrackUpdateInput] | None = None
	remove_tracks: list[str] | None = Field(
		default=None,
		description="Custom track names or titles to delete along with their items; default tracks stay",
	)
	add_items: list[ScheduleItemCreateInput] | None = None
	update_items: list[ScheduleItemUpdateInput] | None = None
	remove_items: list[str] | None = Field(default=None, description="Schedule item row names to remove")

	@model_validator(mode="after")
	def validate_non_empty(self):
		# Some clients send every schema key, with null for the ones they leave alone.
		changes = [name for name in self.model_fields_set - {"event"} if getattr(self, name) is not None]
		require(bool(changes), "Pass at least one schedule change")
		return self


class ManageEventArguments(ToolArguments):
	action: Literal["create", "update", "create_venue"]
	team: str | None = Field(
		default=None,
		min_length=1,
		description="Team name from get_my_buzz(resource='teams'). Required for create and create_venue.",
	)
	event: DocumentName | None = Field(
		default=None,
		description="Event name from get_my_buzz(resource='events'). Required for update.",
	)
	title: str | None = Field(default=None, min_length=1)
	start_date: str | None = Field(default=None, pattern=DATE, description="YYYY-MM-DD")
	end_date: str | None = Field(default=None, pattern=DATE, description="YYYY-MM-DD")
	start_time: str | None = Field(default=None, pattern=TIME, description="HH:MM:SS, 24-hour")
	end_time: str | None = Field(default=None, pattern=TIME, description="HH:MM:SS, 24-hour")
	time_zone: str | None = Field(default=None, description="IANA name, such as Asia/Kolkata")
	about: str | None = Field(default=None, description="Event description, HTML allowed")
	venue: str | None = Field(
		default=None,
		description="Saved Event Venue name from find_venues.",
	)
	new_venue: VenueInput | None = Field(
		default=None,
		description="Create a venue inline (for create/update) or standalone (for create_venue).",
	)
	medium: Literal["In Person", "Online"] | None = None
	meeting_link: str | None = Field(default=None, description="Online meeting URL")
	is_published: bool | None = Field(default=None, description="Publish or unpublish the event page")
	show_countdown: bool | None = Field(
		default=None, description="Show or hide the countdown on the event page"
	)

	@model_validator(mode="after")
	def validate_action(self):
		only(self, EVENT_ALLOWED[self.action], self.action)
		require(not (self.venue and self.new_venue), "Pass either venue or new_venue, not both")
		if self.action == "create":
			require(bool(self.team) and bool(self.title), "team and title are required for create")
		elif self.action == "update":
			require(self.event is not None, "event is required for update")
		else:
			require(
				bool(self.team) and self.new_venue is not None,
				"team and new_venue are required for create_venue",
			)
		return self


class TicketPrice(ToolArguments):
	currency: str = Field(min_length=3, max_length=3, description="ISO code, such as INR or USD")
	price: float = Field(ge=0)


class TicketTypeInput(ToolArguments):
	title: str | None = Field(default=None, min_length=1)
	description: str | None = None
	prices: list[TicketPrice] | None = Field(
		default=None,
		description="Replaces every price. Free in all currencies or paid in all. Default: free in INR.",
	)
	max_tickets_available: int | None = Field(default=None, ge=0, description="0 means no limit")
	category: str | None = Field(
		default=None, description="Category name from get_event_view(view='tickets')"
	)
	auto_unpublish_after: str | None = Field(default=None, pattern=DATE, description="YYYY-MM-DD")
	is_published: bool | None = None
	is_hidden: bool | None = Field(default=None, description="Hidden tiers are reachable only by link")
	requires_approval: bool | None = None
	enable_waitlist: bool | None = None


class CurrencyPrice(ToolArguments):
	currency: str = Field(min_length=3, max_length=3, description="ISO code, such as INR or USD")
	price: float = Field(gt=0)


class CouponInput(ToolArguments):
	code: str | None = Field(
		default=None,
		min_length=1,
		description="Code typed at checkout (A-Z, 0-9, -, _) or offer name for Automatic.",
	)
	coupon_type: CouponType | None = Field(
		default=None, description="Promo Code, Automatic, or Access Code (unlocks hidden ticket types)"
	)
	enabled: bool | None = None
	description: str | None = Field(default=None, description="Internal organizer note")
	discount_type: DiscountType | None = Field(
		default=None,
		description="Percentage, Flat Amount, or None (Access Code only; default for Access Code)",
	)
	discount_percentage: float | None = Field(default=None, gt=0, le=100)
	discount_amounts: list[CurrencyPrice] | None = Field(
		default=None, description="Per-currency amounts when discount_type is Flat Amount"
	)
	applies_to_all_ticket_types: bool | None = None
	ticket_types: list[DocumentName] | None = Field(
		default=None,
		description="Ticket type names from get_event_view(view='tickets') (required & hidden for Access Code)",
	)
	minimum_requirement: MinimumRequirement | None = None
	minimum_order_amounts: list[CurrencyPrice] | None = Field(
		default=None, description="Per-currency minimums when minimum_requirement is Minimum Order Amount"
	)
	minimum_ticket_count: int | None = Field(default=None, ge=1)
	usage_limit: int | None = Field(default=None, ge=0, description="0 means unlimited")
	once_per_buyer: bool | None = None
	starts_on: str | None = Field(
		default=None, pattern=DATE_OR_EMPTY, description="YYYY-MM-DD; empty string clears"
	)
	expires_on: str | None = Field(
		default=None,
		pattern=DATE_OR_EMPTY,
		description="YYYY-MM-DD, not after event end; empty string clears",
	)


class AddOnInput(ToolArguments):
	title: str | None = Field(default=None, min_length=1)
	description: str | None = None
	price: float | None = Field(default=None, ge=0, description="0 means included/free add-on")
	currency: str | None = Field(default=None, min_length=3, max_length=3, description="ISO code")
	enabled: bool | None = None
	options: list[str] | None = Field(
		default=None,
		description="Choices attendees pick from (such as ['S', 'M', 'L']); empty list clears choices.",
	)
	ticket_types: list[DocumentName] | None = Field(
		default=None,
		description="Ticket type names from get_event_view(view='tickets'); empty list applies to all tiers.",
	)


class ManageTicketingArguments(ToolArguments):
	action: Literal[
		"create_ticket",
		"update_ticket",
		"create_coupon",
		"update_coupon",
		"create_add_on",
		"update_add_on",
	]
	event: DocumentName | None = Field(
		default=None,
		description="Event name, required for create_ticket, create_coupon and create_add_on.",
	)
	ticket_type: DocumentName | None = Field(
		default=None, description="Ticket type name, required for update_ticket."
	)
	coupon: str | None = Field(
		default=None, min_length=1, description="Coupon name, required for update_coupon."
	)
	add_on: str | None = Field(
		default=None,
		min_length=1,
		description="Add-on name from get_event_view(view='tickets'), required for update_add_on.",
	)
	ticket: TicketTypeInput | None = None
	coupon_data: CouponInput | None = None
	add_on_data: AddOnInput | None = None

	@model_validator(mode="after")
	def validate_action(self):
		only(self, TICKETING_ALLOWED[self.action], self.action)
		if self.action == "create_ticket":
			require(
				self.event is not None and self.ticket is not None and bool(self.ticket.title),
				"create_ticket requires event and ticket with title",
			)
		elif self.action == "update_ticket":
			require(
				self.ticket_type is not None and self.ticket is not None,
				"update_ticket requires ticket_type and ticket",
			)
		elif self.action == "create_coupon":
			require(
				self.event is not None and self.coupon_data is not None and bool(self.coupon_data.code),
				"create_coupon requires event and coupon_data with code",
			)
		elif self.action == "update_coupon":
			require(
				bool(self.coupon) and self.coupon_data is not None,
				"update_coupon requires coupon and coupon_data",
			)
		elif self.action == "create_add_on":
			require(
				self.event is not None and self.add_on_data is not None and bool(self.add_on_data.title),
				"create_add_on requires event and add_on_data with title",
			)
		else:
			require(
				bool(self.add_on) and self.add_on_data is not None,
				"update_add_on requires add_on and add_on_data",
			)
		return self


def event_overview(event: str) -> dict:
	"""The event's details, with the team name, tier count and dashboard link its card shows."""
	detail = event_detail(event)
	can_see_tiers = event_section_permissions(event, "ticketing", team=detail.team or "")["can_read"]
	return {
		**detail.__json__(),
		"can_write": detail.can_write and lists_tool("manage_event"),
		"team_name": detail.primary_host.label if detail.primary_host else None,
		"ticket_type_count": frappe.db.count("Event Ticket Type", {"event": event})
		if can_see_tiers
		else None,
		"manage_url": get_url(f"/b/manage/events/{event}"),
	}


CREATED_NEXT_STEP = (
	"The event starts with a free 'Normal' ticket tier, a 'Main Track' in its schedule, and "
	"registrations closed. Edit the tier with manage_ticketing instead of adding a duplicate, and open "
	"registrations with manage_form(action='set_state', event=..., form_type='registration', closed=false) "
	"once tickets are ready."
)


def manage_event(
	action: str,
	team: str | None,
	event: str | None,
	title: str | None,
	new_venue: dict | None,
	**fields,
) -> dict:
	if action == "create_venue":
		return create_venue(team=team, **new_venue)
	if action == "create":
		if new_venue:
			fields["venue"] = create_venue(team=team, **new_venue)["name"]
		created = create_event(
			NewEvent(team=team, title=title, **{key: fields[key] for key in NEW_EVENT_FIELDS})
		)
		post_updates = {key: fields[key] for key in POST_CREATE_UPDATE_FIELDS if fields.get(key) is not None}
		if post_updates:
			update_event(created.name, **post_updates)
		return {**event_overview(created.name), "next_step": CREATED_NEXT_STEP}
	if new_venue:
		event_doc = manageable_event(event, "details")
		fields["venue"] = create_venue(team=event_doc.team, **new_venue)["name"]
	if title is not None:
		fields["title"] = title
	return event_overview(update_event(event, **fields).name)


def manage_ticketing(
	action: str,
	event: str | None,
	ticket_type: str | None,
	coupon: str | None,
	add_on: str | None,
	ticket: dict | None,
	coupon_data: dict | None,
	add_on_data: dict | None,
) -> dict:
	if action == "create_ticket":
		return jsonify_value(create_ticket_type(event, **ticket))
	if action == "update_ticket":
		return jsonify_value(update_ticket_type(ticket_type, **ticket))
	if action == "create_coupon":
		return jsonify_value(create_coupon(event, **coupon_data))
	if action == "update_coupon":
		return jsonify_value(update_coupon(coupon, **coupon_data))
	if action == "create_add_on":
		return jsonify_value(create_add_on(event, **add_on_data))
	return jsonify_value(update_add_on(add_on, **add_on_data))


def update_schedule(event: str, **changes) -> dict:
	return jsonify_value(update_event_schedule(event, **changes))


MANAGE_EVENT = write_tool(
	name="manage_event",
	description=(
		"Create an event, update its details or publish it, or save a team venue. new_venue creates "
		"and links a venue in one call. Changing a published event's date, time, venue or medium "
		"emails every guest: confirm first."
	),
	arguments=ManageEventArguments,
	handler=manage_event,
	open_world=True,
)

UPDATE_SCHEDULE = write_tool(
	name="update_schedule",
	description=(
		"Edit an event's schedule: days, tracks, sessions, talks and breaks, or publish it. "
		"Get track, item and talk names from get_event_view(view='schedule')."
	),
	arguments=UpdateScheduleArguments,
	handler=update_schedule,
)

MANAGE_TICKETING = write_tool(
	name="manage_ticketing",
	description=(
		"Create or update an event's ticket types, add-ons, promo codes, automatic discounts, or access "
		"codes (disable a coupon or add-on with enabled=false)."
	),
	arguments=ManageTicketingArguments,
	handler=manage_ticketing,
)

EVENT_WRITE_TOOLS = (MANAGE_EVENT, UPDATE_SCHEDULE, MANAGE_TICKETING)
