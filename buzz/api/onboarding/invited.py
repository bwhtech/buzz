"""The team a new user joined through an invite, shown in place of the fork."""

import frappe
from frappe.utils import get_fullname, today

from buzz.api.onboarding.schemas import InvitedTeam
from buzz.permissions import HUMAN_MEMBER_FILTERS, INTEGRATION_ROLE
from buzz.users import email_of


def invited_team(user: str) -> InvitedTeam | None:
	membership = frappe.db.get_value(
		"Buzz Team Membership",
		{"user": user, "enabled": 1, "team_role": ("not in", ("Owner", INTEGRATION_ROLE))},
		["team", "team_role"],
		as_dict=True,
		order_by="creation asc",
	)
	if not membership:
		return None
	team = frappe.get_cached_value(
		"Buzz Team", membership.team, ["name", "team_name", "logo", "is_personal"], as_dict=True
	)
	if not team or team.is_personal:
		return None
	return InvitedTeam(
		name=team.name,
		team_name=team.team_name,
		logo=team.logo,
		team_role=membership.team_role,
		invited_by=inviter(user, team.name),
		member_count=frappe.db.count("Buzz Team Membership", {"team": team.name, **HUMAN_MEMBER_FILTERS}),
		upcoming_event_count=frappe.db.count(
			"Buzz Event", {"team": team.name, "is_published": 1, "start_date": (">=", today())}
		),
	)


def inviter(user: str, team: str) -> str | None:
	if not (email := email_of(user)):
		return None
	invited_by = frappe.db.get_value(
		"User Invitation", {"email": email, "buzz_team": team, "status": "Accepted"}, "invited_by"
	)
	return get_fullname(invited_by) if invited_by else None
