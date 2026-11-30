"""Checks shared by the APIs that hand out access to an event: collaborators and co-hosts."""

import frappe

from buzz.api.events.exceptions import CannotManageEvent, EventNotFound
from buzz.permissions import SECTIONS, can_manage_members


def managed_team(event: str) -> str:
	"""The event's team, when the session user is its Owner or Admin."""
	team = frappe.get_cached_value("Buzz Event", str(event), "team")
	if not team:
		EventNotFound.throw()
	if not can_manage_members(team):
		CannotManageEvent.throw()
	return team


def section_values(sections: dict) -> dict:
	fieldnames = [f"{section}_access" for section in SECTIONS]
	return {fieldname: sections[fieldname] or "" for fieldname in fieldnames if fieldname in sections}
