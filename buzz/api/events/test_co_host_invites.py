import re

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_user_by_email

from buzz.api.events import add_co_host, add_team_co_host, search_co_host_candidates
from buzz.api.events.co_host_invites import (
	accept_co_host_invite,
	decline_co_host_invite,
	get_co_host_invite,
	invite_co_host,
)
from buzz.api.events.co_hosts import co_hosts_of
from buzz.api.events.exceptions import (
	CannotCoHostOwnEvent,
	CollaboratorLoginRequired,
	InvalidCollaboratorInvitation,
)
from buzz.events.doctype.buzz_event.buzz_event import MANUAL_CO_HOSTS_FLAG
from buzz.events.doctype.buzz_team.buzz_team import create_personal_team_for, personal_team_of
from buzz.tests.factories import BuzzEventFactory, BuzzTeamFactory, UserFactory
from buzz.tests.utils import html_part, mute_outgoing_email

GUESTS_EDIT = {"details_access": "View", "guests_access": "Edit"}


class TestCoHostInvites(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.organiser = UserFactory.create_once("co-host-invite-organiser@example.com").name
		cls.host_team = BuzzTeamFactory.create_owned_by(cls.organiser, team_name="Invite Host Team").name
		cls.own_team = BuzzTeamFactory.create_owned_by(
			cls.organiser, team_name="Routed Team", route="routed-team-page"
		).name

	def setUp(self):
		mute_outgoing_email(self)
		self.enterContext(self.change_settings("Buzz Settings", enable_personal_teams=1))
		self.event = str(BuzzEventFactory.create(team=self.host_team).name)
		self.enterContext(self.set_user(self.organiser))

	def invite(self, email: str) -> str:
		invite_co_host(self.event, email, GUESTS_EDIT)
		recipient = {"recipient": email}
		queue = frappe.get_all(
			"Email Queue Recipient", filters=recipient, pluck="parent", order_by="creation"
		)
		message = frappe.get_doc("Email Queue", queue[-1]).message
		return re.search(r"key=([0-9a-f]+)", html_part(message)).group(1)

	def host(self, host: str):
		return next(ref for ref in co_hosts_of(self.event) if ref.host == host)

	def test_access_picked_while_adding_is_saved(self):
		add_team_co_host(self.event, self.own_team, GUESTS_EDIT)

		self.assertEqual(self.host(self.own_team).access["guests"], "Edit")

	def test_a_pasted_team_link_finds_the_team(self):
		found = search_co_host_candidates(self.event, "routed-team-page")

		self.assertIn(self.own_team, [candidate.team for candidate in found])

	def test_an_invitation_waits_as_a_pending_email_row(self):
		self.invite("new-co-host@example.com")

		invited = self.host("new-co-host@example.com")
		self.assertEqual((invited.kind, invited.status), ("email", "Pending"))
		self.assertEqual(co_hosts_of(self.event, public=True), [])

	def test_a_new_person_accepts_and_hosts_through_a_personal_team(self):
		key = self.invite("brand-new-host@example.com")

		with self.set_user("Guest"):
			self.assertFalse(get_co_host_invite(key).has_account)
			accept_co_host_invite(key)

		team = personal_team_of(get_user_by_email("brand-new-host@example.com"))
		accepted = self.host(team)
		self.assertEqual((accepted.kind, accepted.status), ("person", "Accepted"))
		self.assertEqual(accepted.access["guests"], "Edit")

	def test_an_existing_account_must_log_in_to_accept(self):
		email = "existing-co-host@example.com"
		user = UserFactory.create_once(email).name
		key = self.invite(email)

		with self.set_user("Guest"), self.assertRaises(CollaboratorLoginRequired):
			accept_co_host_invite(key)
		with self.set_user(user):
			result = accept_co_host_invite(key)

		self.assertEqual(result.redirect_to, f"/b/manage/events/{self.event}")
		self.assertEqual(self.host(personal_team_of(user)).status, "Accepted")

	def test_declining_retires_the_key(self):
		key = self.invite("decliner@example.com")

		with self.set_user("Guest"):
			decline_co_host_invite(key)
			with self.assertRaises(InvalidCollaboratorInvitation):
				accept_co_host_invite(key)

		self.assertEqual(self.host("decliner@example.com").status, "Declined")

	def test_the_host_teams_own_person_cannot_be_invited(self):
		email = "personal-host@example.com"
		owner = UserFactory.create_once(email).name
		with self.set_user(owner):
			personal_event = str(BuzzEventFactory.create(team=create_personal_team_for(owner).name).name)
			with self.assertRaises(CannotCoHostOwnEvent):
				invite_co_host(personal_event, email, GUESTS_EDIT)

	def test_manual_co_hosts_need_the_flag(self):
		self.addCleanup(BuzzTeamFactory.set_settings, self.host_team, {MANUAL_CO_HOSTS_FLAG: 1})
		BuzzTeamFactory.set_settings(self.host_team, {MANUAL_CO_HOSTS_FLAG: 0})

		with self.assertRaises(frappe.ValidationError):
			add_co_host(self.event, "Hand Typed Org")
