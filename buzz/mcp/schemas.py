"""What MCP tools send back: each model lists the fields an assistant gets, and the rest is dropped.

API responses carry whole documents and dashboard-only fields. Validating them into these models
keeps owner, gateway rows and other people's emails out of tool results.
"""

from datetime import date, datetime

from pydantic import ConfigDict, Field

from buzz.api.events.schemas import GuestAddOn, GuestAnswer
from buzz.api.schemas import APIResponse, jsonify_value
from buzz.api.tags.schemas import TagItem


class McpOutput(APIResponse):
	model_config = ConfigDict(extra="ignore")

	@classmethod
	def shape(cls, value) -> dict:
		"""The value with only this model's fields, ready for the tool result."""
		return cls.model_validate(jsonify_value(value)).__json__()


class GuestRow(McpOutput):
	name: str
	attendee_name: str | None = None
	ticket_type: str | None = None
	registered_at: datetime | None = None
	checked_in_at: datetime | None = None
	booking: str | None = None


class Guest(GuestRow):
	attendee_email: str | None = None
	add_ons: list[GuestAddOn] = Field(default_factory=list)
	answers: list[GuestAnswer] = Field(default_factory=list)
	tags: list[TagItem] = Field(default_factory=list)


class GuestPage(McpOutput):
	title: str | None = None
	total: int
	matched: int
	checked_in: int = 0
	has_next_page: bool = False
	guests: list[GuestRow]


class RequestAttendee(McpOutput):
	full_name: str
	ticket_type: str


class RequestAnswer(McpOutput):
	label: str | None
	value: str | None


class RequestRow(McpOutput):
	name: str
	status: str
	request_type: str | None
	position: int | None
	offer_expires_at: datetime | None
	buyer_name: str | None
	total_amount: float
	currency: str | None
	requested_at: datetime
	attendees: list[RequestAttendee]
	answers: list[RequestAnswer]


class ProposalSpeaker(McpOutput):
	first_name: str
	last_name: str | None = None


class ProposalRow(McpOutput):
	name: str
	title: str
	status: str
	creation: datetime
	speakers: list[ProposalSpeaker]


class ProposalPage(McpOutput):
	title: str | None = None
	total: int
	matched: int
	has_next_page: bool = False
	proposals_closed: bool = False
	proposals: list[ProposalRow]


class BookingTicket(McpOutput):
	name: str
	attendee_name: str | None
	ticket_type: str | None
	cancelled: bool


class TicketAddOn(McpOutput):
	title: str | None
	value: str | None


class MyTicket(McpOutput):
	name: str
	attendee_name: str | None
	attendee_email: str | None
	ticket_type: str | None
	cancelled: bool
	event: str
	event_title: str
	start_date: date | None
	start_time: str | None
	end_date: date | None
	end_time: str | None
	time_zone: str | None
	venue: str | None
	# Only for whoever made the booking; an attendee somebody else booked for sees None.
	booking: str | None
	add_ons: list[TicketAddOn]
	can_transfer_ticket: bool
	can_change_add_ons: bool
	can_request_cancellation: bool
	zoom_join_url: str | None
