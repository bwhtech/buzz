from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from buzz.events.report.event_attendance_summary.event_attendance_summary import get_check_in_dates
from buzz.tests.factories import (
	BuzzEventFactory,
	EventCheckInFactory,
	EventCheckinZoneFactory,
	EventTicketFactory,
)


class TestCheckInDates(IntegrationTestCase):
	def setUp(self):
		self.event = str(BuzzEventFactory.create().name)
		self.zone = EventCheckinZoneFactory.create(event=self.event).name
		self.ticket = EventTicketFactory.create("submitted", event=self.event).name

	def scan(self, date: str, zone: str | None = None, **values):
		return EventCheckInFactory.create(
			event=self.event, ticket=self.ticket, zone=zone or self.zone, date=date, **values
		)

	def test_each_day_once_in_order(self):
		yesterday = add_days(today(), -1)
		self.scan(today())
		self.scan(yesterday)
		self.scan(today())

		self.assertEqual(
			[str(day) for day in get_check_in_dates(self.event, self.zone)], [yesterday, today()]
		)

	def test_only_submitted_check_ins_at_the_zone(self):
		self.scan(add_days(today(), -2), docstatus=0)
		self.scan(add_days(today(), -1)).cancel()
		other_zone = EventCheckinZoneFactory.create(event=self.event).name
		self.scan(today(), zone=other_zone)

		self.assertEqual(get_check_in_dates(self.event, self.zone), [])
