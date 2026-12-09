"""Frappe v17 gives new users random IDs: a user ID is never an address.

Users made before v17 keep their email as ID, so every flow must work for both. Most flows are
covered where they live; these are the places nothing else checks.
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from buzz.api.booking.downloads import calendar_invite
from buzz.api.booking.services import get_booking_access_token
from buzz.api.onboarding.invited import inviter
from buzz.events.doctype.buzz_team.buzz_team import fill_blank_username
from buzz.mcp.server import instructions
from buzz.payments import get_customer_details
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	EventBookingFactory,
	SponsorshipEnquiryFactory,
	UserFactory,
	UserInvitationFactory,
)
from buzz.users import email_of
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
