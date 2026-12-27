"""Co-hosts of an event: an organisation typed in by hand (Event Host), or a linked Buzz Team.

A linked team the adder does not manage starts Pending and shows nowhere until it accepts.
"""

from collections import defaultdict

import frappe
from frappe import _

from buzz.api.events.event_admin import managed_team, section_values
from buzz.api.events.exceptions import (
	CannotCoHostOwnEvent,
	CannotRespondToCoHostRequest,
	CoHostAlreadyAdded,
	CoHostNotFound,
	InvalidSectionAccess,
	TeamNotInvitable,
)
from buzz.api.events.schemas import CoHostCandidate, CoHostedEvent, EventHostRef
from buzz.events.doctype.buzz_team.buzz_team import (
	personal_team_owner,
	personal_team_owners,
	personal_teams_enabled,
	team_page_url,
)
from buzz.permissions import (
	ADMIN_ROLES,
	EDIT,
	SECTIONS,
	VIEW,
	can_manage_members,
	higher_level,
	my_teams,
	section_levels,
)
from buzz.subscriptions import notify_team

CO_HOST = "Event CoHost"
ACCEPTED, PENDING, DECLINED = "Accepted", "Pending", "Declined"
SEARCH_LIMIT = 10


def primary_host_of(team: str | None) -> EventHostRef | None:
	"""A team as a host: a personal team shows as its owner."""
	if not team:
		return None
	row = frappe.get_cached_value("Buzz Team", team, ["team_name", "logo", "is_personal"], as_dict=True)
	if not row:
		return None
	return team_host_ref(team, row, personal_team_owner(team) if row.is_personal else None)


def team_host_ref(team: str, row, owner) -> EventHostRef:
	if owner:
		return EventHostRef(host=team, label=owner.full_name, logo=owner.user_image, kind="person")
	return EventHostRef(host=team, label=row.team_name or team, logo=row.logo)


def co_host_rows(events: list[str], public: bool = False) -> dict[str, list[EventHostRef]]:
	"""Co-hosts per event in table order; `public` keeps only accepted ones.

	Read as SQL rather than through `get_list`: `Event Host` is filtered to the reader's
	own teams, and a co-host may belong to another.
	"""
	if not events:
		return {}
	co_host, host = frappe.qb.DocType(CO_HOST), frappe.qb.DocType("Event Host")
	query = (
		frappe.qb.from_(co_host)
		.left_join(host)
		.on(host.name == co_host.host)
		.select(co_host.parent, co_host.host, co_host.team, co_host.email, co_host.status)
		.select(host.host_name, host.logo, host.by_line)
		.select(*(co_host[f"{section}_access"] for section in SECTIONS))
		.where((co_host.parenttype == "Buzz Event") & co_host.parent.isin(events))
		.orderby(co_host.idx)
	)
	if public:
		query = query.where(co_host.status == ACCEPTED)
	rows = query.run(as_dict=True)
	linked = linked_host_refs({row.team for row in rows if row.team})
	by_event = defaultdict(list)
	for row in rows:
		if ref := host_ref(row, public, linked):
			by_event[row.parent].append(ref)
	return by_event


def co_hosts_of(event: str, public: bool = False) -> list[EventHostRef]:
	return co_host_rows([str(event)], public).get(str(event), [])


def host_ref(row, public: bool, linked: dict[str, EventHostRef]) -> EventHostRef | None:
	if row.team:
		return linked_host_ref(row, public, linked.get(row.team))
	if row.email:
		return invited_host_ref(row)
	return manual_host_ref(row)


def invited_host_ref(row) -> EventHostRef:
	return EventHostRef(
		host=row.email, label=row.email, kind="email", status=row.status, access=section_levels(row)
	)


def manual_host_ref(row) -> EventHostRef:
	label = row.host_name or row.host
	return EventHostRef(
		host=row.host, label=label, logo=row.logo, kind="manual", status=row.status, by_line=row.by_line
	)


def linked_host_ref(row, public: bool, ref: EventHostRef | None) -> EventHostRef | None:
	access = {} if public else section_levels(row)
	return ref and ref.model_copy(update={"status": row.status, "access": access})


def linked_host_refs(teams: set[str]) -> dict[str, EventHostRef]:
	"""Teams as linked hosts with their page links, in two queries however many teams there are."""
	if not teams:
		return {}
	rows = frappe.get_all(
		"Buzz Team",
		filters={"name": ["in", list(teams)]},
		fields=["name", "team_name", "logo", "is_personal", "is_published", "route"],
	)
	owners = personal_team_owners([row.name for row in rows if row.is_personal])
	return {
		row.name: team_host_ref(row.name, row, owners.get(row.name)).model_copy(
			update={"url": team_page_url(row, owners.get(row.name))}
		)
		for row in rows
	}


def co_hosted_events(team: str) -> list[str]:
	"""Events the team co-hosts and has accepted."""
	return accepted_co_host_events([team]).run(pluck=True)


def accepted_co_host_events(teams):
	"""Subquery of events co-hosted by any of `teams`, a list or a subquery."""
	co_host = frappe.qb.DocType(CO_HOST)
	return (
		frappe.qb.from_(co_host)
		.select(co_host.parent)
		.where((co_host.parenttype == "Buzz Event") & (co_host.status == ACCEPTED) & co_host.team.isin(teams))
	)


def add_team_co_host(event: str, team: str, sections: dict | None = None) -> EventHostRef:
	"""Accepted at once when the caller runs `team` too, else a request the team answers."""
	host_team = managed_team(event)
	access = validated_access(sections or {})
	if team == host_team:
		CannotCoHostOwnEvent.throw()
	ensure_invitable(team)
	doc = frappe.get_doc("Buzz Event", event)
	status = ACCEPTED if can_manage_members(team) else PENDING
	row = next((row for row in doc.co_hosts if row.team == team), None)
	if row and row.status != DECLINED:
		CoHostAlreadyAdded.throw()
	if row:
		row.update({"status": status, **access})
	else:
		doc.append("co_hosts", {"team": team, "status": status, **access})
	doc.save()
	if status == PENDING:
		notify_invited_team(doc, team)
	return next(ref for ref in co_hosts_of(event) if ref.host == team)


def ensure_invitable(team: str) -> None:
	"""The same teams search offers: public ones, people with a profile, or teams the caller runs."""
	row = frappe.db.get_value("Buzz Team", team, ["is_published", "is_personal"], as_dict=True)
	public = row and (personal_teams_enabled() if row.is_personal else row.is_published)
	if not (row and (public or can_manage_members(team))):
		TeamNotInvitable.throw()


def remove_linked_co_host(event: str, team: str | None = None, email: str | None = None) -> None:
	"""Remove a linked team, or withdraw an email invitation."""
	managed_team(event)
	doc = frappe.get_doc("Buzz Event", event)
	field, value = ("team", team) if team else ("email", email)
	doc.co_hosts = [row for row in doc.co_hosts if row.get(field) != value]
	doc.save()


def respond_to_request(event: str, team: str, accept: bool) -> None:
	"""Accept or decline a request, or leave an accepted event by declining it."""
	if not can_manage_members(team):
		CannotRespondToCoHostRequest.throw()
	filters = {"parenttype": "Buzz Event", "parent": str(event), "team": team}
	row = frappe.db.get_value(CO_HOST, filters, ["name", "status"], as_dict=True)
	if not row or row.status == DECLINED or (accept and row.status == ACCEPTED):
		CoHostNotFound.throw()
	status = ACCEPTED if accept else DECLINED
	# The co-host team cannot write the host's event, so only this row's status changes.
	frappe.db.set_value(CO_HOST, row.name, "status", status)
	frappe.clear_document_cache("Buzz Event", event)
	notify_host_team(event, team, status)


def update_access(event: str, team: str, sections: dict) -> None:
	"""Set what a linked co-host may manage. The team hears of it when access grows."""
	managed_team(event)
	values = validated_access(sections)
	doc = frappe.get_doc("Buzz Event", event)
	row = next((row for row in doc.co_hosts if row.team == team), None)
	if not row:
		CoHostNotFound.throw()
	widened = any(
		higher_level(level or None, row.get(field) or None) != (row.get(field) or None)
		for field, level in values.items()
	)
	row.update(values)
	doc.save()
	if widened and row.status == ACCEPTED:
		subject = _("{0} gave {1} more access to {2}").format(
			team_label(doc.team), team_label(team), doc.title
		)
		notify_admins(team, str(doc.name), subject, f"/b/manage/communities/{team}/co-hosting")


def validated_access(sections: dict) -> dict:
	values = section_values(sections)
	if invalid := next((field for field, level in values.items() if level not in ("", VIEW, EDIT)), None):
		InvalidSectionAccess.throw(section=invalid.removesuffix("_access"))
	return values


def co_hosting(team: str) -> list[CoHostedEvent]:
	"""Requests and accepted events of a team, for its Owners and Admins."""
	if not can_manage_members(team):
		CannotRespondToCoHostRequest.throw()
	co_host, event = frappe.qb.DocType(CO_HOST), frappe.qb.DocType("Buzz Event")
	rows = (
		frappe.qb.from_(co_host)
		.join(event)
		.on(event.name == co_host.parent)
		.select(event.name, event.title, event.route, event.start_date, event.end_date, event.team)
		.select(co_host.status, *(co_host[f"{section}_access"] for section in SECTIONS))
		.where((co_host.parenttype == "Buzz Event") & (co_host.team == team))
		.where(co_host.status.isin([ACCEPTED, PENDING]))
		.orderby(event.start_date, order=frappe.qb.desc)
	).run(as_dict=True)
	return [co_hosted_event(row) for row in rows]


def co_hosted_event(row) -> CoHostedEvent:
	return CoHostedEvent(
		event=str(row.name),
		title=row.title,
		route=row.route,
		start_date=row.start_date,
		end_date=row.end_date,
		host=primary_host_of(row.team),
		status=row.status,
		access=section_levels(row),
	)


def search_candidates(event: str, txt: str) -> list[CoHostCandidate]:
	"""Published teams, teams the caller runs, and people with a public profile."""
	host_team = managed_team(event)
	doc = frappe.get_doc("Buzz Event", event)
	taken = [host_team, *(row.team for row in doc.co_hosts if row.team)]
	candidates = (team_candidates(txt, taken) + person_candidates(txt, taken))[:SEARCH_LIMIT]
	managed = set(my_teams(frappe.session.user, ADMIN_ROLES).run(pluck=True))
	return [candidate.model_copy(update={"managed": candidate.team in managed}) for candidate in candidates]


def team_candidates(txt: str, taken: list[str]) -> list[CoHostCandidate]:
	team = frappe.qb.DocType("Buzz Team")
	visible = (team.is_published == 1) | team.name.isin(my_teams(frappe.session.user, ADMIN_ROLES))
	rows = (
		frappe.qb.from_(team)
		.select(team.name, team.team_name, team.logo, team.route)
		.where((team.is_personal == 0) & visible & team.name.notin(taken))
		.where(team.team_name.like(contains(txt)) | team.route.like(contains(txt)))
		.orderby(team.team_name)
		.limit(SEARCH_LIMIT)
	).run(as_dict=True)
	return [
		CoHostCandidate(
			team=row.name,
			label=row.team_name or row.name,
			logo=row.logo,
			kind="team",
			subtitle=f"/{row.route}" if row.route else None,
		)
		for row in rows
	]


def person_candidates(txt: str, taken: list[str]) -> list[CoHostCandidate]:
	"""Only people with a personal team, matched on name or username; never on email."""
	if not personal_teams_enabled():
		return []
	team, member, user = (frappe.qb.DocType(name) for name in ("Buzz Team", "Buzz Team Membership", "User"))
	rows = (
		frappe.qb.from_(team)
		.join(member)
		.on((member.team == team.name) & (member.team_role == "Owner") & (member.enabled == 1))
		.join(user)
		.on(user.name == member.user)
		.select(team.name, user.full_name, user.user_image, user.username)
		.where((team.is_personal == 1) & (user.enabled == 1) & user.username.isnotnull())
		.where(team.name.notin(taken))
		.where(user.full_name.like(contains(txt)) | user.username.like(contains(txt)))
		.orderby(user.full_name)
		.limit(SEARCH_LIMIT)
	).run(as_dict=True)
	return [
		CoHostCandidate(
			team=row.name,
			label=row.full_name,
			logo=row.user_image,
			kind="person",
			subtitle=f"@{row.username}",
		)
		for row in rows
	]


def contains(txt: str) -> str:
	"""A LIKE pattern matching `txt` anywhere, with typed % and _ taken literally."""
	escaped = txt.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
	return f"%{escaped}%"


def notify_invited_team(doc, team: str) -> None:
	host = primary_host_of(doc.team)
	subject = _("{0} invited {1} to co-host {2}").format(host.label, team_label(team), doc.title)
	notify_admins(team, str(doc.name), subject, f"/b/manage/communities/{team}/co-hosting")


def notify_host_team(event: str, team: str, status: str) -> None:
	doc = frappe.get_cached_doc("Buzz Event", event)
	verb = _("accepted") if status == ACCEPTED else _("declined")
	subject = _("{0} {1} co-hosting {2}").format(team_label(team), verb, doc.title)
	notify_admins(doc.team, str(doc.name), subject, f"/b/manage/events/{doc.name}")


def notify_admins(team: str, event: str, subject: str, link: str) -> None:
	notify_team("co_host_update", team, subject, "Buzz Event", event, link, roles=ADMIN_ROLES, event=event)


def team_label(team: str) -> str:
	host = primary_host_of(team)
	return host.label if host else team
