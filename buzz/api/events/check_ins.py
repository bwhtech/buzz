import frappe
from frappe import _
from frappe.query_builder.functions import Coalesce, Count, NullIf
from frappe.utils import getdate

from buzz.api.events.schemas import CheckInDay, EventCheckInRow, EventCheckIns
from buzz.api.events.services import ensure_event_team_access
from buzz.api.filters.conditions import ListConditions, filter_field, is_blank
from buzz.api.filters.pagination import clamp_page
from buzz.api.filters.schemas import FilterField

CHECK_INS_PAGE_SIZE = 50


def submitted_scans(event: str):
	"""An event's submitted scans of submitted tickets, joined to their ticket."""
	checkin, ticket = frappe.qb.DocType("Event Check In"), frappe.qb.DocType("Event Ticket")
	return (
		frappe.qb.from_(checkin)
		.inner_join(ticket)
		.on(ticket.name == checkin.ticket)
		.where((checkin.event == event) & (checkin.docstatus == 1) & (ticket.docstatus == 1))
	)


class CheckInList:
	"""An event's scans, newest first, for the team that can read its guests.

	Only scans of submitted tickets count, the same ones the zone totals count.
	"""

	def __init__(self, event: str):
		self.event = str(ensure_event_team_access(event, "guests").name)
		self.checkin = frappe.qb.DocType("Event Check In")
		self.ticket = frappe.qb.DocType("Event Ticket")

	def page(
		self, start: int, limit: int, filters: str | None, date: str | None, search: str | None
	) -> EventCheckIns:
		start, limit, _ = clamp_page(start, limit)
		fields = self.filter_fields()
		query = self.filtered(self.filter_criteria(filters, fields), date, search)
		# One row past the page says whether another page follows, without a count.
		rows = self.with_details(query).limit(limit + 1).offset(start).run(as_dict=True)
		return EventCheckIns(
			check_ins=[EventCheckInRow(**row) for row in rows[:limit]],
			has_next_page=len(rows) > limit,
			days=self.days(),
			filter_fields=fields,
		)

	def scans(self):
		return submitted_scans(self.event)

	def filtered(self, criteria: list, date: str | None, search: str | None):
		query = self.scans()
		for criterion in criteria:
			query = query.where(criterion)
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
				self.ticket.attendee_email,
				ticket_type.title.as_("ticket_type"),
				self.checkin.zone,
				zone.title.as_("zone_title"),
				zone.color.as_("zone_color"),
				self.checkin.date,
				self.checkin.creation.as_("checked_in_at"),
				Coalesce(NullIf(user.full_name, ""), self.checkin.owner).as_("checked_in_by"),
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

	def filter_fields(self) -> list[FilterField]:
		return [
			filter_field("ticket_type", _("Ticket type"), "Link", self.options("Event Ticket Type")),
			filter_field("zone", _("Zone"), "Link", self.options("Event Check-in Zone")),
			filter_field("checked_in_by", _("Checked in by"), "Link", self.scanners()),
		]

	def options(self, doctype: str) -> list[tuple[str, str]]:
		rows = frappe.get_all(
			doctype, filters={"event": self.event}, fields=["name", "title"], order_by="creation asc"
		)
		return [(str(row.name), row.title or str(row.name)) for row in rows]

	def scanners(self) -> list[tuple[str, str]]:
		user = frappe.qb.DocType("User")
		rows = (
			self.scans()
			.left_join(user)
			.on(user.name == self.checkin.owner)
			.select(self.checkin.owner, user.full_name)
			.distinct()
			.orderby(user.full_name)
		).run()
		return [(owner, full_name or owner) for owner, full_name in rows]

	def filter_criteria(self, filters: str | None, fields: list[FilterField]) -> list:
		"""Each `[field, "in" | "not in", values]` the dashboard keeps in its URL, as a criterion."""
		columns = {
			"ticket_type": self.ticket.ticket_type,
			"zone": self.checkin.zone,
			"checked_in_by": self.checkin.owner,
		}
		criteria = []
		for key, operator, value in ListConditions("Event Check In", fields).parse(filters):
			if is_blank(operator, value):
				continue
			values = value if isinstance(value, list) else [value]
			column = columns[key]
			criteria.append(column.notin(values) if operator == "not in" else column.isin(values))
		return criteria
