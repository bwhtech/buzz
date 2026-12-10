from functools import cached_property
from typing import TYPE_CHECKING

import frappe
from frappe import _
from frappe.query_builder.functions import Count
from frappe.utils import cstr, format_date, format_time, today

from buzz.api.checkin.exceptions import (
	AlreadyCheckedIn,
	NotAllowedInZone,
	NotCheckedIn,
	TicketCancelled,
	TicketNotFound,
	TicketRefunded,
)
from buzz.api.checkin.schemas import (
	CheckinEvent,
	CheckinGuestsResponse,
	CheckinResponse,
	PaymentDetails,
	TicketAddOn,
	TicketCheckinDetails,
	ZoneStatus,
)
from buzz.api.events.exceptions import ZoneNotFound
from buzz.api.events.guest_zones import GuestZones
from buzz.api.events.services import event_guests
from buzz.api.exceptions import NotPermitted
from buzz.events.doctype.event_check_in_zone.event_check_in_zone import (
	ONCE_PER_EVENT,
	default_zone,
	enabled_zones,
)
from buzz.permissions import CHECKIN_ROLES, EDIT, can_check_in, co_host_events, is_unrestricted
from buzz.ticketing.doctype.event_booking_refund.event_booking_refund import get_committed_tickets
from buzz.www.events import has_ended, has_started

if TYPE_CHECKING:
	from buzz.events.doctype.buzz_event.buzz_event import BuzzEvent
	from buzz.events.doctype.event_check_in.event_check_in import EventCheckIn
	from buzz.events.doctype.event_check_in_zone.event_check_in_zone import EventCheckinZone
	from buzz.ticketing.doctype.event_ticket.event_ticket import EventTicket

CANCELLED = 2


def ensure_can_check_in(event: str, team: str | None = None) -> None:
	if not can_check_in(str(event), frappe.session.user, team=team):
		NotPermitted.throw()


def checkin_events() -> list[CheckinEvent]:
	"""Events not yet over, on the teams the user works the front desk for, or that they collaborate on."""
	filters = {"is_published": 1, "end_date": [">=", today()]}
	user = frappe.session.user
	or_filters = None
	if not is_unrestricted(user):
		teams = frappe.get_all(
			"Buzz Team Membership",
			filters={"user": user, "enabled": 1, "team_role": ["in", list(CHECKIN_ROLES)]},
			pluck="team",
		)
		collaborating = frappe.get_all(
			"Buzz Event Collaborator",
			filters={"user": user, "status": "Accepted", "guests_access": EDIT},
			pluck="event",
		) + co_host_events(user, "guests", EDIT).run(pluck=True)
		or_filters = [
			[field, "in", names] for field, names in (("team", teams), ("name", collaborating)) if names
		]
		if not or_filters:
			return []

	rows = frappe.get_all(
		"Buzz Event",
		filters=filters,
		or_filters=or_filters,
		fields=[
			"name",
			"title",
			"start_date",
			"start_time",
			"end_date",
			"end_time",
			"medium",
			"banner_image",
			"time_zone",
			"venue.venue_name as venue",
			"team.team_name as team_name",
			"team.logo as team_logo",
		],
		order_by="start_date asc",
		ignore_permissions=True,
	)
	registered = registrations_by_event([str(row.name) for row in rows])
	return [checkin_event(row, registered.get(str(row.name), 0)) for row in rows]


def is_live(row: frappe._dict) -> bool:
	return has_started(row) and not has_ended(row)


def checkin_guests(event: str, **filters) -> CheckinGuestsResponse:
	guests = event_guests(event, **filters)
	row = frappe.db.get_value(
		"Buzz Event",
		event,
		["start_date", "start_time", "end_date", "end_time", "time_zone"],
		as_dict=True,
	)
	return CheckinGuestsResponse(**dict(guests), end_time=row.end_time, is_live=is_live(row))


def checkin_event(row: frappe._dict, registered: int) -> CheckinEvent:
	event = str(row.name)
	live = is_live(row)
	# Arrivals start on the event's day, so later events skip the zone queries.
	checked_in = 0
	if registered and (live or str(row.start_date) == today()):
		zones = GuestZones(event)
		checked_in = zones.checked_in_count(zones.resolve_zone(None))
	fields = {key: value for key, value in row.items() if key != "time_zone"}
	return CheckinEvent(
		**fields | {"name": event, "is_live": live, "registered": registered, "checked_in": checked_in}
	)


def registrations_by_event(events: list[str]) -> dict[str, int]:
	"""Submitted tickets per event, in one grouped query."""
	if not events:
		return {}
	ticket = frappe.qb.DocType("Event Ticket")
	rows = (
		frappe.qb.from_(ticket)
		.select(ticket.event, Count("*"))
		.where(ticket.event.isin(events) & (ticket.docstatus == 1))
		.groupby(ticket.event)
	).run()
	return {str(event): count for event, count in rows}


class CheckinService:
	"""Front-desk check-in for a single ticket at one zone, by a team member at Frontdesk or above.

	No zone is the event's default zone, except for `validate`, which then skips the zone checks.
	"""

	def __init__(self, ticket_id: str, zone: str | None = None):
		self.ticket_id = ticket_id
		self.requested_zone = zone
		self.date = today()
		try:
			ticket = self.ticket
		except frappe.DoesNotExistError:
			frappe.clear_last_message()
			TicketNotFound.throw()
		# Every endpoint routes through here, so one team check covers them.
		ensure_can_check_in(ticket.event, team=self.event.team or "")
		if zone:
			self.zone  # Refuses a zone that is not open for this event.

	@cached_property
	def zone(self) -> "EventCheckinZone":
		name = self.requested_zone or default_zone(str(self.ticket.event))
		if not name:
			ZoneNotFound.throw()
		try:
			zone_doc = frappe.get_cached_doc("Event Check-in Zone", name)
		except frappe.DoesNotExistError:
			frappe.clear_last_message()
			ZoneNotFound.throw()
		if str(zone_doc.event) != str(self.ticket.event) or not zone_doc.enabled:
			ZoneNotFound.throw()
		return zone_doc

	@property
	def ticket(self) -> "EventTicket":
		return frappe.get_cached_doc("Event Ticket", self.ticket_id)

	@property
	def event(self) -> "BuzzEvent":
		return frappe.get_cached_doc("Buzz Event", str(self.ticket.event))

	def validate(self) -> CheckinResponse:
		self.ensure_ticket_valid()
		if self.requested_zone:
			self.ensure_zone_allows()
		return CheckinResponse(
			message=_("Valid ticket ready for check-in"),
			ticket=self.ticket_details(),
			payment_details=self.payment_details(),
			zones=self.zone_statuses(),
		)

	def checkin(self) -> CheckinResponse:
		self.ensure_ticket_valid()
		# Two desks scanning one ticket at once: the second waits here, then sees the first.
		frappe.db.get_value("Event Ticket", self.ticket_id, "name", for_update=True)
		self.ensure_zone_allows()
		checkin_doc = self.record_checkin()

		return CheckinResponse(
			message=_("Successfully checked in {attendee_name} for {checkin_date}").format(
				attendee_name=self.ticket.attendee_name,
				checkin_date=frappe.format(self.date, {"fieldtype": "Date"}),
			),
			ticket=self.ticket_details(
				is_checked_in=True,
				check_in_time=checkin_doc.creation,
				check_in_date=self.date,
			),
			zones=self.zone_statuses(),
		)

	def ensure_ticket_valid(self) -> None:
		if self.ticket.docstatus == CANCELLED:
			TicketCancelled.throw()

		# A refund that has not failed is money on its way back to the attendee,
		# whether or not it has got as far as cancelling the ticket.
		if self.ticket.booking and self.ticket_id in get_committed_tickets(self.ticket.booking):
			TicketRefunded.throw()

	def ensure_zone_allows(self) -> None:
		if not self.zone.allows(self.ticket.ticket_type):
			NotAllowedInZone.throw(zone=self.zone.title)

		if existing := self.zone.existing_checkin(self.ticket_id, self.date):
			creation = existing.creation
			AlreadyCheckedIn.throw(
				zone=self.zone.title, checked_in_at=f"{format_date(creation)} at {format_time(creation)}"
			)

	def undo_checkin(self) -> CheckinResponse:
		existing = self.zone.existing_checkin(self.ticket_id, self.date)
		if not existing:
			NotCheckedIn.throw(zone=self.zone.title)

		# Cancelled rather than deleted, so the record of the mistaken check-in stays.
		checkin_doc = frappe.get_doc("Event Check In", existing.name)
		checkin_doc.flags.ignore_permissions = True
		checkin_doc.cancel()
		return CheckinResponse(
			message=_("Undid the check-in for {attendee_name}").format(
				attendee_name=self.ticket.attendee_name
			),
			ticket=self.ticket_details(),
			zones=self.zone_statuses(),
		)

	def zone_statuses(self) -> list[ZoneStatus]:
		zones = enabled_zones(self.ticket.event)
		if not zones:
			return []
		zone_names = [str(row.name) for row in zones]
		link = frappe.qb.DocType("Event Check-in Zone Ticket Type")
		allowed_rows = (
			frappe.qb.from_(link).select(link.parent, link.ticket_type).where(link.parent.isin(zone_names))
		).run(as_dict=True)
		allowed_by_zone: dict[str, set[str]] = {}
		for row in allowed_rows:
			allowed_by_zone.setdefault(str(row.parent), set()).add(str(row.ticket_type))

		checkin = frappe.qb.DocType("Event Check In")
		checkin_rows = (
			frappe.qb.from_(checkin)
			.select(checkin.zone, checkin.creation, checkin.date)
			.where(
				(checkin.ticket == self.ticket_id) & (checkin.docstatus == 1) & checkin.zone.isin(zone_names)
			)
		).run(as_dict=True)
		today_date = frappe.utils.getdate(self.date)
		repeat_by_zone = {str(row.name): row.repeat_rule for row in zones}
		checked_in_at_by_zone: dict[str, object] = {}
		for row in checkin_rows:
			zone_key = str(row.zone)
			if repeat_by_zone.get(zone_key) == ONCE_PER_EVENT or frappe.utils.getdate(row.date) == today_date:
				checked_in_at_by_zone[zone_key] = row.creation

		ticket_type = str(self.ticket.ticket_type) if self.ticket.ticket_type else None
		return [
			ZoneStatus(
				name=row.name,
				title=row.title,
				allowed=not (allowed := allowed_by_zone.get(str(row.name))) or ticket_type in allowed,
				checked_in_at=checked_in_at_by_zone.get(str(row.name)),
			)
			for row in zones
		]

	def record_checkin(self) -> "EventCheckIn":
		checkin_doc = frappe.new_doc("Event Check In")
		checkin_doc.ticket = self.ticket_id
		checkin_doc.date = self.date
		checkin_doc.zone = self.zone.name
		checkin_doc.insert(ignore_permissions=True)
		checkin_doc.submit()
		return checkin_doc

	def ticket_details(self, **checkin_state) -> TicketCheckinDetails:
		ticket_type = (
			frappe.get_cached_value("Event Ticket Type", str(self.ticket.ticket_type), "title")
			if self.ticket.ticket_type
			else None
		)

		return TicketCheckinDetails(
			id=self.ticket.name,
			attendee_name=self.ticket.attendee_name,
			attendee_email=self.ticket.attendee_email,
			event_title=self.event.title,
			ticket_type=ticket_type or self.ticket.ticket_type,
			venue=self.event.get_venue_name(),
			start_date=self.event.start_date,
			start_time=self.event.start_time,
			end_date=self.event.end_date,
			end_time=self.event.end_time,
			is_checked_in=checkin_state.get("is_checked_in", False),
			check_in_time=checkin_state.get("check_in_time"),
			check_in_date=checkin_state.get("check_in_date"),
			booking_id=self.ticket.booking,
			add_ons=self.add_ons(),
		)

	def add_ons(self) -> list[TicketAddOn]:
		rows = frappe.db.get_all(
			"Ticket Add-on Value",
			filters={"parent": self.ticket_id},
			fields=[
				"add_on",
				"add_on.title as add_on_title",
				"add_on.user_selects_option as add_on_selects_option",
				"value",
				"price",
				"currency",
			],
		)
		return [TicketAddOn(**row) for row in rows]

	def payment_details(self) -> PaymentDetails | None:
		if not self.ticket.booking:
			return None

		payments = frappe.db.get_all(
			"Event Payment",
			filters={
				"reference_doctype": "Event Booking",
				"reference_docname": self.ticket.booking,
				"payment_received": 1,
			},
			fields=["name", "amount", "currency"],
			limit=1,
		)
		if not payments:
			return None

		payment = payments[0]
		# Event Payment is named by autoincrement, so its name arrives as an int.
		return PaymentDetails(name=cstr(payment.name), amount=payment.amount, currency=payment.currency)
