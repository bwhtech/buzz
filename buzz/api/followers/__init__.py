"""Following communities: the follower's own endpoints, plus the organizer's follower list.

Every self endpoint acts on the session user; none takes a user argument.
"""

import frappe
from frappe.rate_limiter import rate_limit

from buzz.api.followers import services
from buzz.api.followers.schemas import (
	CommunityFollowersResponse,
	FollowedCommunity,
	FollowStatus,
	NotificationPreferences,
)


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=60, seconds=60)
def follow(team: str) -> FollowStatus:
	"""Follow a published community. Following twice is a no-op."""
	return services.follow(team)


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=60, seconds=60)
def unfollow(team: str) -> FollowStatus:
	"""Stop following and forget the per-community preferences. Unfollowing twice is a no-op."""
	return services.unfollow(team)


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=60, seconds=60)
def mute(team: str) -> FollowStatus:
	"""Keep following, but get no emails from this community."""
	return services.set_muted(team, True)


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=60, seconds=60)
def unmute(team: str) -> FollowStatus:
	return services.set_muted(team, False)


@frappe.whitelist()
def get_my_followed_communities() -> list[FollowedCommunity]:
	"""Newest follow first."""
	return services.my_followed_communities()


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=60, seconds=60)
def update_community_preferences(
	team: str,
	is_muted: bool | None = None,
	notify_announcements: str | None = None,
	notify_new_events: str | None = None,
	notify_event_reminders: str | None = None,
	notify_event_digests: str | None = None,
) -> FollowStatus:
	"""Override the global settings for one community. "" inherits, else "Enabled" or "Disabled"."""
	return services.update_community_preferences(
		team,
		is_muted,
		{
			"notify_announcements": notify_announcements,
			"notify_new_events": notify_new_events,
			"notify_event_reminders": notify_event_reminders,
			"notify_event_digests": notify_event_digests,
		},
	)


@frappe.whitelist()
def get_notification_preferences() -> NotificationPreferences:
	return services.global_preferences(services.session_user())


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=60, seconds=60)
def update_notification_preferences(
	mute_all_community_emails: bool | None = None,
	notify_announcements: bool | None = None,
	notify_new_events: bool | None = None,
	notify_event_reminders: bool | None = None,
	notify_event_digests: bool | None = None,
) -> NotificationPreferences:
	"""Set the defaults every followed community inherits. Fields left out keep their value."""
	return services.update_global_preferences(
		{
			"mute_all_community_emails": mute_all_community_emails,
			"notify_announcements": notify_announcements,
			"notify_new_events": notify_new_events,
			"notify_event_reminders": notify_event_reminders,
			"notify_event_digests": notify_event_digests,
		}
	)


@frappe.whitelist()
def get_community_followers(
	team: str,
	search: str | None = None,
	sort: str = "recent",
	page: int = 1,
	page_length: int = 50,
) -> CommunityFollowersResponse:
	"""The team's followers for its organizers. `sort` is recent, name or oldest."""
	return services.community_followers(team, search, sort, page, page_length)


# No rate limit: mail providers send every reader's one-click POST from a few shared IPs, and the
# signature is checked first.
# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET", "POST"], rate_limit=None)
def email_unsubscribe(
	team: str,
	email: str | None = None,
	doctype: str | None = None,
	name: str | None = None,
	action: str = "mute",
) -> None:
	"""The signed "Mute or unfollow" link and RFC 8058 one-click POST target in follower emails."""
	from buzz.emails import verify_signed_query

	if not verify_signed_query(allow_post=True) or not email:
		return
	services.email_unsubscribe(
		team, email, action, {"email": email, "doctype": doctype, "name": name, "team": team}
	)
