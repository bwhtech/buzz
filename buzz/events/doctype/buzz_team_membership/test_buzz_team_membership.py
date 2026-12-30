# Copyright (c) 2026, BWH Studios and contributors
# See license.txt

from unittest.mock import patch

import frappe
from frappe.core.api.user_invitation import invite_by_email
from frappe.tests import IntegrationTestCase
from frappe.utils import get_user_by_email

from buzz.events.doctype.buzz_team.buzz_team import create_personal_team_for, personal_team_of
from buzz.tests.factories import (
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	UserFactory,
	UserInvitationFactory,
)

OWNER = "membership-owner@example.com"
MEMBER = "membership-member@example.com"
INVITER = "invite-owner@example.com"


class TestBuzzTeamMembership(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = UserFactory.create_once(OWNER).name
		cls.member = UserFactory.create_once(MEMBER).name

	def test_manager_membership_grants_event_manager(self):
		user = UserFactory.create_once("role-manager@example.com").name

		self.add_member(self.create_team(), user, "Manager")

		self.assertIn("Event Manager", frappe.get_roles(user))

	def test_membership_keeps_the_user_out_of_desk(self):
		user = UserFactory.create_once("role-no-desk@example.com").name

		self.add_member(self.create_team(), user, "Manager")

		self.assertEqual(frappe.db.get_value("User", user, "user_type"), "Website User")

	def test_frontdesk_membership_grants_frontdesk_manager_only(self):
		user = UserFactory.create_once("role-frontdesk@example.com").name

		self.add_member(self.create_team(), user, "Frontdesk")

		roles = frappe.get_roles(user)
		self.assertIn("Frontdesk Manager", roles)
		self.assertNotIn("Event Manager", roles)

	def test_disabling_a_membership_revokes_its_role(self):
		user = UserFactory.create_once("role-revoked@example.com").name
		membership = self.add_member(self.create_team(), user, "Frontdesk")

		membership.enabled = 0
		membership.save()

		self.assertNotIn("Frontdesk Manager", frappe.get_roles(user))

	def test_role_survives_while_another_team_still_earns_it(self):
		user = UserFactory.create_once("role-two-teams@example.com").name
		membership = self.add_member(self.create_team(), user, "Manager")
		self.add_member(self.create_team(), user, "Manager")

		membership.enabled = 0
		membership.save()

		self.assertIn("Event Manager", frappe.get_roles(user))

	def test_a_membership_that_earns_no_new_role_leaves_the_user_unsaved(self):
		user = UserFactory.create_once("role-unchanged@example.com").name
		self.add_member(self.create_team(), user, "Manager")
		modified = frappe.db.get_value("User", user, "modified")

		self.add_member(self.create_team(), user, "Admin")

		self.assertEqual(frappe.db.get_value("User", user, "modified"), modified)

	def test_deleting_a_membership_revokes_its_role(self):
		user = UserFactory.create_once("role-deleted@example.com").name
		membership = self.add_member(self.create_team(), user, "Manager")

		membership.delete()

		self.assertNotIn("Event Manager", frappe.get_roles(user))

	def test_owner_membership_cannot_be_disabled(self):
		membership = self.owner_membership(self.create_team())

		membership.enabled = 0

		self.assertRaises(frappe.ValidationError, membership.save)

	def test_owner_membership_cannot_be_created_disabled(self):
		user = UserFactory.create_once("owner-born-disabled@example.com").name

		membership = BuzzTeamMembershipFactory.build(
			team=self.create_team(), user=user, team_role="Owner", enabled=0
		)

		self.assertRaises(frappe.ValidationError, membership.insert)

	def test_owner_membership_cannot_be_demoted(self):
		membership = self.owner_membership(self.create_team())

		membership.team_role = "Viewer"

		self.assertRaises(frappe.ValidationError, membership.save)

	def test_owner_membership_cannot_be_deleted(self):
		membership = self.owner_membership(self.create_team())

		self.assertRaises(frappe.ValidationError, membership.delete)

	def test_non_owner_membership_can_be_deleted(self):
		membership = self.add_member(self.create_team(), self.member, "Manager")

		membership.delete()

		self.assertFalse(frappe.db.exists("Buzz Team Membership", membership.name))

	def test_non_owner_membership_can_be_disabled(self):
		membership = self.add_member(self.create_team(), self.member, "Manager")

		membership.enabled = 0
		membership.save()

		self.assertEqual(frappe.db.get_value("Buzz Team Membership", membership.name, "enabled"), 0)

	def test_duplicate_membership_is_rejected(self):
		team = self.create_team()
		self.add_member(team, self.member, "Manager")

		duplicate = BuzzTeamMembershipFactory.build(team=team, user=self.member, team_role="Viewer")

		self.assertRaises(frappe.ValidationError, duplicate.insert)

	def create_team(self) -> str:
		return BuzzTeamFactory.create_owned_by(self.owner).name

	def add_member(self, team: str, user: str, team_role: str):
		return BuzzTeamMembershipFactory.create(team=team, user=user, team_role=team_role)

	def owner_membership(self, team: str):
		return frappe.get_last_doc("Buzz Team Membership", filters={"team": team, "team_role": "Owner"})


class TestInvitationAccept(IntegrationTestCase):
	def setUp(self):
		# Mailing needs an outgoing email account.
		self.enterContext(patch("frappe.sendmail"))
		self.inviter = UserFactory.create_once(INVITER).name
		self.team = BuzzTeamFactory.create_owned_by(self.inviter).name

	def test_invitation_persists_the_team_and_role(self):
		invitation = self.invite("invitee-persisted@example.com")

		stored = frappe.db.get_value(
			"User Invitation", invitation.name, ["buzz_team", "buzz_team_role"], as_dict=True
		)

		self.assertEqual(stored.buzz_team, self.team)
		self.assertEqual(stored.buzz_team_role, "Manager")

	def test_accept_creates_an_enabled_membership_with_the_invited_role(self):
		email = "invitee-new@example.com"
		invitation = self.invite(email, "Frontdesk")

		invitation.accept(ignore_permissions=True)

		memberships = self.memberships_of(email)
		self.assertEqual(len(memberships), 1)
		self.assertEqual(memberships[0].team_role, "Frontdesk")
		self.assertTrue(memberships[0].enabled)
		self.assertIn("Frontdesk Manager", frappe.get_roles(get_user_by_email(email)))

	def test_accept_creates_a_new_user_while_onboarding_is_on(self):
		self.enterContext(self.change_settings("Buzz Settings", enable_onboarding=1))
		email = "invitee-onboarding@example.com"
		invitation = self.invite(email)

		invitation.accept(ignore_permissions=True)

		self.assertEqual(len(self.memberships_of(email)), 1)

	def test_accept_creates_a_new_user_who_also_gets_a_personal_team(self):
		for enable_onboarding in (0, 1):
			with (
				self.subTest(enable_onboarding=enable_onboarding),
				self.change_settings(
					"Buzz Settings",
					enable_onboarding=enable_onboarding,
					enable_personal_teams=1,
					create_personal_team_on_signup=1,
				),
			):
				email = f"invitee-personal-{enable_onboarding}@example.com"
				invitation = self.invite(email, "Frontdesk")

				with self.set_user("Guest"):
					invitation.accept(ignore_permissions=True)

				user = get_user_by_email(email)
				self.assertEqual(len(self.memberships_of(email)), 1)
				self.assertTrue(personal_team_of(user))
				# Owner of the personal team and Frontdesk on the inviting one.
				self.assertLessEqual({"Event Manager", "Frontdesk Manager"}, set(frappe.get_roles(user)))

	def test_accept_works_for_a_logged_out_invitee(self):
		# The accept endpoint is allow_guest: a brand-new invitee is Guest while the hook runs.
		email = "invitee-guest@example.com"
		invitation = self.invite(email)

		with self.set_user("Guest"):
			invitation.accept(ignore_permissions=True)

		self.assertEqual(len(self.memberships_of(email)), 1)
		self.assertIn("Event Manager", frappe.get_roles(get_user_by_email(email)))

	def test_accept_re_enables_a_disabled_membership(self):
		email = "invitee-disabled@example.com"
		user = UserFactory.create_once(email).name
		BuzzTeamMembershipFactory.create(team=self.team, user=user, team_role="Viewer", enabled=0)
		invitation = self.invite(email, "Manager")

		invitation.accept(ignore_permissions=True)

		memberships = self.memberships_of(email)
		self.assertEqual(len(memberships), 1)
		self.assertTrue(memberships[0].enabled)
		self.assertEqual(memberships[0].team_role, "Manager")

	def test_accept_for_an_enabled_member_changes_nothing(self):
		email = "invitee-member@example.com"
		user = UserFactory.create_once(email).name
		BuzzTeamMembershipFactory.create(team=self.team, user=user, team_role="Viewer")
		invitation = self.invite(email, "Manager")

		invitation.accept(ignore_permissions=True)

		memberships = self.memberships_of(email)
		self.assertEqual(len(memberships), 1)
		self.assertEqual(memberships[0].team_role, "Viewer")

	def test_accept_is_refused_when_the_inviter_is_no_longer_owner_or_admin(self):
		admin = UserFactory.create_once("invite-demoted@example.com").name
		membership = BuzzTeamMembershipFactory.create(team=self.team, user=admin, team_role="Admin")
		email = "invitee-of-demoted@example.com"
		invitation = self.invite(email, inviter=admin)
		membership.team_role = "Manager"
		membership.save()

		self.assertRaises(frappe.ValidationError, invitation.accept, True)

		self.assertEqual(self.memberships_of(email), [])

	def test_accept_is_refused_when_the_inviter_left_the_team(self):
		admin = UserFactory.create_once("invite-leaver@example.com").name
		membership = BuzzTeamMembershipFactory.create(team=self.team, user=admin, team_role="Admin")
		email = "invitee-of-leaver@example.com"
		invitation = self.invite(email, inviter=admin)
		membership.delete()

		self.assertRaises(frappe.ValidationError, invitation.accept, True)

		self.assertEqual(self.memberships_of(email), [])

	def test_accept_works_for_a_system_manager_outside_the_team(self):
		system_manager = UserFactory.create_once("invite-system-manager@example.com")
		system_manager.add_roles("System Manager")
		email = "invitee-of-system-manager@example.com"
		invitation = self.invite(email, inviter=system_manager.name)

		invitation.accept(ignore_permissions=True)

		self.assertEqual(len(self.memberships_of(email)), 1)

	def test_accept_is_refused_when_the_invitation_grants_ownership(self):
		email = "invitee-owner@example.com"
		invitation = self.invite(email)
		invitation.db_set("buzz_team_role", "Owner")

		with self.assertRaisesRegex(frappe.ValidationError, "cannot grant ownership"):
			invitation.accept(ignore_permissions=True)

		self.assertEqual(self.memberships_of(email), [])

	def test_accept_is_refused_when_the_invitation_names_no_team(self):
		invitation = UserInvitationFactory.create()
		invitation.db_set("buzz_team", None)

		with self.assertRaisesRegex(frappe.ValidationError, "not linked to a team"):
			invitation.accept(ignore_permissions=True)

	def test_an_invitation_that_could_not_be_accepted_is_never_mailed(self):
		manager = UserFactory.create_once("invite-manager@example.com").name
		BuzzTeamMembershipFactory.create(team=self.team, user=manager, team_role="Manager")
		outsider = UserFactory.create_once("invite-outsider@example.com")
		outsider.add_roles("Event Manager")
		personal_team = create_personal_team_for(self.inviter).name
		cases = {
			"names no team": {"team": ""},
			"names no role": {"team_role": ""},
			"grants ownership": {"team_role": "Owner"},
			"grants the bot role": {"team_role": "Integration"},
			"is for a personal team": {"team": personal_team},
			"is sent by a Manager": {"inviter": manager},
			"is sent by an outsider": {"inviter": outsider.name},
		}
		for number, (reason, invite) in enumerate(cases.items()):
			with self.subTest(reason):
				email = f"invitee-refused-{number}@example.com"

				self.assertRaises(frappe.ValidationError, self.invite, email, **invite)

				self.assertFalse(frappe.db.exists("User Invitation", {"email": email}))
		frappe.sendmail.assert_not_called()

	def test_another_apps_invitation_needs_no_team(self):
		invitation = UserInvitationFactory.create(app_name="frappe", buzz_team=None, buzz_team_role=None)

		self.assertEqual(invitation.status, "Pending")

	def test_invitation_to_an_unknown_team_is_rejected_at_invite_time(self):
		self.assertRaises(
			frappe.LinkValidationError, self.invite, "invitee-no-team@example.com", team="No Such Team"
		)

	def invite(
		self, email: str, team_role: str = "Manager", inviter: str | None = None, team: str | None = None
	):
		with self.set_user(inviter or self.inviter):
			invite_by_email(
				emails=email,
				roles=["Buzz User"],
				redirect_to_path="/dashboard",
				app_name="buzz",
				buzz_team=self.team if team is None else team,
				buzz_team_role=team_role,
			)
		return frappe.get_last_doc("User Invitation", filters={"email": email})

	def memberships_of(self, email: str) -> list[dict]:
		return frappe.get_all(
			"Buzz Team Membership",
			filters={"team": self.team, "user": get_user_by_email(email) or ""},
			fields=["team_role", "enabled"],
		)
