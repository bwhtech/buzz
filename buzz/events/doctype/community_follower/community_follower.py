# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.query_builder.functions import Count


def is_followable_team(team) -> bool:
	"""The one place that decides which teams can be followed: published communities for now.

	Takes a team name or a loaded team. Personal profiles (`is_personal`) are left out until
	following people is turned on; relax the check here when it is.
	"""
	if isinstance(team, str):
		team = frappe.db.get_value("Buzz Team", team, ["is_published", "is_personal"], as_dict=True)
	return bool(team and team.is_published and not team.is_personal)


def follower_counts(teams: list[str]) -> dict[str, int]:
	"""Followers per team, every team in one GROUP BY."""
	if not teams:
		return {}
	follower = frappe.qb.DocType("Community Follower")
	rows = (
		frappe.qb.from_(follower)
		.select(follower.team, Count("*"))
		.where(follower.team.isin(teams))
		.groupby(follower.team)
		.run()
	)
	return dict(rows)


def delete_team_followers(doc, method=None):
	"""Frappe ignores these links on delete (`ignore_links_on_delete`), so the rows go afterwards."""
	frappe.db.delete("Community Follower", {"team": doc.name})


def delete_user_follows(doc, method=None):
	frappe.db.delete("Community Follower", {"user": doc.name})


class CommunityFollower(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		is_muted: DF.Check
		notify_announcements: DF.Literal["", "Enabled", "Disabled"]
		notify_event_digests: DF.Literal["", "Enabled", "Disabled"]
		notify_event_reminders: DF.Literal["", "Enabled", "Disabled"]
		notify_new_events: DF.Literal["", "Enabled", "Disabled"]
		team: DF.Link
		user: DF.Link
	# end: auto-generated types

	def validate(self):
		self.validate_user()
		if not is_followable_team(self.team):
			frappe.throw(_("Only published communities can be followed."))
		self.validate_unique()

	def validate_user(self):
		if self.user == "Guest" or not frappe.db.get_value("User", self.user, "enabled"):
			frappe.throw(_("Only an active, signed-in user can follow a community."))

	def validate_unique(self):
		duplicate = frappe.db.exists(
			"Community Follower", {"team": self.team, "user": self.user, "name": ("!=", self.name)}
		)
		if duplicate:
			frappe.throw(_("You already follow this community."), frappe.DuplicateEntryError)


def on_doctype_update():
	frappe.db.add_unique("Community Follower", ["team", "user"])
	frappe.db.add_index("Community Follower", ["team", "is_muted"])
