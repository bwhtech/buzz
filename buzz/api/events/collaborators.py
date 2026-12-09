import frappe
from frappe.rate_limiter import rate_limit
from frappe.utils import get_email_addresses, get_user_by_email

from buzz.api.events.event_admin import managed_team, section_values
from buzz.api.events.exceptions import (
	AlreadyCollaborator,
	AlreadyOnTeam,
	CannotManageEvent,
	CollaboratorLoginRequired,
	CollaboratorWrongAccount,
	EventNotFound,
	InvalidCollaboratorInvitation,
	InvalidSectionAccess,
	UnknownCollaborator,
)
from buzz.api.schemas import APIResponse
from buzz.api.teams.schemas import InviteOutcome
from buzz.permissions import (
	EDIT,
	HUMAN_MEMBER_FILTERS,
	SECTIONS,
	VIEW,
	can_manage_members,
	get_section_access,
	team_role_of,
)

COLLABORATOR = "Buzz Event Collaborator"


class AcceptedInvitation(APIResponse):
	redirect_to: str


@frappe.whitelist()
def get_event_access(event: str) -> dict[str, str | None]:
	"""Section -> View | Edit | None for the session user."""
	return get_section_access(frappe.session.user, event)


@frappe.whitelist(methods=["POST"])
def invite_collaborators(event: str, invites: list[dict]) -> list[InviteOutcome]:
	team = managed_team(event)
	if not invites:
		return []
	for invite in invites:
		validate_sections(invite)
	emails = list({invite["email"].strip().lower() for invite in invites})
	members = frappe.get_all(
		"Buzz Team Membership", filters={**HUMAN_MEMBER_FILTERS, "team": team}, pluck="user"
	)
	team_members = {email.lower() for email in get_email_addresses(members, enabled=None)}
	existing = {
		row.email.lower(): row.name
		for row in frappe.get_all(
			COLLABORATOR,
			filters={"event": str(event), "email": ["in", emails]},
			fields=["name", "email"],
		)
		if row.email
	}
	return [invite_one(event, team, invite, team_members, existing) for invite in invites]


@frappe.whitelist(methods=["POST"])
def update_collaborator_access(event: str, email: str, sections: dict) -> None:
	managed_team(event)
	validate_sections(sections)
	row = existing_row(event, email)
	row.update(section_values(sections))
	row.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def revoke_collaborators(event: str, emails: list[str]) -> None:
	managed_team(event)
	if not emails:
		return
	normalized = [email.strip().lower() for email in emails]
	existing = {
		row.email.lower(): row.name
		for row in frappe.get_all(
			COLLABORATOR,
			filters={"event": str(event), "email": ["in", list(set(normalized))]},
			fields=["name", "email"],
		)
		if row.email
	}
	for email, norm in zip(emails, normalized, strict=True):
		name = existing.get(norm)
		if not name:
			UnknownCollaborator.throw(email=email)
		frappe.get_doc(COLLABORATOR, name).revoke()


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=60)
def accept_collaborator_invite(key: str) -> AcceptedInvitation:
	row = pending_invitation(key)
	redirect_to = f"/b/manage/events/{row.event}"
	if user := get_user_by_email(row.email):
		row.accept(verified_user(user, row.email))
		return AcceptedInvitation(redirect_to=redirect_to)
	new_user = create_user(row.email)
	row.accept(new_user.name)
	return AcceptedInvitation(redirect_to=start_session(new_user, redirect_to))


def validate_sections(sections: dict) -> None:
	for section, level in section_values(sections).items():
		allowed = (VIEW, EDIT) if section == "details_access" else ("", VIEW, EDIT)
		if level not in allowed:
			InvalidSectionAccess.throw(section=section.removesuffix("_access"))


def existing_row(event: str, email: str):
	name = frappe.db.exists(COLLABORATOR, {"event": event, "email": email.strip().lower()})
	if not name:
		UnknownCollaborator.throw(email=email)
	return frappe.get_doc(COLLABORATOR, name)


def invite_one(
	event: str,
	team: str,
	invite: dict,
	team_members: set[str] | None = None,
	existing: dict[str, str] | None = None,
) -> InviteOutcome:
	email = invite["email"].strip().lower()
	is_member = (
		email in team_members
		if team_members is not None
		else bool((user := get_user_by_email(email)) and team_role_of(user, team))
	)
	if is_member:
		AlreadyOnTeam.throw(email=email)

	name = (
		existing.get(email)
		if existing is not None
		else frappe.db.exists(COLLABORATOR, {"event": event, "email": email})
	)
	row = frappe.get_doc(COLLABORATOR, name) if name else frappe.new_doc(COLLABORATOR)
	if row.status == "Accepted":
		AlreadyCollaborator.throw(email=email)

	row.update({"event": event, "email": email} | section_values(invite))
	row.issue_invitation(frappe.session.user)
	if existing is not None:
		existing[email] = row.name
	return InviteOutcome(email=email, status="invited")


def pending_invitation(key: str):
	name = frappe.db.get_value(
		COLLABORATOR, {"invite_key_hash": frappe.utils.sha256_hash(key or ""), "status": "Pending"}
	)
	if not name:
		InvalidCollaboratorInvitation.throw()

	row = frappe.get_doc(COLLABORATOR, name)
	# The inviter's authority is checked now, not only when they sent it.
	if row.is_expired or not can_manage_members(row.team, row.invited_by):
		InvalidCollaboratorInvitation.throw()
	return row


def verified_user(user: str, email: str) -> str:
	"""The key is not a login for an existing account, which may be privileged."""
	if frappe.session.user == "Guest":
		CollaboratorLoginRequired.throw(email=email)
	if frappe.session.user != user:
		CollaboratorWrongAccount.throw()
	return user


def create_user(email: str):
	user = frappe.new_doc("User")
	user.update(
		{
			"email": email,
			"first_name": email.split("@")[0].title(),
			"send_welcome_email": 0,
			"user_type": "System User",
		}
	)
	user.append_roles("Buzz User")
	return user.insert(ignore_permissions=True)


def start_session(user, redirect_to: str) -> str:
	"""A new person proved the inbox, so they are logged in, or sent to set a password first."""
	if frappe.get_system_settings("disable_user_pass_login"):
		log_in_as(user.name)
		return redirect_to
	return f"{user._reset_password()}&redirect_to={redirect_to}"


def log_in_as(user: str) -> None:
	frappe.local.login_manager.login_as(user)
