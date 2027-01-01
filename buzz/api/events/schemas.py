from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import Field

from buzz.api.filters.schemas import FilterField
from buzz.api.schemas import APIRequest, APIResponse
from buzz.api.tags.schemas import TagItem
from buzz.events.doctype.event_venue.details import VenueDetails


class MyEventFilters(APIRequest):
	"""Every field narrows the feed; None is no constraint.

	Literals rather than plain strings so an unknown value is refused at the boundary
	instead of quietly matching nothing.
	"""

	role: list[Literal["hosting", "attending"]] | None = None
	team: list[str] | None = None
	medium: list[Literal["In Person", "Online"]] | None = None
	search: str | None = None
	include_archived: bool = False


class MyEvent(APIResponse):
	name: str
	title: str
	route: str | None = None
	start_date: date | None = None
	end_date: date | None = None
	start_time: timedelta | None = None
	end_time: timedelta | None = None
	venue: str | None = None
	medium: str | None = None
	banner_image: str | None = None
	# An external calendar row has no Buzz state to archive, so it reads as published.
	is_published: bool = True
	is_host: bool
	is_co_host: bool = False
	is_attendee: bool
	team: str | None = None
	team_name: str | None = None
	team_logo: str | None = None


class MyEventsResponse(APIResponse):
	upcoming: list[MyEvent]
	past: list[MyEvent]


class EventHostRef(APIResponse):
	"""One name under "Hosted by" — the event's team, or one of its co-hosts.

	`host` names an Event Host for a manual co-host, an email for an invitation, else a Buzz Team.
	"""

	host: str
	label: str
	logo: str | None = None
	kind: Literal["manual", "team", "person", "email"] = "team"
	status: Literal["Accepted", "Pending", "Declined"] = "Accepted"
	url: str | None = None
	# A manual co-host's own line, such as "Venue partner"
	by_line: str | None = None
	# Section -> View | Edit | None for a linked co-host; left empty on public pages.
	access: dict[str, str | None] = Field(default_factory=dict)


class CoHostCandidate(APIResponse):
	team: str
	label: str
	logo: str | None = None
	kind: Literal["team", "person"]
	subtitle: str | None = None
	# The caller runs this team, so adding it skips the request.
	managed: bool = False


class CoHostInvite(APIResponse):
	"""What the invite page shows before the person answers."""

	event_title: str
	host_name: str
	inviter: str
	email: str
	has_account: bool


class CoHostedEvent(APIResponse):
	"""An event a team co-hosts or is asked to, with what the host lets it manage."""

	event: str
	title: str
	route: str | None = None
	start_date: date | None = None
	end_date: date | None = None
	host: EventHostRef | None = None
	status: Literal["Accepted", "Pending"]
	access: dict[str, str | None] = Field(default_factory=dict)


class EventExternalLink(APIResponse):
	icon: str | None = None
	label: str
	url: str


class EventCountdown(APIResponse):
	starts_at: str
	ends_at: str


class EventDetail(APIResponse):
	"""One event, with everything the manage page edits or shows."""

	name: str
	title: str
	route: str | None = None
	team: str | None = None
	modified: datetime
	start_date: date | None = None
	end_date: date | None = None
	start_time: timedelta | None = None
	end_time: timedelta | None = None
	time_zone: str | None = None
	short_description: str | None = None
	about: str | None = None
	banner_image: str | None = None
	medium: str | None = None
	venue: VenueDetails | None = None
	# The organiser's own link, or the one Zoom issued when the meeting was booked.
	meeting_link: str | None = None
	is_published: bool
	show_countdown: bool = False
	show_guest_count: bool = False
	# Only counted while the switch is on, for its preview line.
	guest_count: int | None = None
	external_registration_page: bool = False
	# None once the event is over.
	countdown: EventCountdown | None = None
	primary_host: EventHostRef | None = None
	co_hosts: list[EventHostRef] = Field(default_factory=list)
	external_links: list[EventExternalLink] = Field(default_factory=list)
	topics: list[str] = Field(default_factory=list)
	can_write: bool = False


class GuestAddOn(APIResponse):
	title: str
	# The option the attendee picked, for an add-on that offers a choice.
	value: str | None = None


class GuestAnswer(APIResponse):
	label: str
	value: str


class ZoneStatus(APIResponse):
	name: str
	title: str
	allowed: bool
	checked_in_at: datetime | None = None


class EventGuest(APIResponse):
	"""One ticket. A person who booked twice holds two, and appears twice."""

	name: str
	attendee_name: str | None = None
	attendee_email: str | None = None
	ticket_type: str | None = None
	# When the ticket was raised, which is when this guest registered.
	registered_at: datetime | None = None
	add_ons: list[GuestAddOn] = Field(default_factory=list)
	checked_in_at: datetime | None = None
	# Where the guest stands at each enabled zone, default first.
	zones: list[ZoneStatus] = Field(default_factory=list)
	booking: str | None = None
	# Ticket answers first, then the booking's.
	answers: list[GuestAnswer] = Field(default_factory=list)
	tags: list[TagItem] = Field(default_factory=list)


class GuestTicketType(APIResponse):
	"""A ticket type the guest list can be narrowed to."""

	name: str
	title: str | None = None


class ZoneOption(APIResponse):
	name: str
	title: str
	color: str = "gray"
	is_default: bool = False
	# Guests checked in at the zone, out of the tickets it lets in.
	checked_in: int = 0
	eligible: int = 0


class EventGuestsResponse(APIResponse):
	title: str | None = None
	# The event's own details, so a guest row can be drawn as the ticket it is.
	start_date: date | None = None
	start_time: timedelta | None = None
	end_date: date | None = None
	end_time: timedelta | None = None
	is_live: bool = False
	venue: str | None = None
	route: str | None = None
	# Everyone registered, then everyone the current search matches — the second is the
	# first when nothing is being searched for.
	total: int
	matched: int
	# Guests checked in today, which is what the front desk counts against.
	checked_in: int = 0
	# Guests checked in at one zone or more.
	checked_in_any_zone: int = 0
	guests: list[EventGuest]
	has_next_page: bool = False
	filter_fields: list[FilterField]
	# The event's enabled check-in zones, default first.
	zones: list[ZoneOption] = Field(default_factory=list)
	# The team's guest tags, which the guest drawer offers, and the team it makes new ones in.
	team: str | None = None
	tags: list[TagItem] = Field(default_factory=list)
	can_tag: bool = False


class DailyRegistrations(APIResponse):
	"""One day of one ticket type. A type nobody bought that day is a zero row."""

	date: date
	ticket_type: str | None = None
	count: int


class TicketTypeTotal(APIResponse):
	"""Everyone holding one type, over the event's whole life rather than the window."""

	ticket_type: str | None = None
	count: int


class RegistrationTrend(APIResponse):
	"""How registration has run, for a card that shows the count and its shape."""

	total: int
	per_day: list[DailyRegistrations]
	# All-time, like `total` — the window is a shape over time, a tier is a share of a whole.
	by_ticket_type: list[TicketTypeTotal] = Field(default_factory=list)


class RouteAvailability(APIResponse):
	available: bool
	message: str


class NewEvent(APIRequest):
	team: str
	title: str
	start_date: date | None = None
	start_time: timedelta | None = None
	end_time: timedelta | None = None
	end_date: date | None = None
	about: str | None = None
	banner_image: str | None = None
	time_zone: str | None = None
	venue: str | None = None
	# Zoom cannot be booked before the event exists, so the dashboard asks for it here
	# and the service books it once the event is saved.
	zoom_meeting: bool = False


class CreatedEvent(APIResponse):
	name: str
	title: str


class RegistrationState(APIResponse):
	"""Whether the event takes registrations, as the server reads it after a change."""

	registrations_closed: bool


class VerificationMethods(APIResponse):
	"""Which guest verification methods this site is configured to deliver."""

	email: bool = False
	phone: bool = False


class TicketTypePrice(APIResponse):
	currency: str
	price: float
	tickets_sold: int = 0


class TicketCategoryItem(APIResponse):
	name: str
	title: str
	description: str | None
	sort_order: int


class TicketTypeItem(APIResponse):
	name: str
	title: str
	description: str | None
	category: str | None
	max_tickets_available: int
	auto_unpublish_after: date | None
	is_published: bool
	is_hidden: bool
	requires_approval: bool
	enable_waitlist: bool
	tickets_sold: int
	prices: list[TicketTypePrice]


class PaymentProviderItem(APIResponse):
	name: str
	is_default: bool


class CurrencyRevenue(APIResponse):
	currency: str
	collected: float
	refunded: float
	tax: float = 0
	discounts: float = 0
	bookings: int
	tickets: int


class AddOnItem(APIResponse):
	name: str
	title: str
	description: str | None
	price: float
	currency: str | None
	enabled: bool
	user_selects_option: bool
	options: list[str]
	ticket_types: list[str]


class EventRemoval(APIResponse):
	# Scheduled or Removed.
	status: str
	remove_at: datetime
	# Whether this event's registration is closed by it.
	closes_event: bool


class EventPayouts(APIResponse):
	team: str
	# The gateway this event splits payments through. A team has one account on each.
	gateway: str
	# Only an Owner decides where the team's money goes.
	can_manage: bool
	# Unset until the team submits its details. The bank account itself is for Owners: `get_payout_account`.
	status: str | None
	# A paid ticket type cannot go on sale until payouts are set up.
	paid_tickets_blocked: bool
	# The team's payout account being removed, or already removed with no new one Active.
	removal: EventRemoval | None


class EventTicketTypes(APIResponse):
	title: str
	can_write: bool
	registration_link: str | None
	# The registration Buzz Form the dashboard's form builder opens.
	registration_form: str | None = None
	registrations_closed: bool
	allow_guest_booking: bool
	guest_verification_method: str
	requires_approval: bool
	enable_waitlist: bool
	apply_tax: bool
	tax_inclusive: bool
	tax_label: str
	tax_percentage: float
	team_legal_name: str | None
	team_tax_id: str | None
	has_team_tax_details: bool
	can_edit_team: bool
	categories: list[TicketCategoryItem]
	ticket_types: list[TicketTypeItem]
	add_ons: list[AddOnItem]
	payment_providers: list[PaymentProviderItem]
	# Unset while this event's payments are not split with its team.
	payouts: EventPayouts | None
	revenue: list[CurrencyRevenue]


class CurrencyAmount(APIResponse):
	currency: str
	amount: float


class CurrencyPrice(APIResponse):
	currency: str
	price: float


class CouponTicketType(APIResponse):
	name: str
	title: str
	is_hidden: bool
	prices: list[CurrencyPrice]


class CouponItem(APIResponse):
	name: str
	coupon_type: Literal["Promo Code", "Automatic", "Access Code"]
	code: str
	description: str | None
	enabled: bool
	discount_type: Literal["Percentage", "Flat Amount", "None"]
	discount_percentage: float
	discount_amounts: list[CurrencyPrice]
	applies_to_all_ticket_types: bool
	ticket_types: list[str]
	minimum_requirement: Literal["None", "Minimum Order Amount", "Minimum Ticket Count"]
	minimum_order_amounts: list[CurrencyPrice]
	minimum_ticket_count: int
	usage_limit: int
	once_per_buyer: bool
	starts_on: date | None
	expires_on: date | None
	times_used: int
	status: Literal["Active", "Disabled", "Used up", "Ended", "Scheduled"]


class EventCoupons(APIResponse):
	title: str
	can_write: bool
	registration_link: str | None
	# The last day a coupon can run to.
	end_date: date | None
	coupons: list[CouponItem]
	ticket_types: list[CouponTicketType]
	discounted: list[CurrencyAmount]


class EventCheckInRow(APIResponse):
	"""One scan: a ticket let in at a zone."""

	name: str
	ticket: str
	attendee_name: str | None = None
	attendee_email: str | None = None
	ticket_type: str | None = None
	zone: str | None = None
	zone_title: str | None = None
	zone_color: str | None = None
	date: date
	checked_in_at: datetime
	# Who scanned the ticket in.
	checked_in_by: str | None = None


class CheckInDay(APIResponse):
	date: date
	count: int


class CheckInArrivals(APIResponse):
	# A slot's start as "09:15", and guests whose first scan that day fell in its 15 minutes.
	time: str
	count: int


class EventCheckIns(APIResponse):
	check_ins: list[EventCheckInRow]
	has_next_page: bool = False
	# Every day with a scan, newest first, so the list can be narrowed to one.
	days: list[CheckInDay] = Field(default_factory=list)
	filter_fields: list[FilterField] = Field(default_factory=list)


class ZoneSummary(APIResponse):
	name: str
	title: str
	color: str = "gray"
	is_default: bool = False
	# Tickets the zone lets in, and how many of them checked in over the chosen days.
	eligible: int = 0
	checked_in: int = 0
	# Guests checked in on each day with a scan here, oldest first.
	days: list[CheckInDay] = Field(default_factory=list)


class CheckInSummary(APIResponse):
	title: str | None = None
	start_date: date | None = None
	end_date: date | None = None
	total: int
	# Guests checked in at any zone over the chosen days.
	checked_in: int
	zones: list[ZoneSummary]
	# Guests checked in on each day with a scan, oldest first, days outside the event too.
	days: list[CheckInDay] = Field(default_factory=list)
	# Today's arrivals every 15 minutes, up to now; None when today is not an event day.
	arrivals: list[CheckInArrivals] | None = None
