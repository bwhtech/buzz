# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe.query_builder import Criterion
from frappe.query_builder.builder import QueryBuilder

from buzz.users import email_of

WRITE_ROLES = frozenset({"Owner", "Admin", "Manager"})
ADMIN_ROLES = frozenset({"Owner", "Admin"})
CHECKIN_ROLES = frozenset({"Owner", "Admin", "Manager", "Frontdesk"})
# A bot role for partner sites: it holds a membership but no access of its own.
INTEGRATION_ROLE = "Integration"
# Filters for the people on a team, leaving out integration users.
HUMAN_MEMBER_FILTERS = {"enabled": 1, "team_role": ["!=", INTEGRATION_ROLE]}
WRITE_PTYPES = frozenset({"write", "create", "submit", "cancel", "amend", "delete"})

SECTIONS = ("details", "guests", "ticketing", "payments", "talks", "sponsors", "communications")
# Money: transactions, payments and refunds. Among team roles only write roles reach it.
PAYMENTS = "payments"
EDIT = "Edit"
TEAM_ROLES = ("Owner", "Admin", "Manager", "Frontdesk", "Viewer")
VIEW = "View"

DOCTYPE_SECTION = {
	"Buzz Event": "details",
	"Additional Event Page": "details",
	"Event Booking": "guests",
	"Event Ticket": "guests",
	"Event Check In": "guests",
	"Event Check-in Zone": "guests",
	"Event Feedback": "guests",
	"Event Ticket Type": "ticketing",
	"Event Ticket Category": "ticketing",
	"Ticket Add-on": "ticketing",
	"Buzz Coupon Code": "ticketing",
	"Ticket Hold": "ticketing",
	"Offline Payment Method": "ticketing",
	"Buzz Custom Field": "ticketing",
	"Event Talk": "talks",
	"Talk Proposal": "talks",
	"Buzz Schedule": "talks",
	"Buzz Schedule Track": "talks",
	"Event Sponsor": "sponsors",
	"Sponsorship Tier": "sponsors",
	"Sponsorship Enquiry": "sponsors",
	"Event Communication": "communications",
}

# A Buzz Form collects the rows of one doctype, so it belongs to that doctype's section.
FORM_SECTION = {**DOCTYPE_SECTION, "Event Booking Attendee": "guests"}
FORM_DOCTYPES_BY_SECTION = {
	section: [doctype for doctype, mapped in FORM_SECTION.items() if mapped == section]
	for section in SECTIONS
	if section in FORM_SECTION.values()
}

# Attendees, sponsors and speakers reach their own rows without any membership.
OWNER_VISIBLE_DOCTYPES = frozenset({"Event Booking", "Event Ticket", "Sponsorship Enquiry", "Event Talk"})

# The column naming who a row belongs to: a booking made on someone else's behalf, or a
# guest checkout running as Administrator, leaves `owner` naming neither buyer nor attendee.
IDENTITY_FIELDS = {"Event Booking": "user", "Event Ticket": "attendee_email"}
# These name their person by address, which is not the user ID for users made since Frappe v17.
EMAIL_IDENTITY_FIELDS = frozenset({"attendee_email"})


def identity_of(user: str, field: str) -> str | None:
	"""How `field` names `user`: by address for an email field, else by user ID."""
	return email_of(user) if field in EMAIL_IDENTITY_FIELDS else user


def is_unrestricted(user: str) -> bool:
	return user == "Administrator" or "System Manager" in frappe.get_roles(user)


def as_sql(criterion: Criterion | None) -> str | None:
	"""Render a criterion the way the query engine itself does.

	A permission query hook hands back SQL text: whatever it returns is stringified,
	and pypika defaults to ANSI double quotes, which MariaDB reads as string literals.
	"""
	if criterion is None:
		return None
	quote_char = "`" if frappe.db.db_type == "mariadb" else '"'
	return criterion.get_sql(with_namespace=True, quote_char=quote_char)


def my_teams(user: str, team_roles: frozenset[str] | None = None) -> QueryBuilder:
	membership = frappe.qb.DocType("Buzz Team Membership")
	query = (
		frappe.qb.from_(membership)
		.select(membership.team)
		.where(
			(membership.user == user) & (membership.enabled == 1) & (membership.team_role != INTEGRATION_ROLE)
		)
	)
	return query.where(membership.team_role.isin(list(team_roles))) if team_roles else query


def my_team_names(user: str) -> list[str]:
	return frappe.get_all(
		"Buzz Team Membership", filters={**HUMAN_MEMBER_FILTERS, "user": user}, pluck="team"
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def team_link_query(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict | None
) -> list[tuple]:
	"""Link fields offer the user's own teams only.

	Narrower than the read permission on purpose: a System Manager reads every team for
	support, but stamping a document with a team they are not on is never intended.
	"""
	pattern = f"%{txt}%"
	return frappe.get_all(
		"Buzz Team",
		filters={**(filters or {}), "name": ("in", my_team_names(frappe.session.user))},
		or_filters=[["name", "like", pattern], ["team_name", "like", pattern]],
		fields=["name", "team_name"],
		order_by="team_name asc",
		limit_start=start,
		limit_page_length=page_len,
		as_list=True,
	)


def published_events() -> QueryBuilder:
	event = frappe.qb.DocType("Buzz Event")
	return frappe.qb.from_(event).select(event.name).where(event.is_published == 1)


def collaborator_events(user: str, section: str) -> QueryBuilder:
	collaborator = frappe.qb.DocType("Buzz Event Collaborator")
	return (
		frappe.qb.from_(collaborator)
		.select(collaborator.event)
		.where(
			(collaborator.user == user)
			& (collaborator.status == "Accepted")
			& collaborator[f"{section}_access"].isin([VIEW, EDIT])
		)
	)


def co_host_events(user: str, section: str, level: str = VIEW) -> QueryBuilder:
	"""Events a team of the user co-hosts with at least `level` on `section`, where its role reaches it."""
	co_host = frappe.qb.DocType("Event CoHost")
	levels = [EDIT] if level == EDIT else [VIEW, EDIT]
	roles = frozenset(role for role in TEAM_ROLES if team_role_access(role)[section] in levels)
	return (
		frappe.qb.from_(co_host)
		.select(co_host.parent)
		.where(
			(co_host.parenttype == "Buzz Event")
			& (co_host.status == "Accepted")
			& co_host[f"{section}_access"].isin(levels)
			& co_host.team.isin(my_teams(user, roles))
		)
	)


def delegated_events(event_name, user: str, section: str) -> Criterion:
	"""`event_name` is one the user reaches as a collaborator or through a co-hosting team."""
	return event_name.isin(collaborator_events(user, section)) | event_name.isin(
		co_host_events(user, section)
	)


def events_with_section_access(user: str, section: str) -> QueryBuilder:
	"""The team's events, plus the events a collaborator or co-host holds `section` on."""
	event = frappe.qb.DocType("Buzz Event")
	return (
		frappe.qb.from_(event)
		.select(event.name)
		.where(event.team.isin(my_teams(user)) | delegated_events(event.name, user, section))
	)


def events_with_transactions_access(user: str) -> QueryBuilder:
	"""Events whose money the user may see: their teams' as a write role, or payments collaborations."""
	event = frappe.qb.DocType("Buzz Event")
	return (
		frappe.qb.from_(event)
		.select(event.name)
		.where(
			event.team.isnotnull()
			& (event.team.isin(my_teams(user, WRITE_ROLES)) | delegated_events(event.name, user, PAYMENTS))
		)
	)


def my_bookings(user: str) -> QueryBuilder:
	booking = frappe.qb.DocType("Event Booking")
	return (
		frappe.qb.from_(booking).select(booking.name).where((booking.user == user) | (booking.owner == user))
	)


def belongs_to_user(doc, user: str) -> bool:
	"""Whether `doc` names `user`, whether or not they are the one who created it."""
	if doc.owner == user:
		return True

	identity_field = IDENTITY_FIELDS.get(doc.doctype)
	identity = identity_field and identity_of(user, identity_field)
	# Attendee emails keep the casing they were typed in; MariaDB compares them the same way.
	if identity and (doc.get(identity_field) or "").lower() == identity.lower():
		return True

	# A ticket also belongs to whoever booked it, who is often not its attendee.
	if doc.doctype == "Event Ticket" and doc.booking:
		booking = frappe.db.get_value("Event Booking", doc.booking, ["user", "owner"], as_dict=True)
		return bool(booking) and user in (booking.user, booking.owner)

	return False


def team_role_of(user: str, team: str | None) -> str | None:
	if not team:
		return None
	return frappe.db.get_value(
		"Buzz Team Membership", {**HUMAN_MEMBER_FILTERS, "user": user, "team": team}, "team_role"
	)


def role_allows(team_role: str, ptype: str) -> bool:
	if ptype == "delete":
		return team_role in ADMIN_ROLES
	if ptype in WRITE_PTYPES:
		return team_role in WRITE_ROLES
	return True


def has_team_access(team: str | None, ptype: str, user: str) -> bool:
	"""Deny-only check for a document belonging to `team`."""
	if is_unrestricted(user):
		return True
	# An unstamped row predates the backfill; role permissions still gate it.
	if not team:
		return True

	team_role = team_role_of(user, team)
	return bool(team_role) and role_allows(team_role, ptype)


def team_role_access(team_role: str) -> dict[str, str | None]:
	if team_role in WRITE_ROLES:
		return dict.fromkeys(SECTIONS, EDIT)
	if team_role == "Frontdesk":
		access = {section: EDIT if section == "guests" else VIEW for section in SECTIONS}
	else:
		access = dict.fromkeys(SECTIONS, VIEW)
	return access | {PAYMENTS: None}


def collaborator_access(user: str, event: str) -> dict[str, str | None]:
	row = frappe.db.get_value(
		"Buzz Event Collaborator",
		{"event": event, "user": user, "status": "Accepted"},
		[f"{section}_access" for section in SECTIONS],
		as_dict=True,
	)
	return section_levels(row) if row else dict.fromkeys(SECTIONS)


def section_levels(row) -> dict[str, str | None]:
	"""Section -> View | Edit | None from a row's `<section>_access` fields."""
	return {section: row.get(f"{section}_access") or None for section in SECTIONS}


LEVEL_RANK = {None: 0, VIEW: 1, EDIT: 2}


def higher_level(first: str | None, second: str | None) -> str | None:
	return max(first, second, key=LEVEL_RANK.__getitem__)


def lower_level(first: str | None, second: str | None) -> str | None:
	return min(first, second, key=LEVEL_RANK.__getitem__)


def co_host_access_by_event(user: str, events: list[str] | None = None) -> dict[str, dict[str, str | None]]:
	"""`co_host_access` for many events at once; every co-hosted event when `events` is None."""
	co_host, membership = frappe.qb.DocType("Event CoHost"), frappe.qb.DocType("Buzz Team Membership")
	query = (
		frappe.qb.from_(co_host)
		.join(membership)
		.on(membership.team == co_host.team)
		.select(co_host.parent, membership.team_role, *(co_host[f"{section}_access"] for section in SECTIONS))
		.where(
			(co_host.parenttype == "Buzz Event")
			& (co_host.status == "Accepted")
			& (membership.user == user)
			& (membership.enabled == 1)
			& membership.team_role.isin(TEAM_ROLES)
		)
	)
	if events is not None:
		query = query.where(co_host.parent.isin(events or [""]))
	access: dict[str, dict[str, str | None]] = {}
	for row in query.run(as_dict=True):
		levels = access.setdefault(str(row.parent), dict.fromkeys(SECTIONS))
		cap = team_role_access(row.team_role)
		for section in SECTIONS:
			granted = lower_level(row[f"{section}_access"] or None, cap[section])
			levels[section] = higher_level(levels[section], granted)
	return access


def delegated_access(user: str, event: str) -> dict[str, str | None]:
	"""The higher of a collaborator row and co-host grants, per section."""
	collaborator = collaborator_access(user, event)
	co_host = co_host_access_by_event(user, [str(event)]).get(str(event), dict.fromkeys(SECTIONS))
	return {section: higher_level(collaborator[section], co_host[section]) for section in SECTIONS}


def event_team_of(event: str | int | None) -> str | None:
	if not event:
		return None
	return frappe.get_cached_value("Buzz Event", str(event), "team")


def team_members(team: str | None, roles: frozenset[str] | tuple[str, ...] | None = None) -> list[str]:
	"""Enabled human users on `team`, optionally narrowed to `roles`."""
	if not team:
		return []
	filters = {**HUMAN_MEMBER_FILTERS, "team": team}
	if roles is not None:
		filters["team_role"] = ("in", list(roles))
	return frappe.get_all("Buzz Team Membership", filters=filters, pluck="user")


def event_users(event: str | int | None, section: str | None = None, level: str = EDIT) -> list[str]:
	"""Everyone on `event` holding at least `level` on `section`, or Edit on any section when
	`section` is None: its team, accepted collaborators and accepted co-host teams."""
	if not event:
		return []
	event = str(event)
	levels = [EDIT] if level == EDIT else [VIEW, EDIT]
	roles = WRITE_ROLES if level == EDIT or section == PAYMENTS else TEAM_ROLES

	def granted(row) -> Criterion:
		if section:
			return row[f"{section}_access"].isin(levels)
		if level == EDIT:
			return Criterion.any([row[f"{name}_access"] == EDIT for name in SECTIONS])
		return Criterion.all([])

	collaborator = frappe.qb.DocType("Buzz Event Collaborator")
	collaborators = (
		frappe.qb.from_(collaborator)
		.select(collaborator.user)
		.where(
			(collaborator.event == event)
			& (collaborator.status == "Accepted")
			& collaborator.user.isnotnull()
			& (collaborator.user != "")
			& granted(collaborator)
		)
	)
	co_host, membership = frappe.qb.DocType("Event CoHost"), frappe.qb.DocType("Buzz Team Membership")
	co_hosts = (
		frappe.qb.from_(co_host)
		.join(membership)
		.on(membership.team == co_host.team)
		.select(membership.user)
		.where(
			(co_host.parenttype == "Buzz Event")
			& (co_host.parent == event)
			& (co_host.status == "Accepted")
			& (membership.enabled == 1)
			& membership.team_role.isin(list(roles))
			& granted(co_host)
		)
	)
	users = set(team_members(event_team_of(event), roles))
	users.update(collaborators.run(pluck=True), co_hosts.run(pluck=True))
	return sorted(users)


def get_section_access(user: str, event: str, team: str | None = None) -> dict[str, str | None]:
	"""Section -> "View" | "Edit" | None, for a team member, collaborator or co-host alike."""
	if is_unrestricted(user):
		return dict.fromkeys(SECTIONS, EDIT)

	if team is None:
		team = event_team_of(event)
	team_role = team_role_of(user, team)
	return team_role_access(team_role) if team_role else delegated_access(user, event)


def event_section_permissions(
	event: str, section: str, team: str | None = None, user: str | None = None
) -> dict[str, bool]:
	"""Resolve read/write/team flags for an event section in at most one membership lookup."""
	user = user or frappe.session.user
	if is_unrestricted(user):
		return {"can_read": True, "can_write": True, "has_team_read": True, "can_edit_team": True}

	if team is None:
		team = event_team_of(event)
	if not team:
		return {"can_read": True, "can_write": True, "has_team_read": True, "can_edit_team": False}

	team_role = team_role_of(user, team)
	if team_role:
		return {
			"can_read": True,
			"can_write": role_allows(team_role, "write"),
			"has_team_read": True,
			"can_edit_team": team_role in ADMIN_ROLES,
		}

	level = delegated_access(user, event)[section]
	return {
		"can_read": bool(level),
		"can_write": level == EDIT,
		"has_team_read": False,
		"can_edit_team": False,
	}


def collaborator_allows(user: str, event: str, section: str, ptype: str) -> bool:
	level = delegated_access(user, event)[section]
	if not level or ptype == "delete":
		return False
	return level == EDIT or ptype not in WRITE_PTYPES


def has_section_permission(
	event: str | None,
	section: str,
	ptype: str,
	user: str | None = None,
	team: str | None = None,
) -> bool:
	"""Deny-only check for a document of `event`'s `section`; team roles are unchanged."""
	user = user or frappe.session.user
	if is_unrestricted(user):
		return True
	if team is None and event:
		team = event_team_of(event)
	# An unstamped row predates the backfill; role permissions still gate it.
	if not team:
		return True
	if team_role := team_role_of(user, team):
		return role_allows(team_role, ptype)
	return collaborator_allows(user, event, section, ptype)


def can_add_guests_directly(event: str | int, user: str, team: str | None = None) -> bool:
	"""Team members who can create, or collaborators with Edit on guests. No System Manager bypass."""
	if user == "Guest":
		return False
	if team is None:
		team = event_team_of(event)
	if team_role := team_role_of(user, team):
		return role_allows(team_role, "create")
	return collaborator_allows(user, event, "guests", "create")


def can_check_in(event: str, user: str, team: str | None = None) -> bool:
	"""Front-desk work on an event. Unlike has_section_permission, an unstamped event fails closed."""
	if is_unrestricted(user):
		return True
	if team is None:
		team = event_team_of(event)
	if team_role := team_role_of(user, team):
		return team_role in CHECKIN_ROLES
	return collaborator_allows(user, event, "guests", "write")


def transactions_allows(
	event: str | None, ptype: str, user: str | None = None, team: str | None = None
) -> bool:
	"""Payments and refunds: team write roles, or a payments collaborator. Unlike
	has_section_permission, an unstamped event fails closed."""
	user = user or frappe.session.user
	if is_unrestricted(user):
		return True
	if team is None:
		team = event_team_of(event)
	if not team:
		return False
	if team_role := team_role_of(user, team):
		return team_role in WRITE_ROLES and role_allows(team_role, ptype)
	return collaborator_allows(user, event, PAYMENTS, ptype)


def can_view_transactions(event: str | None, user: str | None = None, team: str | None = None) -> bool:
	return transactions_allows(event, "read", user, team=team)


def team_query_conditions(user: str | None = None, doctype: str | None = None, **kwargs) -> str | None:
	user = user or frappe.session.user
	if is_unrestricted(user):
		return None

	table = frappe.qb.DocType(doctype)
	if doctype == "Buzz Event":
		if user == "Guest":
			return None
		return as_sql(
			table.name.isin(events_with_section_access(user, "details")) | (table.is_published == 1)
		)

	return as_sql(table.team.isin(my_teams(user)))


def form_section(form_doctype: str | None) -> str:
	return FORM_SECTION.get(form_doctype, "details")


def form_query_criterion(user: str, table) -> Criterion:
	"""A form is visible to whoever may read the rows it collects."""
	criterion = table.form_doctype.notin(list(FORM_SECTION)) & table.event.isin(
		events_with_section_access(user, "details")
	)
	for section, doctypes in FORM_DOCTYPES_BY_SECTION.items():
		criterion |= table.form_doctype.isin(doctypes) & table.event.isin(
			events_with_section_access(user, section)
		)
	return criterion


def derived_criterion(user: str, doctype: str | None) -> Criterion | None:
	if is_unrestricted(user):
		return None

	table = frappe.qb.DocType(doctype)
	if doctype == "Buzz Form":
		return form_query_criterion(user, table)

	criterion = table.event.isin(events_with_section_access(user, DOCTYPE_SECTION[doctype]))
	if doctype == "Buzz Schedule Track":
		criterion |= table.is_standard == 1
	if doctype in OWNER_VISIBLE_DOCTYPES:
		criterion |= table.owner == user

		identity_field = IDENTITY_FIELDS.get(doctype)
		if identity_field and (identity := identity_of(user, identity_field)):
			criterion |= table[identity_field] == identity

		if doctype == "Event Ticket":
			criterion |= table.booking.isin(my_bookings(user))
	if doctype == "Sponsorship Tier":
		criterion |= table.event.isin(published_events())

	return criterion


def derived_query_conditions(user: str | None = None, doctype: str | None = None, **kwargs) -> str | None:
	return as_sql(derived_criterion(user or frappe.session.user, doctype))


def team_doc_query_conditions(user: str | None = None, **kwargs) -> str | None:
	user = user or frappe.session.user
	if is_unrestricted(user):
		return None
	return as_sql(frappe.qb.DocType("Buzz Team").name.isin(my_teams(user)))


def membership_query_conditions(user: str | None = None, **kwargs) -> str | None:
	user = user or frappe.session.user
	if is_unrestricted(user):
		return None
	return as_sql(frappe.qb.DocType("Buzz Team Membership").team.isin(my_teams(user)))


def team_has_permission(doc, ptype: str = "read", user: str | None = None, **kwargs) -> bool:
	user = user or frappe.session.user
	if doc.doctype == "Buzz Event" and ptype not in WRITE_PTYPES and doc.is_published:
		return True
	if doc.doctype == "Buzz Event" and not doc.is_new():
		return has_section_permission(doc.name, "details", ptype, user)
	return has_team_access(doc.team, ptype, user)


def derived_has_permission(doc, ptype: str = "read", user: str | None = None, **kwargs) -> bool:
	user = user or frappe.session.user
	if doc.doctype == "Buzz Schedule Track" and doc.is_standard:
		return ptype not in WRITE_PTYPES or is_unrestricted(user)
	if doc.doctype in OWNER_VISIBLE_DOCTYPES and belongs_to_user(doc, user):
		return True
	if doc.doctype == "Sponsorship Tier" and ptype not in WRITE_PTYPES:
		if frappe.get_cached_value("Buzz Event", str(doc.event), "is_published"):
			return True

	# These doctypes carry no team column, so the team comes from their event.
	event = event_of(doc)
	team = event_team_of(event)
	if not team and doc.doctype in OWNER_VISIBLE_DOCTYPES:
		# `has_team_access` waves an unstamped row through for a half-migrated site. These
		# rows hold personal data, so they get no such pass — the checks above are the way in.
		return is_unrestricted(user)

	section = form_section(doc.form_doctype) if doc.doctype == "Buzz Form" else DOCTYPE_SECTION[doc.doctype]
	return has_section_permission(event, section, ptype, user, team=team or "")


def event_of(doc) -> str | None:
	# A new track names only its schedule; `event` is fetched from it after the permission check.
	if doc.doctype == "Buzz Schedule Track" and not doc.event and doc.schedule:
		return frappe.db.get_value("Buzz Schedule", doc.schedule, "event")
	return doc.event


def item_type_query_conditions(user: str | None = None, **kwargs) -> str | None:
	user = user or frappe.session.user
	if is_unrestricted(user):
		return None
	table = frappe.qb.DocType("Buzz Schedule Item Type")
	return as_sql((table.is_standard == 1) | table.team.isin(my_teams(user)))


def item_type_has_permission(doc, ptype: str = "read", user: str | None = None, **kwargs) -> bool:
	"""Standard types are shared by every team and changed only by System Managers."""
	user = user or frappe.session.user
	if doc.is_standard:
		return ptype not in WRITE_PTYPES or is_unrestricted(user)
	return has_team_access(doc.team, ptype, user)


def team_doc_has_permission(doc, ptype: str = "read", user: str | None = None, **kwargs) -> bool:
	user = user or frappe.session.user
	if is_unrestricted(user):
		return True

	team_role = team_role_of(user, doc.name)
	if not team_role:
		return doc.is_new()
	if ptype == "delete":
		return team_role == "Owner"
	if ptype in WRITE_PTYPES:
		return team_role in ADMIN_ROLES
	return True


def can_manage_members(team: str, user: str | None = None) -> bool:
	"""The membership-write rule below, asked about a team rather than a document."""
	user = user or frappe.session.user
	return is_unrestricted(user) or team_role_of(user, team) in ADMIN_ROLES


def team_admin_has_permission(doc, ptype: str = "read", user: str | None = None, **kwargs) -> bool:
	"""Memberships and settings are team administration: members read, Owner/Admin write."""
	user = user or frappe.session.user
	if is_unrestricted(user):
		return True

	team_role = team_role_of(user, doc.team)
	if not team_role:
		return False
	if ptype in WRITE_PTYPES:
		return team_role in ADMIN_ROLES
	return True
