# Copyright (c) 2025, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.query_builder.functions import Count, Sum

from buzz.booking_permissions import ensure_guests_access, guest_section_events


def execute(filters: dict | None = None):
	"""Return columns and data for the report.

	This is the main entry point for the report. It accepts the filters as a
	dictionary and should return columns and data. It is called by the framework
	every time the report is refreshed or a filter is updated.
	"""
	columns = get_columns()
	data = get_data(filters)

	return columns, data


def get_columns() -> list[dict]:
	"""Return columns for the report.

	One field definition per column, just like a DocType field definition.
	"""
	return [
		{
			"label": _("Event"),
			"fieldname": "event",
			"fieldtype": "Link",
			"options": "Buzz Event",
			"width": 200,
		},
		{
			"label": _("Number of Tickets Sold"),
			"fieldname": "num_tickets_sold",
			"fieldtype": "Int",
		},
		{"label": _("Number of Add-ons Sold"), "fieldname": "num_add_ons_sold", "fieldtype": "Int"},
		{"label": _("Ticket Sales"), "fieldname": "sales", "fieldtype": "Currency"},
	]


def get_data(filters: dict | None = None) -> list[dict]:
	"""Return data for the report.

	The report data is a list of rows, with each row being a list of cell values.
	"""
	event = (filters or {}).get("event")
	ensure_guests_access(event)

	events = [event] if event else guest_section_events()
	return _summaries_for_events(events)


def _summaries_for_events(events: list) -> list[dict]:
	if not events:
		return []

	event_ids = [str(ev) for ev in events]
	ticket = frappe.qb.DocType("Event Ticket")
	ticket_rows = (
		frappe.qb.from_(ticket)
		.select(ticket.event, Count(ticket.name))
		.where((ticket.docstatus == 1) & ticket.event.isin(event_ids))
		.groupby(ticket.event)
	).run()
	ticket_counts = {str(ev): count for ev, count in ticket_rows}

	booking = frappe.qb.DocType("Event Booking")
	sales_rows = (
		frappe.qb.from_(booking)
		.select(booking.event, Sum(booking.total_amount))
		.where((booking.docstatus == 1) & booking.event.isin(event_ids))
		.groupby(booking.event)
	).run()
	booking_sales = {str(ev): total for ev, total in sales_rows}

	add_on_counts: dict[str, int] = {}
	if ticket_counts:
		tav = frappe.qb.DocType("Ticket Add-on Value")
		add_on_rows = (
			frappe.qb.from_(tav)
			.inner_join(ticket)
			.on(tav.parent == ticket.name)
			.select(ticket.event, Count(tav.name))
			.where(
				(tav.parenttype == "Event Ticket")
				& (tav.parentfield == "add_ons")
				& (ticket.docstatus == 1)
				& ticket.event.isin(event_ids)
			)
			.groupby(ticket.event)
		).run()
		add_on_counts = {str(ev): count for ev, count in add_on_rows}

	return [
		{
			"event": ev,
			"num_tickets_sold": ticket_counts.get(str(ev), 0),
			"num_add_ons_sold": add_on_counts.get(str(ev), 0),
			"sales": booking_sales.get(str(ev)),
		}
		for ev in events
	]


def get_summary_for_event(event: str) -> dict:
	"""Return summary data for the event.

	This function is used to get a summary of the event, such as total tickets sold,
	total add-ons sold, and total sales.
	"""
	return _summaries_for_events([event])[0]
