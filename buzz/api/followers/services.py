import frappe
from frappe import _
from frappe.query_builder import Criterion, Order
from frappe.query_builder.functions import Coalesce, Count
from frappe.utils import escape_html, get_url
from frappe.utils.verified_command import get_signed_params

from buzz.api.exceptions import ResourceNotFound
from buzz.api.followers.exceptions import (
	CannotViewFollowers,
	FollowLoginRequired,
	InvalidFollowerStatus,
	InvalidPreference,
	NotFollowable,
	NotFollowing,
)
from buzz.api.followers.schemas import (
	CommunityFollowersResponse,
	FollowedCommunity,
	FollowerRow,
	FollowPreferences,
	FollowStatus,
	NotificationPreferences,
)
from buzz.events.doctype.community_follower.community_follower import follower_counts, is_followable_team
from buzz.permissions import has_team_access
from buzz.www.communities import upcoming_counts

FOLLOWER = "Community Follower"
PREFERENCES = "Event User Preferences"

# Email category -> shared field name on both Community Follower and Event User Preferences.
CATEGORY_FIELDS = {
	"announcements": "notify_announcements",
	"new_events": "notify_new_events",
	"event_reminders": "notify_event_reminders",
	"event_digests": "notify_event_digests",
}
FOLLOWER_PREF_FIELDS = list(CATEGORY_FIELDS.values())
GLOBAL_PREF_FIELDS = ["mute_all_community_emails", *FOLLOWER_PREF_FIELDS]
# A user without an Event User Preferences row gets every community email.
GLOBAL_DEFAULTS = {"mute_all_community_emails": False} | dict.fromkeys(FOLLOWER_PREF_FIELDS, True)
OVERRIDE_VALUES = ("", "Enabled", "Disabled")
FOLLOWER_STATUSES = {None: None, "": None, "all": None, "active": 0, "muted": 1}
MAX_PAGE_LENGTH = 200


def session_user() -> str:
	user = frappe.session.user
	if user == "Guest":
		FollowLoginRequired.throw()
	return user


def follower_name(team: str, user: str) -> str | None:
	return frappe.db.get_value(FOLLOWER, {"team": team, "user": user})


def require_follower(team: str, user: str) -> str:
	name = follower_name(team, user)
	if not name:
		NotFollowing.throw()
	return name


def follower_count(team: str) -> int:
	return frappe.db.count(FOLLOWER, {"team": team})


def follow_status(team: str, user: str) -> FollowStatus:
	"""Also serves the public page, where the visitor may be a Guest."""
	row = None
	if user != "Guest":
		row = frappe.db.get_value(
			FOLLOWER, {"team": team, "user": user}, ["is_muted", *FOLLOWER_PREF_FIELDS], as_dict=True
		)
	return FollowStatus(
		is_following=bool(row),
		is_muted=bool(row and row.is_muted),
		follower_count=follower_count(team),
		preferences=preferences_of(row) if row else None,
	)


def preferences_of(row) -> FollowPreferences:
	return FollowPreferences(**{field: row.get(field) or "" for field in FOLLOWER_PREF_FIELDS})


def follow(team: str) -> FollowStatus:
	user = session_user()
	if not is_followable_team(team):
		NotFollowable.throw()
	if not follower_name(team, user):
		try:
			frappe.get_doc({"doctype": FOLLOWER, "team": team, "user": user}).insert(ignore_permissions=True)
		except frappe.DuplicateEntryError:
			# A double click raced this request; either way the user follows the team.
			frappe.clear_last_message()
	return follow_status(team, user)


def unfollow(team: str) -> FollowStatus:
	user = session_user()
	frappe.db.delete(FOLLOWER, {"team": team, "user": user})
	return follow_status(team, user)


def set_muted(team: str, muted: bool) -> FollowStatus:
	user = session_user()
	frappe.db.set_value(FOLLOWER, require_follower(team, user), "is_muted", int(muted))
	return follow_status(team, user)


def update_community_preferences(
	team: str, is_muted: bool | None, overrides: dict[str, str | None]
) -> FollowStatus:
	user = session_user()
	doc = frappe.get_doc(FOLLOWER, require_follower(team, user))
	for field, value in overrides.items():
		if value is None:
			continue
		if value not in OVERRIDE_VALUES:
			InvalidPreference.throw(value=value)
		doc.set(field, value)
	if is_muted is not None:
		doc.is_muted = int(is_muted)
	doc.save(ignore_permissions=True)
	return follow_status(team, user)


def global_preferences(user: str) -> NotificationPreferences:
	row = (
		frappe.db.get_value(PREFERENCES, {"user": user}, GLOBAL_PREF_FIELDS, as_dict=True) or GLOBAL_DEFAULTS
	)
	return NotificationPreferences(**{field: bool(row[field]) for field in GLOBAL_PREF_FIELDS})


def update_global_preferences(values: dict[str, bool | None]) -> NotificationPreferences:
	user = session_user()
	if name := frappe.db.exists(PREFERENCES, {"user": user}):
		doc = frappe.get_doc(PREFERENCES, name)
	else:
		doc = frappe.get_doc({"doctype": PREFERENCES, "user": user})
	for field, value in values.items():
		if value is not None:
			doc.set(field, int(value))
	doc.save(ignore_permissions=True)
	return global_preferences(user)


def my_followed_communities() -> list[FollowedCommunity]:
	user = session_user()
	follower = frappe.qb.DocType(FOLLOWER)
	team = frappe.qb.DocType("Buzz Team")
	rows = (
		frappe.qb.from_(follower)
		.join(team)
		.on(team.name == follower.team)
		.select(
			team.name.as_("team"),
			team.team_name,
			team.route,
			team.logo,
			team.short_description,
			follower.is_muted,
			*(follower[field] for field in FOLLOWER_PREF_FIELDS),
		)
		.where(follower.user == user)
		.orderby(follower.creation, order=Order.desc)
		.run(as_dict=True)
	)
	counts = upcoming_counts([row.team for row in rows])
	return [
		FollowedCommunity(
			team=row.team,
			team_name=row.team_name,
			route=row.route,
			logo=row.logo,
			short_description=row.short_description,
			is_muted=bool(row.is_muted),
			preferences=preferences_of(row),
			upcoming_event_count=counts.get(row.team, 0),
		)
		for row in rows
	]


def community_followers(
	team: str, search: str | None, filter_status: str | None, page: int, page_length: int
) -> CommunityFollowersResponse:
	if not frappe.db.exists("Buzz Team", team):
		ResourceNotFound.throw()
	if not has_team_access(team, "read", frappe.session.user):
		CannotViewFollowers.throw()
	if filter_status not in FOLLOWER_STATUSES:
		InvalidFollowerStatus.throw(value=filter_status)

	page = max(int(page), 1)
	page_length = min(max(int(page_length), 1), MAX_PAGE_LENGTH)
	follower = frappe.qb.DocType(FOLLOWER)
	user = frappe.qb.DocType("User")
	criteria = [follower.team == team]
	if (muted := FOLLOWER_STATUSES[filter_status]) is not None:
		criteria.append(follower.is_muted == muted)
	if search:
		pattern = f"%{search}%"
		criteria.append(user.full_name.like(pattern) | user.email.like(pattern))

	matching = (
		frappe.qb.from_(follower).join(user).on(user.name == follower.user).where(Criterion.all(criteria))
	)
	filtered_total = matching.select(Count("*")).run()[0][0]
	rows = (
		matching.select(
			follower.name,
			follower.user,
			user.full_name,
			user.email,
			user.user_image,
			follower.is_muted,
			follower.creation,
		)
		.orderby(follower.creation, order=Order.desc)
		.limit(page_length)
		.offset((page - 1) * page_length)
		.run(as_dict=True)
	)
	return CommunityFollowersResponse(
		total=follower_count(team),
		filtered_total=filtered_total,
		emailable=count_emailable_followers(team, "announcements"),
		muted=frappe.db.count(FOLLOWER, {"team": team, "is_muted": 1}),
		followers=[
			FollowerRow(
				**{
					field: row[field]
					for field in ("name", "user", "full_name", "email", "user_image", "creation")
				},
				is_muted=bool(row.is_muted),
			)
			for row in rows
		],
	)


def _emailable_query(team: str, category: str, exclude_event: str | None, *, count_only: bool = False):
	pref_field = CATEGORY_FIELDS[category]
	follower = frappe.qb.DocType(FOLLOWER)
	user = frappe.qb.DocType("User")
	prefs = frappe.qb.DocType(PREFERENCES)
	override = Coalesce(follower[pref_field], "")
	criteria = [
		follower.team == team,
		follower.is_muted == 0,
		user.enabled == 1,
		user.email.isnotnull(),
		user.email != "",
		Coalesce(prefs.mute_all_community_emails, 0) == 0,
		(override == "Enabled") | ((override == "") & (Coalesce(prefs[pref_field], 1) == 1)),
	]
	if exclude_event:
		ticket = frappe.qb.DocType("Event Ticket")
		holders = (
			frappe.qb.from_(ticket)
			.select(ticket.attendee_email)
			.where(
				(ticket.event == str(exclude_event))
				& (ticket.docstatus == 1)
				# NOT IN over a NULL matches nothing, which would drop every follower.
				& ticket.attendee_email.isnotnull()
			)
		)
		criteria.append(user.email.notin(holders))

	query = (
		frappe.qb.from_(follower)
		.join(user)
		.on(user.name == follower.user)
		.left_join(prefs)
		.on(prefs.user == follower.user)
		.where(Criterion.all(criteria))
	)
	if count_only:
		return query.select(Count(user.email).distinct())
	return query.select(user.email).distinct().orderby(user.email)


def emailable_followers_of(team: str, category: str, exclude_event: str | None = None) -> list[str]:
	"""Emails of the team's followers who should get an email of `category`. For Stage 2 senders."""
	return [row[0] for row in _emailable_query(team, category, exclude_event).run()]


def count_emailable_followers(team: str, category: str, exclude_event: str | None = None) -> int:
	return _emailable_query(team, category, exclude_event, count_only=True).run()[0][0]


UNSUBSCRIBE_METHOD = "/api/method/buzz.api.followers.email_unsubscribe"


def email_unsubscribe(team: str, email: str, action: str, signed_params: dict) -> None:
	"""The footer link of a follower email. Its signature stands in for a session."""
	user = frappe.db.get_value("User", {"email": email}, "name") or email
	team_name = escape_html(frappe.db.get_value("Buzz Team", team, "team_name") or team)
	manage_link = f'<a href="{get_url("/b/manage/communities")}">{_("manage your community emails")}</a>'
	if action == "unfollow":
		frappe.db.delete(FOLLOWER, {"team": team, "user": user})
		title = _("Unfollowed")
		message = _("You no longer follow {0}. You can {1}.").format(frappe.bold(team_name), manage_link)
	else:
		frappe.db.set_value(FOLLOWER, {"team": team, "user": user}, "is_muted", 1)
		unfollow_url = get_url(
			f"{UNSUBSCRIBE_METHOD}?{get_signed_params(signed_params | {'action': 'unfollow'})}"
		)
		title = _("Muted")
		message = _("You will get no more emails from {0}. {1} or {2}.").format(
			frappe.bold(team_name),
			f'<a href="{unfollow_url}">{_("Unfollow completely")}</a>',
			manage_link,
		)
	if not frappe.in_test:
		frappe.db.commit()  # nosemgrep: frappe-manual-commit
	frappe.respond_as_web_page(title, message, indicator_color="green")
