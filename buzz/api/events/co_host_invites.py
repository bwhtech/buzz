"""Hosts invited by email. The person confirms on the invite page and joins through their personal team."""

import frappe
from frappe import _
from frappe.core.doctype.user_invitation.user_invitation import INVITATION_EXPIRY_DAYS
from frappe.rate_limiter import rate_limit
from frappe.utils import (
	add_days,
	get_datetime,
	get_fullname,
	get_url,
	get_user_by_email,
	now_datetime,
	sha256_hash,
	validate_email_address,
)

from buzz.api.events.co_hosts import (
	ACCEPTED,
	CO_HOST,
	DECLINED,
	PENDING,
	co_hosts_of,
	notify_host_team,
	primary_host_of,
	validated_access,
)
from buzz.api.events.collaborators import AcceptedInvitation, create_user, start_session, verified_user
from buzz.api.events.event_admin import managed_team
from buzz.api.events.exceptions import (
	CannotCoHostOwnEvent,
	CoHostAlreadyAdded,
	InvalidCollaboratorInvitation,
)
from buzz.api.events.schemas import CoHostInvite, EventHostRef
from buzz.api.teams.exceptions import PersonalTeamsDisabled
from buzz.events.doctype.buzz_team.buzz_team import (
	create_personal_team_for,
	personal_team_of,
	personal_teams_enabled,
)
from buzz.permissions import SECTIONS, can_manage_members

INVITE_PAGE_PATH = "/b/manage/co-host-invite"


@frappe.whitelist(methods=["POST"])
def invite_co_host(event: str, email: str, sections: dict) -> EventHostRef:
	"""Invite someone by email to host. They join once they confirm."""
	return invite_by_email(event, email, sections)


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=20, seconds=60)
def get_co_host_invite(key: str) -> CoHostInvite:
	return invitation_details(key)


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=60)
def accept_co_host_invite(key: str) -> AcceptedInvitation:
	return accept(key)


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=60)
def decline_co_host_invite(key: str) -> None:
	decline(key)


def invite_by_email(event: str, email: str, sections: dict) -> EventHostRef:
	"""Mail a fresh key. Inviting the same address again replaces the earlier key and access."""
	managed_team(event)
	if not personal_teams_enabled():
		PersonalTeamsDisabled.throw()
	email = validate_email_address(email.strip().lower(), throw=True)
	access = validated_access(sections)
	doc = frappe.get_doc("Buzz Event", event)
	user = get_user_by_email(email)
	ensure_not_hosting(doc, user and personal_team_of(user))
	key = frappe.generate_hash()
	row = next((row for row in doc.co_hosts if row.email == email), None) or doc.append("co_hosts", {})
	row.update({"email": email, "status": PENDING, **access, **invitation_stamp(key)})
	doc.save()
	send_invitation(doc, email, key, has_account=bool(user))
	return next(ref for ref in co_hosts_of(event) if ref.host == email)


def invitation_stamp(key: str) -> dict:
	return {
		"invite_key_hash": sha256_hash(key),
		"invited_by": frappe.session.user,
		"invited_at": now_datetime(),
	}


def ensure_not_hosting(doc, team: str | None) -> None:
	if team and team == doc.team:
		CannotCoHostOwnEvent.throw()
	if team and any(row.team == team and row.status != DECLINED for row in doc.co_hosts):
		CoHostAlreadyAdded.throw()


def send_invitation(doc, email: str, key: str, has_account: bool) -> None:
	host = primary_host_of(doc.team)
	frappe.sendmail(
		recipients=[email],
		subject=_("You have been invited to host {0}").format(doc.title),
		template="event_co_host_invitation",
		raw_html=True,
		add_css=False,
		args={
			"inviter": get_fullname(frappe.session.user),
			"host_name": host.label if host else "",
			"event_title": doc.title,
			"has_account": has_account,
			"invite_link": get_url(f"{INVITE_PAGE_PATH}?key={key}"),
			"expiry_days": INVITATION_EXPIRY_DAYS,
			"event_doc": doc,
		},
		reference_doctype="Buzz Event",
		reference_name=doc.name,
	)


def invitation_details(key: str) -> CoHostInvite:
	row = pending_invitation(key)
	event = frappe.db.get_value("Buzz Event", row.parent, ["title", "team"], as_dict=True)
	host = primary_host_of(event.team)
	return CoHostInvite(
		event_title=event.title,
		host_name=host.label if host else "",
		inviter=get_fullname(row.invited_by),
		email=row.email,
		has_account=bool(get_user_by_email(row.email)),
	)


def accept(key: str) -> AcceptedInvitation:
	"""An existing account must be logged in. A new one is created and logged in by the key."""
	row = pending_invitation(key)
	existing = get_user_by_email(row.email)
	new_user = None if existing else create_user(row.email)
	user = verified_user(existing, row.email) if existing else new_user.name
	team = create_personal_team_for(user).name
	ensure_not_hosting(frappe.get_doc("Buzz Event", row.parent), team)
	answer(row, {"team": team, "email": None, "status": ACCEPTED})
	notify_host_team(row.parent, team, ACCEPTED)
	redirect_to = landing_page(row)
	return AcceptedInvitation(redirect_to=start_session(new_user, redirect_to) if new_user else redirect_to)


def decline(key: str) -> None:
	answer(pending_invitation(key), {"status": DECLINED})


def answer(row, values: dict) -> None:
	# The invitee cannot write the host's event, so only this row changes.
	frappe.db.set_value(CO_HOST, row.name, {**values, "invite_key_hash": None})
	frappe.clear_document_cache("Buzz Event", row.parent)


def landing_page(row) -> str:
	"""The event's dashboard when the host gave any access, else its public page."""
	if any(row.get(f"{section}_access") for section in SECTIONS):
		return f"/b/manage/events/{row.parent}"
	return f"/events/{frappe.db.get_value('Buzz Event', row.parent, 'route')}"


def pending_invitation(key: str):
	fields = ["name", "parent", "email", "invited_by", "invited_at", *(f"{s}_access" for s in SECTIONS)]
	filters = {"parenttype": "Buzz Event", "invite_key_hash": sha256_hash(key or ""), "status": PENDING}
	row = frappe.db.get_value(CO_HOST, filters, fields, as_dict=True)
	if not row:
		InvalidCollaboratorInvitation.throw()
	expired = get_datetime(row.invited_at) < add_days(now_datetime(), -INVITATION_EXPIRY_DAYS)
	# The inviter's authority is checked now, not only when they sent it.
	host_team = frappe.db.get_value("Buzz Event", row.parent, "team")
	if expired or not can_manage_members(host_team, row.invited_by):
		InvalidCollaboratorInvitation.throw()
	return row
