"""Frappe v17 gives new users random IDs: a user ID is never an address.

Users made before v17 keep their email as ID, so every flow must work for both. Most flows are
covered where they live; these are the places nothing else checks.
"""

from contextlib import suppress
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from buzz.api.booking.details import summarize_booking
from buzz.api.booking.downloads import calendar_invite
from buzz.api.booking.services import get_booking_access_token
from buzz.api.comments.activity import user_details
from buzz.api.comments.services import booking_buyer_emails
from buzz.api.onboarding.invited import inviter
from buzz.api.teams.invitations import invite_members
from buzz.api.tickets.services import TicketService
from buzz.events.doctype.buzz_team.buzz_team import fill_blank_username
from buzz.mcp.server import instructions
from buzz.payments import get_customer_details
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	EventBookingFactory,
	EventTicketFactory,
	SponsorshipEnquiryFactory,
	UserFactory,
	UserInvitationFactory,
)
from buzz.users import email_of, user_full_name, user_full_names
from buzz.www.site_header import SiteHeader

EMAIL = "user-ids-person@example.com"


class UserIdTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.user = UserFactory.create_once(EMAIL).name


class TestEmailOf(UserIdTestCase):
	def test_a_user_resolves_to_their_address(self):
		self.assertEqual(email_of(self.user), EMAIL)

	def test_no_user_and_standard_users_have_no_address(self):
		with self.set_user(self.user):
			# Frappe's own helper would answer with the session user's address here.
			self.assertIsNone(email_of(None))
			self.assertIsNone(email_of(""))
			self.assertIsNone(email_of("Guest"))
			self.assertIsNone(email_of("Administrator"))


class TestAddressesNotIds(UserIdTestCase):
	def test_the_payment_gateway_gets_the_buyers_address(self):
		with self.set_user(self.user):
			self.assertEqual(get_customer_details()["customer_email"], EMAIL)

	def test_the_calendar_invite_names_the_booker_by_address(self):
		booking = EventBookingFactory.create(event=BuzzEventFactory.create().name, user=self.user)
		frappe.db.set_value("Event Booking", booking.name, "buyer_email", None)

		with (
			patch("buzz.api.booking.downloads.generate_ics_file") as ics,
			patch("buzz.api.booking.downloads.send_file"),
		):
			calendar_invite(booking.name, get_booking_access_token(booking.name))

		self.assertEqual(ics.call_args.args[1], EMAIL)

	def test_an_enquiry_without_a_contact_email_writes_to_its_owner(self):
		enquiry = SponsorshipEnquiryFactory.create()
		enquiry.db_set("owner", self.user)

		self.assertEqual(enquiry.contact_recipient, EMAIL)

	def test_the_mcp_server_introduces_the_user_by_address(self):
		with self.set_user(self.user):
			intro = instructions().splitlines()[0]

		self.assertIn(f"({EMAIL})", intro)

	def test_the_site_header_shows_the_address(self):
		with self.set_user(self.user):
			context = SiteHeader().as_context()

		self.assertEqual((context["user"], context["user_email"]), (self.user, EMAIL))


class TestUsersFoundByAddress(UserIdTestCase):
	def test_a_blank_username_is_made_from_the_address_not_the_id(self):
		frappe.db.set_value("User", self.user, {"username": None, "first_name": ""})

		fill_blank_username(self.user)

		self.assertTrue(frappe.db.get_value("User", self.user, "username").startswith("user_ids_person"))

	@patch("frappe.sendmail")
	def test_onboarding_names_who_invited_the_user(self, sendmail):
		team = BuzzTeamFactory.create_owned_by().name
		# Invited first: core refuses to invite an address that already has a user.
		invitation = UserInvitationFactory.create(buzz_team=team, buzz_team_role="Viewer")
		invitation.db_set("status", "Accepted")
		invitee = UserFactory.create(email=invitation.email).name

		self.assertEqual(inviter(invitee, team), frappe.utils.get_fullname(invitation.invited_by))


class TestStandardUsersNeverMatchAnAddress(UserIdTestCase):
	"""Guest and Administrator have placeholder addresses anyone can type into an invite."""

	@patch("frappe.sendmail")
	def test_inviting_guests_address_does_not_put_guest_on_the_team(self, sendmail):
		team = BuzzTeamFactory.create_owned_by().name

		# Not a user match: it falls through to core's invitation. v17 refuses standard users there;
		# v16 sends a plain invitation. Either way Guest must not join.
		with suppress(frappe.ValidationError):
			invite_members(team, [{"email": "guest@example.com", "team_role": "Manager"}])

		self.assertFalse(frappe.db.exists("Buzz Team Membership", {"team": team, "user": "Guest"}))

	def test_guest_can_never_join_a_team(self):
		team = BuzzTeamFactory.create_owned_by().name
		with self.assertRaises(frappe.ValidationError):
			BuzzTeamMembershipFactory.create(team=team, user="Guest", team_role="Viewer")


class TestOwnershipIsTheAttendeesNotTheCreators(UserIdTestCase):
	def test_whoever_created_a_ticket_cannot_transfer_it(self):
		creator = UserFactory.create_once("user-ids-ticket-creator@example.com").name
		ticket = EventTicketFactory.create(attendee_email="user-ids-attendee@example.com")
		ticket.db_set("owner", creator)

		with self.set_user(creator):
			self.assertFalse(TicketService(ticket.name).may_manage(ticket))

	def test_the_attendee_may_manage_their_ticket(self):
		ticket = EventTicketFactory.create(attendee_email=EMAIL.upper())

		with self.set_user(self.user):
			self.assertTrue(TicketService(ticket.name).may_manage(ticket))


class TestPeopleShownByAddress(UserIdTestCase):
	def test_a_booking_names_its_booker_by_address(self):
		booking = EventBookingFactory.create(event=BuzzEventFactory.create().name, user=self.user)

		self.assertEqual(summarize_booking(booking, {}, {}).booked_by, EMAIL)

	def test_a_booking_without_a_buyer_address_has_no_note_recipient(self):
		booking = EventBookingFactory.create(event=BuzzEventFactory.create().name, user="Administrator")
		frappe.db.set_value("Event Booking", booking.name, "buyer_email", None)

		self.assertEqual(booking_buyer_emails(booking.name), [])

	def test_an_email_sender_resolves_to_their_user(self):
		people = user_details({EMAIL})

		self.assertEqual(people[EMAIL].name, self.user)


class TestUserFullNames(UserIdTestCase):
	def test_empty_input_runs_no_queries(self):
		with self.assertQueryCount(0):
			self.assertEqual(user_full_names([]), {})

	def test_batches_distinct_users_into_one_query_with_id_fallback(self):
		named = UserFactory.create_once("fullnames-named@example.com").name
		frappe.db.set_value("User", named, "full_name", "Ada Lovelace")
		blank = UserFactory.create_once("fullnames-blank@example.com").name
		frappe.db.set_value("User", blank, "full_name", "")
		frappe.get_meta("User")

		with self.assertQueryCount(1):
			names = user_full_names([named, named, blank])

		self.assertEqual(names, {named: "Ada Lovelace", blank: blank})

	def test_single_user_name_matches_the_batch_lookup(self):
		named = UserFactory.create_once("fullname-middle@example.com")
		named.update({"first_name": "Ada", "middle_name": "Byron", "last_name": "Lovelace"})
		named.save(ignore_permissions=True)
		blank = UserFactory.create_once("fullname-blank@example.com").name
		frappe.db.set_value("User", blank, "full_name", "")

		cases = {
			named.name: "Ada Byron Lovelace",
			blank: blank,
			"no-such-user": "no-such-user",
			"": "",
			None: "",
		}
		for user, expected in cases.items():
			with self.subTest(user=user):
				self.assertEqual(user_full_name(user), expected)
				self.assertEqual(user_full_name(user), user_full_names([user]).get(user) or user or "")
