"""The link in a team invitation. Opening it only shows the invitation; a button press accepts it.

Mail scanners, link previews and a second click all open links, so a link that joins the team as
soon as it is opened is used up before, or by, the person it was sent to.
"""

from urllib.parse import urlencode

import frappe
from frappe.core.api import user_invitation
from frappe.rate_limiter import rate_limit
from frappe.utils import get_fullname, get_url, get_user_by_email, sha256_hash

from buzz.api.events.collaborators import AcceptedInvitation, start_session, verified_user
from buzz.api.teams.exceptions import InvalidTeamInvite
from buzz.api.teams.schemas import TeamInviteDetails
from buzz.events.doctype.buzz_team_membership.buzz_team_membership import validate_team_invitation

INVITE_PAGE_PATH = "/b/manage/team-invite"


# Replaces Frappe's method of the same purpose, so the links it mails open Buzz's page.
# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=20, seconds=60)
def open_invitation(key: str) -> None:
	app_name = frappe.db.get_value("User Invitation", {"key": sha256_hash(key)}, "app_name")
	if app_name and app_name != "buzz":
		return user_invitation.accept_invitation(key)
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = get_url(f"{INVITE_PAGE_PATH}?{urlencode({'key': key})}")


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=20, seconds=60)
def get_team_invite(key: str) -> TeamInviteDetails:
	invitation = pending_invitation(key)
	existing = get_user_by_email(invitation.email)
	team_name, team_logo = frappe.db.get_value("Buzz Team", invitation.buzz_team, ["team_name", "logo"])
	return TeamInviteDetails(
		team_name=team_name,
		team_logo=team_logo,
		team_role=invitation.buzz_team_role,
		inviter=get_fullname(invitation.invited_by),
		email=invitation.email,
		needs_login=bool(existing) and existing != frappe.session.user,
	)


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=60)
def accept_team_invite(key: str) -> AcceptedInvitation:
	"""An existing account must be logged in. A new one is created and logged in by the key."""
	invitation = pending_invitation(key, for_update=True)
	existing = get_user_by_email(invitation.email)
	if existing:
		verified_user(existing, invitation.email)
	invitation.accept(ignore_permissions=True)
	redirect_to = f"/{invitation.get_redirect_to_path()}"
	if not existing:
		redirect_to = start_session(frappe.get_doc("User", invitation.user), redirect_to)
	return AcceptedInvitation(redirect_to=redirect_to)


def pending_invitation(key: str, for_update: bool = False):
	"""Lock the row to accept it, so two presses at once cannot both create the account."""
	filters = {"key": sha256_hash(key), "status": "Pending", "app_name": "buzz"}
	name = frappe.db.get_value("User Invitation", filters, for_update=for_update)
	if not name:
		InvalidTeamInvite.throw()
	invitation = frappe.get_doc("User Invitation", name)
	try:
		validate_team_invitation(invitation)
	except frappe.ValidationError:
		# The reason is about the inviter, and the invitee can only ask for a new invitation.
		frappe.clear_last_message()
		InvalidTeamInvite.throw()
	return invitation
