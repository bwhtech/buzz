import frappe
from frappe.query_builder.functions import Count
from frappe.utils import getdate

from buzz.api.events.schemas import CheckInDay, EventCheckInRow, EventCheckIns
from buzz.api.events.services import ensure_event_team_access

CHECK_INS_PAGE_SIZE = 50


class CheckInList:
	"""An event's scans, newest first, for the team that can read its guests.

	Only scans of submitted tickets count, the same ones the zone totals count.
	"""

	def __init__(self, event: str):
		self.event = str(ensure_event_team_access(event, "guests").name)
		self.checkin = frappe.qb.DocType("Event Check In")
		self.ticket = frappe.qb.DocType("Event Ticket")

	def page(
		self, start: int, limit: int, zone: str | None, date: str | None, search: str | None
	) -> EventCheckIns:
		limit = max(1, min(int(limit), 100))
		query = self.filtered(zone, date, search)
		# One row past the page says whether another page follows, without a count.
		rows = self.with_details(query).limit(limit + 1).offset(max(0, int(start))).run(as_dict=True)
		return EventCheckIns(
			check_ins=[EventCheckInRow(**row) for row in rows[:limit]],
			has_next_page=len(rows) > limit,
			days=self.days(),
		)

	def scans(self):
		return (
			frappe.qb.from_(self.checkin)
			.inner_join(self.ticket)
			.on(self.ticket.name == self.checkin.ticket)
			.where(
				(self.checkin.event == self.event)
				& (self.checkin.docstatus == 1)
				& (self.ticket.docstatus == 1)
			)
		)

	def filtered(self, zone: str | None, date: str | None, search: str | None):
		query = self.scans()
		if zone:
			query = query.where(self.checkin.zone == zone)
		if date:
			query = query.where(self.checkin.date == getdate(date))
		if term := (search or "").strip():
			pattern = f"%{term}%"
			query = query.where(
				self.ticket.attendee_name.like(pattern)
				| self.ticket.attendee_email.like(pattern)
				| self.ticket.name.like(pattern)
			)
		return query

	def with_details(self, query):
		zone = frappe.qb.DocType("Event Check-in Zone")
		ticket_type = frappe.qb.DocType("Event Ticket Type")
		user = frappe.qb.DocType("User")
		return (
			query.left_join(zone)
			.on(zone.name == self.checkin.zone)
			.left_join(ticket_type)
			.on(ticket_type.name == self.ticket.ticket_type)
			.left_join(user)
			.on(user.name == self.checkin.owner)
			.select(
				self.checkin.name,
				self.checkin.ticket,
				self.ticket.attendee_name,
				ticket_type.title.as_("ticket_type"),
				self.checkin.zone,
				zone.title.as_("zone_title"),
				zone.color.as_("zone_color"),
				self.checkin.date,
				self.checkin.creation.as_("checked_in_at"),
				user.full_name.as_("checked_in_by"),
			)
			.orderby(self.checkin.creation, order=frappe.qb.desc)
			.orderby(self.checkin.name, order=frappe.qb.desc)
		)

	def days(self) -> list[CheckInDay]:
		rows = (
			self.scans()
			.select(self.checkin.date, Count("*").as_("count"))
			.groupby(self.checkin.date)
			.orderby(self.checkin.date, order=frappe.qb.desc)
		).run(as_dict=True)
		return [CheckInDay(**row) for row in rows]
