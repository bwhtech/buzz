from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_datetime, today

from buzz.api.discovery.services import PublicEvent
from buzz.api.events.services import event_detail, update_event
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	EventTicketFactory,
	EventTicketTypeFactory,
	UserFactory,
)
from buzz.www.event.guest_summary import Guests, guest_summary, initials_of
from buzz.www.event.test_event_render import render
from buzz.www.markdown_pages import event_markdown

OWNER_EMAIL = "guest-summary-owner@example.com"


class TestGuestSummary(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = UserFactory.create_once(OWNER_EMAIL).name
		cls.team = BuzzTeamFactory.create_owned_by(cls.owner, team_name="Guest Summary Team").name

	def setUp(self):
		event = BuzzEventFactory.create(
			team=self.team, start_date=add_days(today(), 10), end_date=add_days(today(), 10)
		)
		self.event, self.route = str(event.name), event.route
		self.ticket_type = EventTicketTypeFactory.create(event=self.event).name
		self.set_event(show_guest_count=1)

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_off_by_default_and_runs_no_query(self):
		event = frappe.get_doc("Buzz Event", BuzzEventFactory.create(team=self.team).name)
		self.assertEqual(event.show_guest_count, 0)
		with self.assertQueryCount(0):
			self.assertIsNone(guest_summary(event))

	def test_hidden_without_guests(self):
		self.assertIsNone(self.summary())
		self.assertNotIn('class="aside-block going"', self.render())

	def test_hidden_when_registration_is_elsewhere(self):
		self.book("Asha Rao", "asha@guests.test")
		self.set_event(external_registration_page=1, registration_url="https://example.com/r")
		self.assertIsNone(self.summary())

	def test_one_person_with_three_tickets_counts_once(self):
		for email in ("asha@guests.test", "Asha@Guests.test", " asha@guests.test "):
			self.book("Asha Rao", email)
		self.assertEqual(Guests(self.event).count(), 1)

	def test_tickets_without_email_are_separate_guests(self):
		self.book("Asha Rao", "")
		self.book("Ben Roy", "")
		self.assertEqual(Guests(self.event).count(), 2)

	def test_cancelled_and_pending_tickets_do_not_count(self):
		self.book("Asha Rao", "asha@guests.test")
		# Not cancel(), which emails the guest and so needs an email account
		self.book("Ben Roy", "ben@guests.test").db_set("docstatus", 2)
		EventTicketFactory.create(
			event=self.event, ticket_type=self.ticket_type, attendee_email="draft@guests.test"
		)
		self.assertEqual(Guests(self.event).count(), 1)

	def test_one_guest_is_a_count_without_a_face(self):
		self.book("Asha Rao", "asha@guests.test")
		self.assert_line("1 going", faces=[])

	def test_up_to_four_guests_show_their_faces(self):
		self.book_crowd(3)
		self.assert_line("3 going", faces=["GC", "GB", "GA"])

	def test_five_guests_show_the_four_newest_and_the_rest(self):
		self.book_crowd(5)
		summary = self.assert_line("and 1 more is going", faces=["GE", "GD", "GC", "GB"])
		self.assertEqual(summary["spoken"], "5 going")

	def test_many_guests(self):
		self.book_crowd(7)
		self.assert_line("and 3 more are going", faces=["GG", "GF", "GE", "GD"])

	def test_a_face_takes_the_name_on_the_newest_ticket(self):
		older = self.book("Zed Young", "asha@guests.test")
		older.db_set("creation", get_datetime(older.creation) - timedelta(days=1))
		self.book("Asha Rao", "asha@guests.test")
		self.book("Ben Roy", "ben@guests.test")
		self.assert_line("2 going", faces=["BR", "AR"])

	def test_you_come_first(self):
		self.book("Yuvi Singh", OWNER_EMAIL.upper())
		self.book_crowd(5)
		frappe.set_user(self.owner)
		self.assert_line("You and 5 more are going", faces=["YS", "GE", "GD", "GC"])

	def test_one_buyer_with_many_tickets_does_not_hide_the_others(self):
		self.book("Asha Rao", "asha@guests.test")
		self.book("Ben Roy", "ben@guests.test")
		self.book("Bulk Buyer", "bulk@guests.test")
		with patch("buzz.www.event.guest_summary.RECENT_TICKETS", 1):
			self.assert_line("3 going", faces=["BB", "BR", "AR"])

	def test_only_you(self):
		self.book("Yuvi Singh", OWNER_EMAIL)
		frappe.set_user(self.owner)
		self.assert_line("You're going", faces=["YS"])

	def test_a_visitor_is_never_you(self):
		self.book("Yuvi Singh", OWNER_EMAIL)
		frappe.set_user("Guest")
		self.assertEqual(self.summary()["label"], "1 going")

	def test_past_event_says_went(self):
		self.book_crowd(6)
		past = add_days(today(), -3)
		self.set_event(start_date=past, end_date=past)
		summary = self.assert_line("and 2 more went", faces=["GF", "GE", "GD", "GC"])
		self.assertEqual((summary["heading"], summary["spoken"]), ("Went", "6 went"))

	def test_initials(self):
		cases = {
			"asha rao": "AR",
			"Asha Kumari Rao": "AK",
			"प्रिया शर्मा": "पश",
			"王小明": "王",
			"🎉 Asha 🇮🇳 Rao": "AR",
			"👨‍👩‍👧": "",
			"(Ben)": "B",
			"   ": "",
			None: "",
		}
		for name, initials in cases.items():
			self.assertEqual(initials_of(name), initials, name)

	def test_names_and_addresses_never_leave_the_server(self):
		self.book("Zephyrine Quillfeather", "zephyrine@secret.test")
		self.book("Barnaby Thistlewood", "barnaby@secret.test")
		update_event(self.event, is_published=1)

		outputs = {
			"html": self.render(),
			"markdown": event_markdown(self.route),
			"public api": str(PublicEvent.for_route(self.route).details()),
			"manage api and mcp": event_detail(self.event).model_dump_json(),
		}

		self.assertIn('class="aside-block going"', outputs["html"])
		for surface, output in outputs.items():
			for secret in ("Zephyrine", "Quillfeather", "Barnaby", "Thistlewood", "@secret.test"):
				self.assertNotIn(secret.lower(), output.lower(), f"{secret} leaked into {surface}")

	def test_manage_api_reads_and_saves_the_switch(self):
		self.book_crowd(2)
		detail = update_event(self.event, show_guest_count=False)
		self.assertEqual((detail.show_guest_count, detail.guest_count), (False, None))
		detail = update_event(self.event, show_guest_count=True)
		self.assertEqual((detail.show_guest_count, detail.guest_count), (True, 2))

	def book(self, name: str, email: str):
		first, _, last = name.partition(" ")
		ticket = EventTicketFactory.create(
			"submitted",
			event=self.event,
			ticket_type=self.ticket_type,
			first_name=first,
			last_name=last,
			attendee_email=email or "placeholder@guests.test",
		)
		if not email:
			ticket.db_set("attendee_email", None)
		return ticket

	def book_crowd(self, count: int):
		for letter in "ABCDEFG"[:count]:
			ticket = self.book(f"Guest {letter}son", f"guest-{letter}@guests.test")
			# A second apart, so "newest" never rests on the clock's resolution
			ticket.db_set(
				"creation", get_datetime(ticket.creation) - timedelta(minutes=10 - ord(letter) + ord("A"))
			)

	def assert_line(self, label: str, faces: list[str]) -> dict:
		summary = self.summary()
		self.assertEqual((summary["label"], summary["initials"]), (label, faces))
		return summary

	def summary(self):
		return guest_summary(frappe.get_doc("Buzz Event", self.event))

	def set_event(self, **values):
		event = frappe.get_doc("Buzz Event", self.event)
		event.update(values)
		event.save()

	def render(self) -> str:
		return render(self.route)
