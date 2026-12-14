import frappe
from frappe.tests import IntegrationTestCase

from buzz.api.booking.services import create_add_on_doc
from buzz.events.report.event_overview.event_overview import execute, get_data
from buzz.tests.factories import (
	BuzzEventFactory,
	EventBookingFactory,
	EventTicketFactory,
	EventTicketTypeFactory,
	TicketAddOnFactory,
)


class TestEventOverviewReport(IntegrationTestCase):
	def _paid_booking(self, event: str, ticket_type: str, add_on_doc: str | None = None):
		attendee = {"ticket_type": ticket_type, "first_name": "Guest", "email": "guest@example.com"}
		if add_on_doc:
			attendee["add_ons"] = add_on_doc
		booking = EventBookingFactory.create(event=event, attendees=[attendee])
		booking.submit()
		return booking

	def test_single_event_summarizes_submitted_tickets_add_ons_and_sales(self):
		event = str(BuzzEventFactory.create().name)
		paid_type = EventTicketTypeFactory.create("paid", event=event)
		add_on = TicketAddOnFactory.create(event=event, user_selects_option=1, options="S\nM\nL")
		add_on_values = create_add_on_doc("Guest", [{"add_on": add_on.name, "value": "M"}])
		self._paid_booking(event, paid_type.name, add_on_doc=add_on_values.name)

		# Draft booking and draft/cancelled tickets must not be counted.
		EventBookingFactory.create(
			event=event,
			attendees=[{"ticket_type": paid_type.name, "first_name": "Draft", "email": "draft@example.com"}],
		)
		EventTicketFactory.create(event=event, ticket_type=paid_type.name)

		rows = get_data({"event": event})

		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0]["event"], event)
		self.assertEqual(rows[0]["num_tickets_sold"], 1)
		self.assertEqual(rows[0]["num_add_ons_sold"], 1)
		self.assertEqual(rows[0]["sales"], 500)

	def test_empty_event_returns_zero_counts_and_none_sales(self):
		event = BuzzEventFactory.create().name

		rows = get_data({"event": event})

		self.assertEqual(
			rows,
			[{"event": event, "num_tickets_sold": 0, "num_add_ons_sold": 0, "sales": None}],
		)

	def test_all_events_report_runs_in_constant_queries(self):
		events = [BuzzEventFactory.create().name for _ in range(5)]
		paid_type = EventTicketTypeFactory.create("paid", event=events[0])
		add_on = TicketAddOnFactory.create(event=events[0], user_selects_option=1, options="One")
		for index in range(3):
			ticket_type = (
				paid_type if index == 0 else EventTicketTypeFactory.create("paid", event=events[index])
			)
			add_on_doc = (
				create_add_on_doc(f"Guest {index}", [{"add_on": add_on.name, "value": "One"}]).name
				if index == 0
				else None
			)
			self._paid_booking(events[index], ticket_type.name, add_on_doc=add_on_doc)

		# Warm DocType metadata once before asserting query count bounds.
		frappe.get_meta("Buzz Event")
		frappe.get_meta("Event Ticket")
		frappe.get_meta("Event Booking")
		frappe.get_meta("Ticket Add-on Value")

		with self.assertQueryCount(8):
			columns, data = execute({})

		self.assertEqual(len(columns), 4)
		by_event = {str(row["event"]): row for row in data}
		for ev in events:
			self.assertIn(str(ev), by_event)
		self.assertEqual(by_event[str(events[0])]["num_tickets_sold"], 1)
		self.assertEqual(by_event[str(events[0])]["num_add_ons_sold"], 1)
		self.assertEqual(by_event[str(events[4])]["num_tickets_sold"], 0)
		self.assertIsNone(by_event[str(events[4])]["sales"])

	def test_no_filters_reports_every_event(self):
		event = str(BuzzEventFactory.create().name)

		_columns, data = execute(None)

		self.assertIn(event, {str(row["event"]) for row in get_data(None)})
		self.assertIn(event, {str(row["event"]) for row in data})
