from datetime import datetime

from buzz.api.schemas import APIResponse


class FollowPreferences(APIResponse):
	"""Per-community overrides: "" inherits the global setting, else "Enabled" or "Disabled"."""

	notify_announcements: str
	notify_new_events: str
	notify_event_reminders: str
	notify_event_digests: str


class FollowStatus(APIResponse):
	is_following: bool
	is_muted: bool
	follower_count: int
	preferences: FollowPreferences | None = None


class FollowedCommunity(APIResponse):
	team: str
	team_name: str
	route: str | None
	logo: str | None
	short_description: str | None
	is_muted: bool
	preferences: FollowPreferences
	upcoming_event_count: int


class NotificationPreferences(APIResponse):
	mute_all_community_emails: bool
	notify_announcements: bool
	notify_new_events: bool
	notify_event_reminders: bool
	notify_event_digests: bool


class FollowerRow(APIResponse):
	name: str
	user: str
	full_name: str | None
	email: str | None
	user_image: str | None
	is_muted: bool
	creation: datetime


class CommunityFollowersResponse(APIResponse):
	total: int
	# Followers matching `search` and `filter_status`, for paging.
	filtered_total: int
	emailable: int
	muted: int
	followers: list[FollowerRow]
