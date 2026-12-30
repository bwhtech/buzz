import re
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_user_by_email

from buzz.api.events.exceptions import CollaboratorLoginRequired, CollaboratorWrongAccount
from buzz.api.teams import invite_members, resend_invite
from buzz.api.teams.exceptions import InvalidTeamInvite
from buzz.api.teams.invite_links import accept_team_invite, get_team_invite
from buzz.tests.factories import BuzzTeamFactory, UserFactory

EMAILED_METHOD = "frappe.core.api.user_invitation.accept_invitation"


class TestInviteLinks(IntegrationTestCase):
	def setUp(self):
		self.sendmail = self.enterContext(patch("frappe.sendmail"))
		self.owner = UserFactory.create().name
		self.team = BuzzTeamFactory.create_owned_by(self.owner).name
		with self.set_user(self.owner):
			invite_members(
				self.team, [{"email": f"{frappe.generate_hash()}@example.com", "team_role": "Admin"}]
			)
		self.invitation = frappe.get_last_doc("User Invitation", {"buzz_team": self.team})
		self.key = self.mailed_key()
		self.enterContext(self.set_user("Guest"))

	def mailed_key(self) -> str:
		link = self.sendmail.call_args.kwargs["args"]["invite_link"]
		self.assertIn(f"/api/method/{EMAILED_METHOD}?", link)
		return re.search(r"key=(\w+)", link).group(1)

	def open_link(self) -> None:
		"""What the site runs for the address in the mail."""
		frappe.call(frappe.override_whitelisted_method(EMAILED_METHOD), key=self.key)
		self.assertEqual(frappe.local.response["type"], "redirect")
		location = urlparse(frappe.local.response["location"])
		self.assertEqual(location.path, "/b/manage/team-invite")
		self.assertEqual(parse_qs(location.query), {"key": [self.key]})

	def status(self) -> str:
		return frappe.db.get_value("User Invitation", self.invitation.name, "status")

	def role_of(self, email: str) -> str | None:
		membership = {"team": self.team, "user": get_user_by_email(email), "enabled": 1}
		return frappe.db.get_value("Buzz Team Membership", membership, "team_role")

	def test_only_a_post_joins_the_team(self):
		self.assertCountEqual(frappe.allowed_http_methods_for_whitelisted_func[accept_team_invite], ["POST"])

	def test_opening_the_link_any_number_of_times_does_not_use_it_up(self):
		for _ in range(3):
			self.open_link()
		details = get_team_invite(self.key)

		self.assertEqual(details.email, self.invitation.email)
		self.assertFalse(details.needs_login)
		self.assertEqual(self.status(), "Pending")
		self.assertIsNone(get_user_by_email(self.invitation.email))

		accept_team_invite(self.key)

		self.assertEqual(self.status(), "Accepted")
		self.assertEqual(self.role_of(self.invitation.email), "Admin")

	def test_the_page_shows_the_role_and_the_team_logo(self):
		frappe.db.set_value("Buzz Team", self.team, "logo", "/files/team-logo.png")

		details = get_team_invite(self.key)

		self.assertEqual(details.team_role, "Admin")
		self.assertEqual(details.team_logo, "/files/team-logo.png")

	def test_a_new_person_sets_a_password_then_lands_on_the_dashboard(self):
		redirect_to = urlparse(accept_team_invite(self.key).redirect_to)

		self.assertEqual(redirect_to.path, "/update-password")
		self.assertEqual(parse_qs(redirect_to.query)["redirect_to"], ["/b/manage"])

	def test_a_used_link_is_explained(self):
		accept_team_invite(self.key)

		self.open_link()
		with self.assertRaisesRegex(InvalidTeamInvite, "already been used"):
			get_team_invite(self.key)
		with self.assertRaises(InvalidTeamInvite):
			accept_team_invite(self.key)

	def test_an_expired_link_is_explained(self):
		with self.set_user("Administrator"):
			self.invitation.expire()

		self.open_link()
		with self.assertRaises(InvalidTeamInvite):
			get_team_invite(self.key)

	def test_only_the_newest_mail_works_after_a_resend(self):
		with self.set_user(self.owner):
			resend_invite(self.team, self.invitation.email)

		with self.assertRaises(InvalidTeamInvite):
			get_team_invite(self.key)
		self.assertEqual(get_team_invite(self.mailed_key()).email, self.invitation.email)

	def test_a_link_whose_inviter_left_the_team_is_explained(self):
		frappe.db.set_value("Buzz Team Membership", {"team": self.team, "user": self.owner}, "enabled", 0)

		with self.assertRaisesRegex(InvalidTeamInvite, "ask for a new invitation"):
			get_team_invite(self.key)

	def test_a_missing_key_never_matches_an_invitation(self):
		for key in ("", "unknown"):
			with self.assertRaises(InvalidTeamInvite):
				get_team_invite(key)

	def test_an_existing_account_must_be_logged_in(self):
		with self.set_user("Administrator"):
			user = UserFactory.create(email=self.invitation.email).name

		self.assertTrue(get_team_invite(self.key).needs_login)
		with self.assertRaises(CollaboratorLoginRequired):
			accept_team_invite(self.key)
		with self.set_user(self.owner), self.assertRaises(CollaboratorWrongAccount):
			accept_team_invite(self.key)

		with self.set_user(user):
			self.assertFalse(get_team_invite(self.key).needs_login)
			self.assertEqual(accept_team_invite(self.key).redirect_to, "/b/manage")
		self.assertEqual(self.role_of(self.invitation.email), "Admin")

	def test_another_apps_invitation_keeps_frappes_flow(self):
		frappe.db.set_value("User Invitation", self.invitation.name, "app_name", "frappe")

		with patch("buzz.api.teams.invite_links.user_invitation.accept_invitation") as accept:
			frappe.call(frappe.override_whitelisted_method(EMAILED_METHOD), key=self.key)

		accept.assert_called_once_with(self.key)
		with self.assertRaises(InvalidTeamInvite):
			get_team_invite(self.key)
