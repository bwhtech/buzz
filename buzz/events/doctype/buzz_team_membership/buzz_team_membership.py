# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

from typing import TYPE_CHECKING

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html, get_user_display_id

from buzz.emails import notify_by_email
from buzz.permissions import EDIT, INTEGRATION_ROLE, SECTIONS, can_manage_members, is_unrestricted
from buzz.users import email_of

if TYPE_CHECKING:
	from frappe.core.doctype.user.user import User
	from frappe.core.doctype.user_invitation.user_invitation import UserInvitation

# Viewer earns nothing. "Buzz User" is granted by buzz.utils.add_buzz_user_role instead.
TEAM_ROLE_TO_FRAPPE_ROLE = {
	"Owner": "Event Manager",
	"Admin": "Event Manager",
	"Manager": "Event Manager",
	"Frontdesk": "Frontdesk Manager",
}
MANAGED_FRAPPE_ROLES = set(TEAM_ROLE_TO_FRAPPE_ROLE.values())


def on_invitation_accepted(invitation: "UserInvitation", user: "User", user_inserted: bool) -> None:
	"""Turn an accepted `User Invitation` into a team membership.

	Checked again here: the inviter may have lost their authority since they sent it.
	"""
	validate_team_invitation(invitation)
	upsert_membership(invitation.buzz_team, user.name, invitation.buzz_team_role)


def validate_invitation_before_mailing(invitation: "UserInvitation", event: str | None = None) -> None:
	"""A new invitation is inserted before it is mailed, whether it comes from the dashboard, Desk or the API.

	One that could not be accepted is refused here, so nobody is mailed a link that only shows an error.
	"""
	if invitation.app_name == "buzz":
		validate_team_invitation(invitation)


def validate_team_invitation(invitation: "UserInvitation") -> None:
	team, team_role = invitation.buzz_team, invitation.buzz_team_role
	if not team or not team_role:
		frappe.throw(_("This invitation is not linked to a team."))

	if team_role == "Owner":
		frappe.throw(_("An invitation cannot grant ownership of a team."))

	if team_role == INTEGRATION_ROLE:
		frappe.throw(_("An invitation cannot grant the Integration role."))

	if frappe.db.get_value("Buzz Team", team, "is_personal"):
		frappe.throw(_("A personal team has only its owner as a member."))

	if not can_manage_members(team, invitation.invited_by):
		frappe.throw(
			_("{0} cannot invite members to this team.").format(get_user_display_id(invitation.invited_by))
		)


def upsert_membership(team: str, user: str, team_role: str) -> bool:
	"""Re-enable a lapsed membership rather than adding a second one. Enabled ones are left alone.

	Returns whether the user is newly on the team, so callers can announce it.
	"""
	name = frappe.db.exists("Buzz Team Membership", {"team": team, "user": user})
	if not name:
		frappe.get_doc(
			{"doctype": "Buzz Team Membership", "team": team, "user": user, "team_role": team_role}
		).insert(ignore_permissions=True)
		return True

	membership = frappe.get_doc("Buzz Team Membership", name)
	if membership.enabled:
		return False

	membership.enabled = 1
	membership.team_role = team_role
	membership.save(ignore_permissions=True)
	return True


def collaborator_frappe_roles(user: str) -> set[str]:
	"""Any Edit section lets the doctype role permissions allow writes; the row hooks still scope them."""
	rows = frappe.get_all(
		"Buzz Event Collaborator",
		filters={"user": user, "status": "Accepted"},
		fields=[f"{section}_access" for section in SECTIONS],
	)
	roles = set()
	for row in rows:
		if EDIT in row.values():
			roles.add("Event Manager")
		if row.guests_access == EDIT:
			roles.add("Frontdesk Manager")
	return roles


def sync_frappe_roles(user: str):
	"""Recompute a user's managed roles across every enabled membership.

	Recomputed, not incremented: losing one membership must not remove a role another earns.
	"""
	team_roles = frappe.get_all(
		"Buzz Team Membership",
		filters={"user": user, "enabled": 1},
		pluck="team_role",
	)
	earned = {
		TEAM_ROLE_TO_FRAPPE_ROLE[team_role]
		for team_role in team_roles
		if team_role in TEAM_ROLE_TO_FRAPPE_ROLE
	}

	earned |= collaborator_frappe_roles(user)

	user_doc = frappe.get_doc("User", user)
	held = {row.role for row in user_doc.roles} & MANAGED_FRAPPE_ROLES
	if held == earned:
		return

	# Roles follow from the membership, not from whoever triggered the save — a team admin
	# adding a member, or a Guest accepting an invitation, has no write access to User.
	user_doc.flags.ignore_permissions = True
	user_doc.set("roles", [row for row in user_doc.roles if row.role not in held - earned])
	user_doc.append_roles(*earned)
	user_doc.save()


class BuzzTeamMembership(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		enabled: DF.Check
		team: DF.Link
		team_role: DF.Literal["Owner", "Admin", "Manager", "Frontdesk", "Viewer", "Integration"]
		user: DF.Link
	# end: auto-generated types

	def on_update(self):
		# Fires on insert too — Document._action is "save" for both.
		sync_frappe_roles(self.user)
		if self.has_value_changed("enabled") and not self.enabled:
			self.drop_subscriptions()
			self.email_member(_("You were removed from {0}").format(self.team_label()))
		# Joining or rejoining sends its own "added" mail, which names the role.
		rejoined = self.has_value_changed("enabled")
		if not self.flags.in_insert and not rejoined and self.enabled and self.has_value_changed("team_role"):
			self.email_member(_("Your role on {0} is now {1}").format(self.team_label(), _(self.team_role)))

	def on_trash(self):
		if self.team_role == "Owner":
			frappe.throw(_("The owner of a team cannot be removed."))
		if self.team_role == INTEGRATION_ROLE and not is_unrestricted(frappe.session.user):
			frappe.throw(_("Only a System Manager can manage the Integration role."))

	def after_delete(self):
		# Not on_trash — that runs before the row is gone, so it would still be counted.
		sync_frappe_roles(self.user)
		self.drop_subscriptions()
		# A disabled member was already told when they were removed.
		if self.enabled:
			self.email_member(_("You were removed from {0}").format(self.team_label()))

	def team_label(self) -> str:
		return frappe.db.get_value("Buzz Team", self.team, "team_name") or self.team

	def email_member(self, subject: str) -> None:
		# A bot holds the Integration role; it, Administrator and Guest have no inbox to read this.
		recipient = self.team_role != INTEGRATION_ROLE and email_of(self.user)
		if not recipient:
			return
		notify_by_email(title=subject, message=f"{escape_html(subject)}.", recipients=[recipient])

	def drop_subscriptions(self):
		frappe.enqueue(
			"buzz.subscriptions.drop_team_subscriptions",
			team=self.team,
			user=self.user,
			enqueue_after_commit=True,
			now=frappe.in_test,
		)

	def validate(self):
		if self.user == "Guest":
			frappe.throw(_("Guest cannot be a member of a team."))
		self.validate_duplicate()
		self.validate_owner_is_locked()
		self.validate_integration_role()
		self.validate_personal_team_has_one_member()

	def validate_duplicate(self):
		existing = frappe.db.exists(
			"Buzz Team Membership",
			{"team": self.team, "user": self.user, "name": ("!=", self.name)},
		)
		if existing:
			frappe.throw(_("{0} is already a member of this team.").format(get_user_display_id(self.user)))

	def validate_integration_role(self):
		"""Only a System Manager creates, changes or toggles a bot membership."""
		previous_membership = self.get_doc_before_save()
		integration_role_involved = INTEGRATION_ROLE in (
			self.team_role,
			previous_membership and previous_membership.team_role,
		)
		role_or_enabled_changed = (
			self.is_new() or self.has_value_changed("team_role") or self.has_value_changed("enabled")
		)
		if integration_role_involved and role_or_enabled_changed and not is_unrestricted(frappe.session.user):
			frappe.throw(_("Only a System Manager can manage the Integration role."))

	def validate_personal_team_has_one_member(self):
		others = frappe.db.exists("Buzz Team Membership", {"team": self.team, "name": ("!=", self.name)})
		if others and frappe.db.get_value("Buzz Team", self.team, "is_personal"):
			frappe.throw(_("A personal team has only its owner as a member."))

	def validate_owner_is_locked(self):
		# Locking the row outright means ownership can never be transferred. Relax to
		# "one enabled Owner must remain" here and in on_trash when transfer is needed.
		previous = self.get_doc_before_save()
		was_owner = previous is not None and previous.team_role == "Owner"

		if (was_owner or self.team_role == "Owner") and not self.enabled:
			frappe.throw(_("The owner of a team cannot be disabled."))

		if was_owner and self.team_role != "Owner":
			frappe.throw(_("The owner of a team cannot be given another role."))
