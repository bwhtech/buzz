from collections import defaultdict
from datetime import datetime

import frappe
from frappe.query_builder.functions import Count
from frappe.utils import today
from pypika.terms import Criterion, ExistsCriterion, ValueWrapper

from buzz.api.events.exceptions import ZoneNotFound
from buzz.api.events.schemas import ZoneOption, ZoneStatus
from buzz.api.filters.conditions import ListConditions
from buzz.api.filters.schemas import FilterField
from buzz.events.doctype.event_check_in_zone.event_check_in_zone import (
	ONCE_PER_EVENT,
	enabled_zones,
)

CHECKED_IN_KEY = "checked_in"


class GuestConditions(ListConditions):
	"""Guest filters on Event Ticket, resolving event-wide attendance against Event Check In."""

	def __init__(self, event: str, fields: list[FilterField], answer_parents: dict):
		super().__init__("Event Ticket", fields, answer_parents, event=event)

	def _add_qb_condition(
		self,
		key: str,
		operator: str,
		value,
		table,
		standard_filters: list[list],
		exists_criteria: list[Criterion],
	) -> None:
		if key == CHECKED_IN_KEY and self.fields[key].section == "standard":
			criterion = self.checked_in_criterion(table, operator, value)
			if criterion is not None:
				exists_criteria.append(criterion)
			return
		super()._add_qb_condition(key, operator, value, table, standard_filters, exists_criteria)

	def checked_in_criterion(self, ticket_table, operator: str, value) -> Criterion | None:
		values = value if isinstance(value, list) else [value]
		selected = {str(item) for item in values} & {"0", "1"}
		if operator == "not in":
			selected = {"0", "1"} - selected
		if selected == {"0", "1"}:
			return None
		if not selected:
			return ValueWrapper(1) == ValueWrapper(0)
		return any_checkin_criterion(self.event, ticket_table, selected == {"1"})


def any_checkin_criterion(event: str, ticket_table, is_checked_in: bool) -> Criterion:
	"""Whether a ticket has any submitted check-in on this event, across any zone or date."""
	checkin = frappe.qb.DocType("Event Check In")
	subquery = (
		frappe.qb.from_(checkin)
		.select(ValueWrapper(1))
		.where(
			(checkin.event == str(event)) & (checkin.docstatus == 1) & (checkin.ticket == ticket_table.name)
		)
	)
	criterion = ExistsCriterion(subquery)
	return criterion if is_checked_in else criterion.negate()


class GuestZones:
	"""The event's enabled check-in zones, and who has checked in at each."""

	def __init__(
		self,
		event: str,
		load_counts: bool = True,
		*,
		zones: list[frappe._dict] | None = None,
		ticket_types: dict[str, set[str]] | None = None,
	):
		self.event = str(event)
		self.zones = zones if zones is not None else enabled_zones(self.event)
		self.zones_by_name = {str(zone.name): zone for zone in self.zones}
		self.ticket_types = ticket_types if ticket_types is not None else self.zone_ticket_types()
		self.counts_by_zone, self._any_zone_count = (
			zone_checkin_counts(self.event, self.zones) if load_counts and self.zones else ({}, 0)
		)
		self.page_arrivals: defaultdict[str, dict[str, datetime]] = defaultdict(dict)

	def zone_ticket_types(self) -> dict[str, set[str]]:
		if not self.zones:
			return defaultdict(set)
		link = frappe.qb.DocType("Event Check-in Zone Ticket Type")
		rows = (
			frappe.qb.from_(link)
			.select(link.parent, link.ticket_type)
			.where(link.parent.isin([zone.name for zone in self.zones]))
		).run(as_dict=True)
		types = defaultdict(set)
		for row in rows:
			types[str(row.parent)].add(str(row.ticket_type))
		return types

	def resolve_zone(self, zone: str | None) -> str:
		if zone:
			match = next((row.name for row in self.zones if str(row.name) == str(zone)), None)
		else:
			match = next((row.name for row in self.zones if row.is_default), None)
		if not match:
			ZoneNotFound.throw()
		return str(match)

	def load_page_arrivals(self, tickets: list[str]) -> None:
		if not tickets or not self.zones:
			self.page_arrivals = defaultdict(dict)
			return
		self.page_arrivals = ticket_zone_arrivals(self.event, tickets, self.zones_by_name)

	def checked_in_count(self, zone: str) -> int:
		return self.counts_by_zone.get(str(zone), 0)

	def checked_in_criterion(self, zone: str, ticket_table, is_checked_in: bool):
		zone_row = self.zones_by_name[str(zone)]
		checkin = frappe.qb.DocType("Event Check In")
		condition = (
			(checkin.event == self.event)
			& (checkin.docstatus == 1)
			& (checkin.zone == str(zone_row.name))
			& (checkin.ticket == ticket_table.name)
		)
		if zone_row.repeat_rule != ONCE_PER_EVENT:
			condition = condition & (checkin.date == today())
		criterion = ExistsCriterion(frappe.qb.from_(checkin).select(ValueWrapper(1)).where(condition))
		return criterion if is_checked_in else criterion.negate()

	def allows(self, zone: str, ticket_type: str | None) -> bool:
		allowed = self.ticket_types.get(zone)
		return not allowed or str(ticket_type) in allowed

	def statuses(self, ticket: str, ticket_type: str | None) -> list[ZoneStatus]:
		return [
			ZoneStatus(
				name=zone.name,
				title=zone.title,
				allowed=self.allows(zone.name, ticket_type),
				checked_in_at=self.page_arrivals[str(zone.name)].get(ticket),
			)
			for zone in self.zones
		]

	def options(self, ticket_counts: dict[str, int] | None = None) -> list[ZoneOption]:
		total = sum(ticket_counts.values()) if ticket_counts is not None else None
		return [
			ZoneOption(
				name=zone.name,
				title=zone.title,
				color=zone.color or "gray",
				is_default=bool(zone.is_default),
				checked_in=self.counts_by_zone.get(str(zone.name), 0),
				eligible=self.eligible(zone.name, ticket_counts, total),
			)
			for zone in self.zones
		]

	def eligible(
		self, zone: str, ticket_counts: dict[str, int] | None = None, total: int | None = None
	) -> int:
		if ticket_counts is not None:
			if types := self.ticket_types.get(zone):
				return sum(ticket_counts.get(ticket_type, 0) for ticket_type in types)
			return total if total is not None else sum(ticket_counts.values())
		filters = {"event": self.event, "docstatus": 1}
		if types := self.ticket_types.get(zone):
			filters["ticket_type"] = ["in", list(types)]
		return frappe.db.count("Event Ticket", filters)

	def checked_in_any_zone(self) -> int:
		return self._any_zone_count


def zone_checkin_counts(event: str, zones: list[frappe._dict]) -> tuple[dict[str, int], int]:
	"""Distinct checked-in ticket counts per enabled zone and across all enabled zones in one ROLLUP query."""
	if not zones:
		return {}, 0
	once_zones = [str(zone.name) for zone in zones if zone.repeat_rule == ONCE_PER_EVENT]
	daily_zones = [str(zone.name) for zone in zones if zone.repeat_rule != ONCE_PER_EVENT]
	checkin = frappe.qb.DocType("Event Check In")
	ticket = frappe.qb.DocType("Event Ticket")
	zone_criteria = []
	if once_zones:
		zone_criteria.append(checkin.zone.isin(once_zones))
	if daily_zones:
		zone_criteria.append(checkin.zone.isin(daily_zones) & (checkin.date == today()))
	rows = (
		frappe.qb.from_(checkin)
		.join(ticket)
		.on(ticket.name == checkin.ticket)
		.select(checkin.zone, Count(checkin.ticket).distinct())
		.where(
			(checkin.event == event)
			& (checkin.docstatus == 1)
			& (ticket.docstatus == 1)
			& Criterion.any(zone_criteria)
		)
		.groupby(checkin.zone)
		.rollup(vendor="mysql")  # MariaDB takes GROUP BY ... WITH ROLLUP, not ROLLUP(...)
	).run()
	counts: dict[str, int] = {}
	any_count = 0
	for zone, count in rows:
		if zone is None:
			any_count = count or 0
		else:
			counts[str(zone)] = count or 0
	return counts, any_count


def ticket_zone_arrivals(
	event: str, tickets: list[str], zones_by_name: dict[str, frappe._dict]
) -> defaultdict[str, dict[str, datetime]]:
	"""Check-in timestamps for only the current page's tickets across enabled zones."""
	checkin = frappe.qb.DocType("Event Check In")
	rows = (
		frappe.qb.from_(checkin)
		.select(checkin.zone, checkin.ticket, checkin.creation, checkin.date)
		.where(
			(checkin.event == event)
			& (checkin.docstatus == 1)
			& checkin.ticket.isin(tickets)
			& checkin.zone.isin(list(zones_by_name))
		)
	).run(as_dict=True)
	today_date = frappe.utils.getdate(today())
	arrivals = defaultdict(dict)
	for row in rows:
		zone_row = zones_by_name.get(str(row.zone))
		if not zone_row:
			continue
		if zone_row.repeat_rule == ONCE_PER_EVENT or frappe.utils.getdate(row.date) == today_date:
			arrivals[str(row.zone)][row.ticket] = row.creation
	return arrivals
