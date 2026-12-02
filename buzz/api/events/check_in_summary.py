from collections import Counter, defaultdict

import frappe
from frappe.query_builder.functions import Count, Min
from frappe.utils import get_datetime, getdate, now_datetime, today

from buzz.api.events.guest_zones import GuestZones
from buzz.api.events.schemas import CheckInArrivals, CheckInDay, CheckInSummary, ZoneSummary
from buzz.api.events.services import ensure_event_team_access, registrations_by_type


class CheckInSummaryBuilder:
	"""How many guests checked in at each zone, on one day or over the whole event.

	The whole event is its own days only: a scan on a test run before the event, or a
	late one after it, shows on its own day but adds to no total.
	"""

	def __init__(self, event: str, date: str | None = None):
		self.doc = ensure_event_team_access(event, "guests")
		self.event = str(self.doc.name)
		self.date = getdate(date) if date else None
		self.zones = GuestZones(self.event, load_counts=False)
		self.checkin = frappe.qb.DocType("Event Check In")
		self.ticket = frappe.qb.DocType("Event Ticket")

	def build(self) -> CheckInSummary:
		by_type = registrations_by_type(self.event)
		per_zone, any_zone = self.distinct_counts()
		days_by_zone = self.days_by_zone()
		return CheckInSummary(
			title=self.doc.title,
			start_date=self.doc.start_date,
			end_date=self.doc.end_date,
			day=self.date,
			total=sum(by_type.values()),
			checked_in=any_zone,
			zones=[self.zone_summary(zone, by_type, per_zone, days_by_zone) for zone in self.zones.zones],
			days=self.days(),
			arrivals=self.arrivals() if self.is_live() else None,
		)

	def zone_summary(self, zone, by_type, per_zone, days_by_zone) -> ZoneSummary:
		name = str(zone.name)
		return ZoneSummary(
			name=name,
			title=zone.title,
			color=zone.color or "gray",
			is_default=bool(zone.is_default),
			eligible=self.zones.eligible(name, by_type),
			checked_in=per_zone.get(name, 0),
			days=days_by_zone.get(name, []),
		)

	def scans(self):
		zones = [str(zone.name) for zone in self.zones.zones] or [""]
		return (
			frappe.qb.from_(self.checkin)
			.inner_join(self.ticket)
			.on(self.ticket.name == self.checkin.ticket)
			.where(
				(self.checkin.event == self.event)
				& (self.checkin.docstatus == 1)
				& (self.ticket.docstatus == 1)
				& self.checkin.zone.isin(zones)
			)
		)

	def in_scope(self, query):
		if self.date:
			return query.where(self.checkin.date == self.date)
		if self.doc.start_date:
			end = self.doc.end_date or self.doc.start_date
			return query.where(self.checkin.date[self.doc.start_date : end])
		return query

	def distinct_counts(self) -> tuple[dict[str, int], int]:
		guests = Count(self.checkin.ticket).distinct().as_("count")
		rows = (self.in_scope(self.scans()).select(self.checkin.zone, guests).groupby(self.checkin.zone)).run(
			as_dict=True
		)
		any_zone = self.in_scope(self.scans()).select(guests).run()
		return {str(row.zone): row.count for row in rows}, any_zone[0][0] if any_zone else 0

	def days_by_zone(self) -> dict[str, list[CheckInDay]]:
		rows = (
			self.scans()
			.select(self.checkin.zone, self.checkin.date, Count(self.checkin.ticket).distinct().as_("count"))
			.groupby(self.checkin.zone, self.checkin.date)
			.orderby(self.checkin.date)
		).run(as_dict=True)
		days = defaultdict(list)
		for row in rows:
			days[str(row.zone)].append(CheckInDay(date=row.date, count=row.count))
		return days

	def days(self) -> list[CheckInDay]:
		rows = (
			self.scans()
			.select(self.checkin.date, Count(self.checkin.ticket).distinct().as_("count"))
			.groupby(self.checkin.date)
			.orderby(self.checkin.date)
		).run(as_dict=True)
		return [CheckInDay(**row) for row in rows]

	def is_live(self) -> bool:
		start = self.doc.start_date
		return bool(start) and getdate(start) <= getdate() <= getdate(self.doc.end_date or start)

	def arrivals(self) -> list[CheckInArrivals]:
		"""Guests by the hour of their first scan today, every hour from the first one to now."""
		first_scans = (
			self.scans()
			.where(self.checkin.date == today())
			.select(Min(self.checkin.creation))
			.groupby(self.checkin.ticket)
		).run(pluck=True)
		by_hour = Counter(get_datetime(scan).hour for scan in first_scans)
		if not by_hour:
			return []
		hours = range(min(by_hour), max(now_datetime().hour, max(by_hour)) + 1)
		return [CheckInArrivals(hour=f"{hour:02d}:00", count=by_hour[hour]) for hour in hours]
