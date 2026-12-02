import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, getdate, now_datetime, today

from buzz.api.events import get_event_check_in_summary
from buzz.api.events.exceptions import CannotManageEvent
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	EventCheckInFactory,
	EventCheckinZoneFactory,
	EventTicketFactory,
	UserFactory,
)


class TestGetEventCheckInSummary(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = UserFactory.create_once("check-in-summary-owner@example.com").name
		cls.team = BuzzTeamFactory.create_owned_by(cls.owner).name

	def setUp(self):
		self.first_day = add_days(today(), -1)
		self.event = str(
			BuzzEventFactory.create(
				team=self.team, start_date=self.first_day, end_date=add_days(today(), 1)
			).name
		)
		self.entrance = frappe.db.get_value("Event Check-in Zone", {"event": self.event, "is_default": 1})
		self.ana, self.bo = self.ticket(), self.ticket()

	def test_a_daily_zone_counts_every_day_of_the_event_not_only_today(self):
		self.scan(self.ana, self.first_day)
		self.scan(self.bo, today())

		summary = self.summary()

		self.assertEqual((summary.zones[0].checked_in, summary.checked_in), (2, 2))

	def test_a_guest_back_on_a_second_day_counts_once(self):
		self.scan(self.ana, self.first_day)
		self.scan(self.ana, today())

		self.assertEqual(self.summary().zones[0].checked_in, 1)

	def test_one_day_counts_only_that_day(self):
		self.scan(self.ana, self.first_day)
		self.scan(self.bo, today())

		summary = self.summary(date=self.first_day)

		self.assertEqual((summary.zones[0].checked_in, summary.checked_in), (1, 1))
		self.assertEqual(summary.day, getdate(self.first_day))

	def test_a_scan_outside_the_event_shows_on_its_day_but_adds_to_no_total(self):
		before = add_days(self.first_day, -3)
		self.scan(self.ana, before)

		summary = self.summary()

		self.assertEqual(summary.checked_in, 0)
		self.assertEqual([(str(day.date), day.count) for day in summary.days], [(before, 1)])

	def test_each_zone_lists_its_guests_per_day(self):
		lunch = EventCheckinZoneFactory.create(event=self.event, title="Lunch").name
		self.scan(self.ana, self.first_day)
		self.scan(self.bo, self.first_day)
		self.scan(self.ana, today())
		self.scan(self.ana, today(), zone=lunch)

		days = {
			zone.title: [(str(day.date), day.count) for day in zone.days] for zone in self.summary().zones
		}

		self.assertEqual(days["Lunch"], [(today(), 1)])
		self.assertEqual(
			days[frappe.db.get_value("Event Check-in Zone", self.entrance, "title")],
			[(self.first_day, 2), (today(), 1)],
		)

	def test_counts_against_the_tickets_a_zone_lets_in(self):
		vip = str(EventTicketFactory.create("submitted", event=self.event).ticket_type)
		EventCheckinZoneFactory.create(event=self.event, title="Lounge", ticket_types=[{"ticket_type": vip}])

		zones = {zone.title: zone.eligible for zone in self.summary().zones}

		self.assertEqual((zones["Lounge"], self.summary().total), (1, 3))

	def test_someone_outside_the_team_is_refused(self):
		outsider = UserFactory.create_once("check-in-summary-outsider@example.com").name

		with self.set_user(outsider), self.assertRaises(CannotManageEvent):
			get_event_check_in_summary(self.event)

	def test_arrivals_count_a_guest_once_at_their_first_scan_today(self):
		two_hours_ago = add_to_date(now_datetime(), hours=-2)
		self.scan(self.ana, today(), creation=two_hours_ago)
		self.scan(self.ana, today())
		self.scan(self.bo, today())
		self.scan(self.bo, self.first_day)

		arrivals = self.summary().arrivals

		self.assertEqual([row.count for row in arrivals], [1, 0, 1])
		self.assertEqual(arrivals[0].hour, f"{two_hours_ago.hour:02d}:00")

	def test_no_arrivals_when_today_is_not_an_event_day(self):
		frappe.db.set_value("Buzz Event", self.event, "end_date", self.first_day)

		self.assertIsNone(self.summary().arrivals)

	def ticket(self) -> str:
		return EventTicketFactory.create("submitted", event=self.event).name

	def scan(self, ticket: str, date: str, creation=None, **values):
		name = EventCheckInFactory.create(event=self.event, ticket=ticket, date=date, **values).name
		if creation:
			frappe.db.set_value("Event Check In", name, "creation", creation)

	def summary(self, **arguments):
		with self.set_user(self.owner):
			return get_event_check_in_summary(self.event, **arguments)
