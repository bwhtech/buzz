import json

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, now_datetime, today

from buzz.api.events import get_event_check_ins
from buzz.api.events.exceptions import CannotManageEvent
from buzz.api.filters.exceptions import InvalidFilter
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	EventCheckInFactory,
	EventCheckinZoneFactory,
	EventTicketFactory,
	UserFactory,
)


class TestGetEventCheckIns(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = UserFactory.create_once("check-ins-owner@example.com").name
		cls.team = BuzzTeamFactory.create_owned_by(cls.owner).name

	def setUp(self):
		self.event = str(BuzzEventFactory.create(team=self.team).name)

	def test_newest_scan_comes_first(self):
		self.scan("Ana", minutes_ago=30)
		self.scan("Bo", minutes_ago=10)

		self.assertEqual(self.names(self.check_ins()), ["Bo", "Ana"])

	def test_a_row_names_the_zone_its_colour_and_the_ticket_type(self):
		lunch = EventCheckinZoneFactory.create(event=self.event, title="Lunch", color="green").name
		self.scan("Ana", zone=lunch)

		row = self.check_ins().check_ins[0]

		self.assertEqual((row.zone_title, row.zone_color), ("Lunch", "green"))
		self.assertEqual(row.attendee_email, "ana@example.com")
		self.assertIsNotNone(row.ticket_type)

	def test_a_page_says_whether_another_follows(self):
		for minutes_ago in (3, 2, 1):
			self.scan(f"Guest{minutes_ago}", minutes_ago=minutes_ago)

		first, last = self.check_ins(limit=2), self.check_ins(start=2, limit=2)

		self.assertEqual((len(first.check_ins), first.has_next_page), (2, True))
		self.assertEqual((len(last.check_ins), last.has_next_page), (1, False))

	def test_narrows_to_a_zone(self):
		lunch = EventCheckinZoneFactory.create(event=self.event, title="Lunch").name
		self.scan("Ana")
		self.scan("Bo", zone=lunch)

		self.assertEqual(self.names(self.check_ins(filters=where("zone", "in", [lunch]))), ["Bo"])

	def test_leaves_out_a_ticket_type(self):
		self.scan("Ana")
		bo = self.scan("Bo")
		bo_type = frappe.db.get_value("Event Ticket", bo, "ticket_type")

		self.assertEqual(
			self.names(self.check_ins(filters=where("ticket_type", "not in", [bo_type]))), ["Ana"]
		)

	def test_narrows_to_who_checked_the_guest_in(self):
		self.scan("Ana")
		bo = self.scan("Bo")
		frappe.db.set_value("Event Check In", {"ticket": bo}, "owner", self.owner)

		check_ins = self.check_ins(filters=where("checked_in_by", "in", [self.owner]))

		self.assertEqual(self.names(check_ins), ["Bo"])
		self.assertIn(self.owner, [option.value for option in self.field(check_ins, "checked_in_by").options])

	def test_offers_the_event_zones_to_filter_on(self):
		lunch = EventCheckinZoneFactory.create(event=self.event, title="Lunch").name

		zones = self.field(self.check_ins(), "zone").options

		self.assertIn((lunch, "Lunch"), [(option.value, option.label) for option in zones])

	def test_an_unknown_filter_is_refused(self):
		with self.assertRaises(InvalidFilter):
			self.check_ins(filters=where("owner", "in", ["Administrator"]))

	def test_narrows_to_a_day_and_lists_every_day_with_a_scan(self):
		yesterday = add_days(today(), -1)
		self.scan("Ana", date=yesterday)
		self.scan("Bo")

		check_ins = self.check_ins(date=yesterday)

		self.assertEqual(self.names(check_ins), ["Ana"])
		self.assertEqual(
			[(str(day.date), day.count) for day in check_ins.days], [(today(), 1), (yesterday, 1)]
		)

	def test_search_matches_the_guest(self):
		self.scan("Ana")
		self.scan("Bartholomew")

		self.assertEqual(self.names(self.check_ins(search="bartholomew")), ["Bartholomew"])

	def test_a_cancelled_ticket_drops_out(self):
		self.scan("Ana")
		ticket = self.scan("Bo")
		frappe.db.set_value("Event Ticket", ticket, "docstatus", 2)

		self.assertEqual(self.names(self.check_ins()), ["Ana"])

	def test_someone_outside_the_team_is_refused(self):
		outsider = UserFactory.create_once("check-ins-outsider@example.com").name

		with self.set_user(outsider), self.assertRaises(CannotManageEvent):
			get_event_check_ins(self.event)

	def scan(self, first_name: str, minutes_ago: int = 0, **values) -> str:
		"""Scans a test writes land in the same second, so `creation` is set to order them."""
		ticket = EventTicketFactory.create(
			"submitted",
			event=self.event,
			first_name=first_name,
			attendee_email=f"{first_name.lower()}@example.com",
		).name
		scan = EventCheckInFactory.create(event=self.event, ticket=ticket, **values).name
		scanned_at = add_to_date(now_datetime(), minutes=-minutes_ago)
		frappe.db.set_value("Event Check In", scan, "creation", scanned_at, update_modified=False)
		return ticket

	def check_ins(self, **arguments):
		with self.set_user(self.owner):
			return get_event_check_ins(self.event, **arguments)

	def names(self, check_ins) -> list[str]:
		return [row.attendee_name for row in check_ins.check_ins]

	def field(self, check_ins, key: str):
		return next(field for field in check_ins.filter_fields if field.key == key)


def where(key: str, operator: str, values: list) -> str:
	return json.dumps([[key, operator, values]])
