# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.naming import append_number_if_name_exists
from frappe.utils import get_fullname, get_user_display_id
from frappe.website.website_generator import WebsiteGenerator

from buzz.events.doctype.buzz_team_membership.buzz_team_membership import upsert_membership
from buzz.events.doctype.buzz_team_settings.buzz_team_settings import create_team_settings
from buzz.permissions import HUMAN_MEMBER_FILTERS, can_manage_members, my_team_names
from buzz.users import email_of
from buzz.www.site_header import apply_site_context, vary_on_accept

SEARCH_LIMIT = 10


def create_default_team_for(user: str) -> "BuzzTeam":
	"""Give a user a team of their own. Idempotent."""
	owned = frappe.db.get_value(
		"Buzz Team Membership", {"user": user, "team_role": "Owner", "enabled": 1}, "team"
	)
	if owned:
		return frappe.get_doc("Buzz Team", owned)

	first_name = frappe.db.get_value("User", user, "first_name") or get_user_display_id(user).split("@")[0]
	team = frappe.get_doc({"doctype": "Buzz Team", "team_name": f"{first_name}'s Team"})
	# The patch creates teams for other users, so the owner cannot come from the session.
	team.flags.owner_user = user
	return team.insert(ignore_permissions=True)


def create_personal_team_for(user: str) -> "BuzzTeam":
	"""Give a user a team to host events in their own name. Idempotent."""
	if owned := personal_team_of(user):
		return frappe.get_doc("Buzz Team", owned)

	fill_blank_username(user)
	team = frappe.get_doc({"doctype": "Buzz Team", "team_name": get_fullname(user), "is_personal": 1})
	team.flags.owner_user = user
	return team.insert(ignore_permissions=True)


def personal_teams_enabled() -> bool:
	return bool(frappe.db.get_single_value("Buzz Settings", "enable_personal_teams"))


def create_personal_team_on_signup(doc, event=None):
	if personal_teams_enabled() and frappe.db.get_single_value(
		"Buzz Settings", "create_personal_team_on_signup"
	):
		create_personal_team_for(doc.name)
		# Owning the team writes the user's roles and username through another copy of this document.
		# Frappe's sign-up and invitation accept save this one again, which fails while it is stale.
		doc.reload()


def personal_team_of(user: str) -> str | None:
	owned = frappe.get_all("Buzz Team Membership", filters={"user": user, "team_role": "Owner"}, pluck="team")
	return frappe.db.get_value("Buzz Team", {"name": ("in", owned), "is_personal": 1}) if owned else None


def personal_team_owner(team: str) -> frappe._dict | None:
	return personal_team_owners([team]).get(team)


def personal_team_owners(teams: list[str]) -> dict[str, frappe._dict]:
	"""Each personal team's owner, in one query however many teams there are."""
	if not teams:
		return {}
	rows = frappe.get_all(
		"Buzz Team Membership",
		filters={"team": ["in", teams], "team_role": "Owner"},
		fields=[
			"team",
			"user.full_name",
			"user.user_image",
			"user.username",
			"user.bio",
			"user.enabled",
		],
		order_by="creation asc",
	)
	# Newest last, so it wins when a team has two owners. A deleted user leaves a row with no name.
	return {row.team: row for row in rows if row.full_name}


def host_page_url(team: str | None) -> str | None:
	"""A personal team links to its owner's profile, any other team to its published page."""
	if not team:
		return None
	row = frappe.db.get_value("Buzz Team", team, ["is_personal", "is_published", "route"], as_dict=True)
	if not row:
		return None
	return team_page_url(row, personal_team_owner(team) if row.is_personal else None)


def team_page_url(team: frappe._dict, owner: frappe._dict | None) -> str | None:
	if team.is_personal:
		# A disabled user has no profile page
		has_profile = owner and owner.enabled and owner.username and personal_teams_enabled()
		return f"/@{owner.username}" if has_profile else None
	return f"/{team.route}" if team.is_published and team.route else None


def fill_blank_username(user: str):
	# Frappe leaves a Website User's username blank when their first name is taken.
	username, first_name, email = frappe.db.get_value("User", user, ["username", "first_name", "email"])
	if username:
		return
	base = frappe.scrub(first_name or (email or user).split("@")[0])
	username = append_number_if_name_exists("User", base, fieldname="username")
	frappe.db.set_value("User", user, "username", username)


def set_team_from_sole_membership(doc, event=None):
	"""Fill an empty team from the user's only enabled membership.

	Zero or several memberships leave it empty rather than this picking a team on
	the user's behalf; where the field is reqd, that raises.
	"""
	if doc.team:
		return

	teams = my_team_names(frappe.session.user)
	if len(teams) == 1:
		doc.team = teams[0]


class BuzzTeam(WebsiteGenerator):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from buzz.events.doctype.event_external_link.event_external_link import EventExternalLink

		about: DF.TextEditor | None
		accept_community_submissions: DF.Check
		connected_site_url: DF.Data | None
		is_featured: DF.Check
		is_personal: DF.Check
		is_published: DF.Check
		links: DF.Table[EventExternalLink]
		logo: DF.AttachImage | None
		meta_image: DF.AttachImage | None
		og_image: DF.AttachImage | None
		route: DF.Data | None
		short_description: DF.SmallText | None
		slug: DF.Data | None
		team_name: DF.Data
	# end: auto-generated types

	def autoname(self):
		# WebsiteGenerator would name the team after its title; the BTEAM.#### series names it.
		pass

	def onload(self):
		super().onload()
		self.set_onload("can_manage_members", can_manage_members(self.name))

	def validate(self):
		if not self.slug:
			self.set_slug()
		if self.is_personal:
			self.is_published = self.accept_community_submissions = 0
		# Submissions are listed on the public page, so a private team has nowhere to show them.
		if self.accept_community_submissions and not self.is_published:
			frappe.throw(_("Only a public team can accept community event submissions."))
		# After the slug: the first publish builds the route from it.
		super().validate()

	def make_route(self) -> str:
		return f"community/{self.slug}"

	def on_update(self):
		from buzz.events.community_og_image import enqueue_generate_for

		super().on_update()
		enqueue_generate_for(self.name)

	def get_context(self, context):
		from buzz.events.doctype.buzz_team.team_page import TeamPage

		apply_site_context(context)
		vary_on_accept()
		# The header differs per visitor and the timeline changes by the hour.
		context.no_cache = 1
		context.update(TeamPage(self).as_context())

	def set_slug(self):
		slug = frappe.website.utils.cleanup_page_name(self.team_name).replace("_", "-")
		# Two users called Sam both want "sams-team", and the column is unique.
		self.slug = append_number_if_name_exists("Buzz Team", slug, fieldname="slug")

	def after_insert(self):
		frappe.get_doc(
			{
				"doctype": "Buzz Team Membership",
				"team": self.name,
				"user": self.flags.owner_user or frappe.session.user,
				"team_role": "Owner",
				"enabled": 1,
			}
		).insert(ignore_permissions=True)
		create_team_settings(self.name)

	@frappe.whitelist()
	def search_addable_users(self, txt: str = "") -> list[dict]:
		"""Users who could still join this team, matched on email or full name.

		Website users are in on purpose: frappe's own `user_query` hides them, but an attendee
		is as likely to be a colleague as anyone. Team roles grant no desk access, so they
		stay Website Users.
		"""
		self.check_can_manage_members()

		pattern = f"%{txt}%"
		users = frappe.get_all(
			"User",
			filters=[
				["enabled", "=", 1],
				["name", "not in", [*frappe.STANDARD_USERS, *self.member_users()]],
			],
			or_filters=[["email", "like", pattern], ["full_name", "like", pattern]],
			fields=["name", "full_name", "email"],
			order_by="full_name asc",
			limit_page_length=SEARCH_LIMIT,
		)
		# Since Frappe v17 the ID is random, so the address is what tells people apart.
		return [
			{
				"value": user.name,
				"description": " · ".join(part for part in (user.full_name, user.email) if part),
			}
			for user in users
		]

	def member_users(self) -> list[str]:
		return frappe.get_all(
			"Buzz Team Membership", filters={**HUMAN_MEMBER_FILTERS, "team": self.name}, pluck="user"
		)

	def check_can_manage_members(self):
		if not can_manage_members(self.name):
			frappe.throw(_("You cannot manage members of this team."), frappe.PermissionError)

	@frappe.whitelist()
	def add_members(self, members: str) -> int:
		"""Put existing users on this team. Returns how many of them were newly added."""
		self.check_can_manage_members()

		added = [
			member.get("user")
			for member in parse_members(members)
			# upsert_membership inserts with ignore_permissions, hence the guard above.
			if upsert_membership(self.name, member.get("user"), member.get("team_role"))
		]
		for user in added:
			self.send_added_mail(user)
		return len(added)

	def send_added_mail(self, user: str):
		if not (recipient := email_of(user)):
			return
		frappe.sendmail(
			recipients=[recipient],
			subject=_("You have been added to {0}").format(self.team_name),
			template="team_member_added",
			raw_html=True,
			add_css=False,
			args={"team_name": self.team_name},
			reference_doctype=self.doctype,
			reference_name=self.name,
		)


def parse_members(members: str) -> list[dict]:
	"""Rows of {user, team_role} as the form sends them."""
	rows = frappe.parse_json(members)
	if any(row.get("team_role") == "Owner" for row in rows):
		frappe.throw(_("Ownership of a team cannot be granted."))
	return rows
