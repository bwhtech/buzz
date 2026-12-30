from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_datetime, strip_html, today

from buzz.api.discovery.services import PublicEvent
from buzz.api.events.services import event_detail, update_event
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzFormFactory,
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
		self.assertNotIn('class="going"', self.render())

	def test_hidden_when_registration_is_elsewhere(self):
		self.book_crowd(5)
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

	def test_hidden_below_five_guests(self):
		self.book_crowd(4)
		self.assertIsNone(self.summary())
		self.assertNotIn('class="going"', self.render())

	def test_five_guests_show_the_four_newest_and_the_count(self):
		self.book_crowd(5)
		self.assert_line("5 going", faces=["GE", "GD", "GC", "GB"])

	def test_many_guests(self):
		self.book_crowd(7)
		self.assert_line("7 going", faces=["GG", "GF", "GE", "GD"])

	def test_a_face_takes_the_name_on_the_newest_ticket(self):
		self.book_crowd(3)
		self.book_yesterday("Zed Young", "asha@guests.test")
		self.book("Asha Rao", "asha@guests.test")
		self.book("Ben Roy", "ben@guests.test")
		self.assert_line("5 going", faces=["BR", "AR", "GC", "GB"])

	def test_you_come_first(self):
		self.book_yesterday("Yuvi Singh", OWNER_EMAIL.upper())
		self.book_crowd(5)
		frappe.set_user(self.owner)
		self.assert_line("6 going", faces=["YS", "GE", "GD", "GC"])

	def test_one_buyer_with_many_tickets_does_not_hide_the_others(self):
		self.book_crowd(4)
		self.book("Bulk Buyer", "bulk@guests.test")
		with patch("buzz.www.event.guest_summary.RECENT_TICKETS", 1):
			self.assert_line("5 going", faces=["BB", "GD", "GC", "GB"])

	def test_you_do_not_lift_the_minimum(self):
		self.book("Yuvi Singh", OWNER_EMAIL)
		self.book_crowd(3)
		frappe.set_user(self.owner)
		self.assertIsNone(self.summary())

	def test_a_visitor_is_never_you(self):
		self.book_yesterday("Yuvi Singh", OWNER_EMAIL)
		self.book_crowd(4)
		frappe.set_user("Guest")
		self.assert_line("5 going", faces=["GD", "GC", "GB", "GA"])

	def test_past_event_says_went(self):
		self.book_crowd(6)
		past = add_days(today(), -3)
		self.set_event(start_date=past, end_date=past)
		self.assert_line("6 went", faces=["GF", "GE", "GD", "GC"])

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

	def test_the_count_shows_while_registration_is_closed(self):
		self.book_crowd(5)
		html = self.render()
		self.assertIn('data-state="closed"', html)
		self.assertIn("<p><strong>5</strong> going</p>", html)

	def test_the_phone_bar_keeps_the_spots_beside_the_count(self):
		# The event's own default type would add its spots to the total
		frappe.db.set_value("Event Ticket Type", {"event": self.event}, "is_published", 0)
		frappe.db.set_value(
			"Event Ticket Type", self.ticket_type, {"is_published": 1, "max_tickets_available": 47}
		)
		self.book_crowd(5)
		BuzzFormFactory.set_registration_cutoff(self.event, None)
		html = self.render()
		self.assertIn("<p><strong>5</strong> going</p>", html)
		self.assertIn('<span class="dock-price">Free · 42 spots left</span>', html)
		self.assertIn('<span class="dock-spots"><strong>5</strong> going</span>', html)

	def test_names_and_addresses_never_leave_the_server(self):
		self.book("Zephyrine Quillfeather", "zephyrine@secret.test")
		self.book("Barnaby Thistlewood", "barnaby@secret.test")
		self.book_crowd(3)
		update_event(self.event, is_published=1)

		outputs = {
			"html": self.render(),
			"markdown": event_markdown(self.route),
			"public api": str(PublicEvent.for_route(self.route).details()),
			"manage api and mcp": event_detail(self.event).model_dump_json(),
		}

		self.assertIn('class="going"', outputs["html"])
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

	def book_yesterday(self, name: str, email: str):
		ticket = self.book(name, email)
		ticket.db_set("creation", get_datetime(ticket.creation) - timedelta(days=1))

	def book_crowd(self, count: int):
		for letter in "ABCDEFG"[:count]:
			ticket = self.book(f"Guest {letter}son", f"guest-{letter}@guests.test")
			# A second apart, so "newest" never rests on the clock's resolution
			ticket.db_set(
				"creation", get_datetime(ticket.creation) - timedelta(minutes=10 - ord(letter) + ord("A"))
			)

	def assert_line(self, label: str, faces: list[str]):
		summary = self.summary()
		self.assertEqual((strip_html(summary["label"]), summary["initials"]), (label, faces))

	def summary(self):
		return guest_summary(frappe.get_doc("Buzz Event", self.event))

	def set_event(self, **values):
		event = frappe.get_doc("Buzz Event", self.event)
		event.update(values)
		event.save()

	def render(self) -> str:
		return render(self.route)
