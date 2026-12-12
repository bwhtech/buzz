import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime

from buzz.api.followers import (
	follow,
	get_community_followers,
	get_my_followed_communities,
	get_notification_preferences,
	mute,
	unfollow,
	unmute,
	update_community_preferences,
	update_notification_preferences,
)
from buzz.api.followers.exceptions import (
	CannotViewFollowers,
	FollowLoginRequired,
	InvalidFollowerSort,
	NotFollowable,
	NotFollowing,
)
from buzz.api.followers.services import count_emailable_followers, emailable_followers_of, follow_status
from buzz.events.doctype.community_follower.community_follower import is_followable_team
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	CommunityFollowerFactory,
	EventTicketFactory,
	UserFactory,
)


class FollowersTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = UserFactory.create_once("followers-owner@example.com").name
		cls.fan_email = "followers-fan@example.com"
		cls.other_fan_email = "followers-other-fan@example.com"
		cls.fan = UserFactory.create_once(cls.fan_email).name
		cls.other_fan = UserFactory.create_once(cls.other_fan_email).name
		cls.outsider = UserFactory.create_once("followers-outsider@example.com").name
		cls.viewer = UserFactory.create_once("followers-viewer@example.com").name
		frappe.db.set_value(
			"User", cls.other_fan, {"first_name": "Zelda", "last_name": "Quill", "full_name": "Zelda Quill"}
		)
		cls.manager = UserFactory.create_once("followers-manager@example.com").name
		# A Manager of some other team: Event Manager role, but none of this team's rows.
		frappe.get_doc("User", cls.outsider).add_roles("Event Manager")

	def setUp(self):
		frappe.set_user("Administrator")
		self.team = BuzzTeamFactory.create_owned_by(self.owner, "community").name
		BuzzTeamMembershipFactory.create(team=self.team, user=self.viewer, team_role="Viewer")
		# Manager earns Event Manager, which the doctype's role permissions need.
		BuzzTeamMembershipFactory.create(team=self.team, user=self.manager, team_role="Manager")
		# Global preferences outlive a test's follows; start each test from the defaults.
		frappe.db.delete("Event User Preferences", {"user": ["in", [self.fan, self.other_fan]]})

	def tearDown(self):
		frappe.set_user("Administrator")

	def as_fan(self, user: str | None = None):
		frappe.set_user(user or self.fan)

	def followers_row(self, user: str):
		return frappe.db.get_value(
			"Community Follower", {"team": self.team, "user": user}, ["name", "is_muted"], as_dict=True
		)

	def emailable(self, category: str = "announcements", **kwargs) -> list[str]:
		return emailable_followers_of(self.team, category, **kwargs)


class TestFollow(FollowersTestCase):
	def test_follow_creates_one_row_and_is_idempotent(self):
		self.as_fan()
		first = follow(self.team)
		second = follow(self.team)

		self.assertTrue(first.is_following)
		self.assertFalse(first.is_muted)
		self.assertEqual(first.follower_count, 1)
		self.assertEqual(second.follower_count, 1)
		self.assertEqual(first.preferences.notify_announcements, "")
		self.assertEqual(frappe.db.count("Community Follower", {"team": self.team, "user": self.fan}), 1)

	def test_unfollow_hard_deletes_and_refollow_starts_fresh(self):
		self.as_fan()
		follow(self.team)
		update_community_preferences(self.team, notify_announcements="Disabled", is_muted=True)

		status = unfollow(self.team)
		self.assertFalse(status.is_following)
		self.assertEqual(status.follower_count, 0)
		self.assertIsNone(self.followers_row(self.fan))
		self.assertEqual(unfollow(self.team).follower_count, 0)  # idempotent

		again = follow(self.team)
		self.assertTrue(again.is_following)
		self.assertFalse(again.is_muted)
		self.assertEqual(again.preferences.notify_announcements, "")

	def test_cannot_follow_unpublished_team(self):
		private = BuzzTeamFactory.create_owned_by(self.owner).name
		self.as_fan()
		with self.assertRaises(NotFollowable):
			follow(private)

	def test_cannot_follow_personal_team(self):
		personal = BuzzTeamFactory.create_owned_by(self.owner, is_personal=1).name
		self.as_fan()
		with self.assertRaises(NotFollowable):
			follow(personal)
		# A personal team stays unfollowable even if it were published.
		self.assertFalse(is_followable_team(frappe._dict(is_published=1, is_personal=1)))
		self.assertTrue(is_followable_team(frappe._dict(is_published=1, is_personal=0)))

	def test_guest_is_rejected(self):
		frappe.set_user("Guest")
		for call in (follow, unfollow, mute):
			with self.assertRaises(FollowLoginRequired):
				call(self.team)

	def test_doctype_rejects_duplicates_and_disabled_users(self):
		CommunityFollowerFactory.create(team=self.team, user=self.fan)
		with self.assertRaises(frappe.UniqueValidationError):
			CommunityFollowerFactory.create(team=self.team, user=self.fan)

		disabled = UserFactory.create_once("followers-disabled-joiner@example.com").name
		frappe.db.set_value("User", disabled, "enabled", 0)
		with self.assertRaises(frappe.ValidationError):
			CommunityFollowerFactory.create(team=self.team, user=disabled)

	def test_follow_status_reports_count_for_others(self):
		CommunityFollowerFactory.create(team=self.team, user=self.other_fan)
		status = follow_status(self.team, self.fan)
		self.assertFalse(status.is_following)
		self.assertIsNone(status.preferences)
		self.assertEqual(status.follower_count, 1)

	def test_deleting_team_removes_followers(self):
		CommunityFollowerFactory.create(team=self.team, user=self.fan)
		# The on_trash hooks, without deleting a team other fixtures may still hang off.
		frappe.get_doc("Buzz Team", self.team).run_method("on_trash")
		self.assertEqual(frappe.db.count("Community Follower", {"team": self.team}), 0)


class TestMute(FollowersTestCase):
	def test_mute_and_unmute(self):
		self.as_fan()
		follow(self.team)
		self.assertTrue(mute(self.team).is_muted)
		self.assertEqual(self.followers_row(self.fan).is_muted, 1)
		self.assertFalse(unmute(self.team).is_muted)

	def test_mute_when_not_following_is_rejected(self):
		self.as_fan()
		with self.assertRaises(NotFollowing):
			mute(self.team)
		with self.assertRaises(NotFollowing):
			unmute(self.team)
		with self.assertRaises(NotFollowing):
			update_community_preferences(self.team, notify_announcements="Enabled")


class TestPreferences(FollowersTestCase):
	def test_global_defaults_without_a_row(self):
		self.as_fan()
		prefs = get_notification_preferences()
		self.assertFalse(prefs.mute_all_community_emails)
		self.assertTrue(prefs.notify_announcements)
		self.assertTrue(prefs.notify_new_events)
		self.assertTrue(prefs.notify_event_reminders)
		self.assertTrue(prefs.notify_event_digests)

	def test_global_update_upserts_and_keeps_unsent_fields(self):
		self.as_fan()
		update_notification_preferences(notify_new_events=False)
		prefs = update_notification_preferences(mute_all_community_emails=True)
		self.assertTrue(prefs.mute_all_community_emails)
		self.assertFalse(prefs.notify_new_events)
		self.assertTrue(prefs.notify_event_digests)
		self.assertEqual(frappe.db.count("Event User Preferences", {"user": self.fan}), 1)

	def test_invalid_override_is_rejected(self):
		self.as_fan()
		follow(self.team)
		with self.assertRaises(frappe.ValidationError):
			update_community_preferences(self.team, notify_announcements="Sometimes")

	def test_enabled_override_beats_global_off(self):
		self.as_fan()
		follow(self.team)
		update_notification_preferences(notify_announcements=False)
		self.assertNotIn(self.fan_email, self.emailable())

		update_community_preferences(self.team, notify_announcements="Enabled")
		self.assertIn(self.fan_email, self.emailable())

	def test_disabled_override_beats_global_on(self):
		self.as_fan()
		follow(self.team)
		update_community_preferences(self.team, notify_new_events="Disabled")
		self.assertNotIn(self.fan_email, self.emailable("new_events"))
		self.assertIn(self.fan_email, self.emailable("announcements"))

	def test_blank_override_inherits_global(self):
		self.as_fan()
		follow(self.team)
		update_community_preferences(self.team, notify_event_reminders="Disabled")
		update_community_preferences(self.team, notify_event_reminders="")
		self.assertIn(self.fan_email, self.emailable("event_reminders"))
		update_notification_preferences(notify_event_reminders=False)
		self.assertNotIn(self.fan_email, self.emailable("event_reminders"))

	def test_mute_beats_enabled_override(self):
		self.as_fan()
		follow(self.team)
		update_community_preferences(self.team, notify_announcements="Enabled", is_muted=True)
		self.assertNotIn(self.fan_email, self.emailable())

	def test_global_mute_silences_everything(self):
		self.as_fan()
		follow(self.team)
		update_community_preferences(self.team, notify_event_digests="Enabled")
		update_notification_preferences(mute_all_community_emails=True)
		for category in ("announcements", "new_events", "event_reminders", "event_digests"):
			self.assertNotIn(self.fan_email, self.emailable(category))

	def test_my_followed_communities_includes_preferences_and_count(self):
		BuzzEventFactory.create(team=self.team, is_published=1)
		self.as_fan()
		follow(self.team)
		update_community_preferences(self.team, notify_new_events="Disabled")

		[community] = [row for row in get_my_followed_communities() if row.team == self.team]
		self.assertEqual(community.preferences.notify_new_events, "Disabled")
		self.assertEqual(community.upcoming_event_count, 1)


class TestRecipients(FollowersTestCase):
	def test_skips_disabled_users(self):
		disabled = UserFactory.create_once("followers-disabled@example.com").name
		frappe.db.set_value("User", disabled, "enabled", 1)
		CommunityFollowerFactory.create(team=self.team, user=disabled)
		CommunityFollowerFactory.create(team=self.team, user=self.fan)
		frappe.db.set_value("User", disabled, "enabled", 0)

		self.assertEqual(self.emailable(), [self.fan_email])
		self.assertEqual(count_emailable_followers(self.team, "announcements"), 1)

	def test_returns_user_email_not_user_name(self):
		renamed = UserFactory.create_once("followers-renamed@example.com").name
		frappe.db.set_value("User", renamed, "email", "followers-renamed-inbox@example.com")
		CommunityFollowerFactory.create(team=self.team, user=renamed)
		self.assertEqual(self.emailable(), ["followers-renamed-inbox@example.com"])

	def test_exclude_event_skips_submitted_ticket_holders(self):
		CommunityFollowerFactory.create(team=self.team, user=self.fan)
		CommunityFollowerFactory.create(team=self.team, user=self.other_fan)
		event = BuzzEventFactory.create(team=self.team).name
		EventTicketFactory.create("submitted", event=event, attendee_email=self.fan_email)
		EventTicketFactory.create(
			event=event, attendee_email=self.other_fan_email
		)  # a draft still being paid

		self.assertEqual(self.emailable(exclude_event=event), [self.other_fan_email])
		self.assertEqual(count_emailable_followers(self.team, "new_events", exclude_event=event), 1)
		self.assertEqual(sorted(self.emailable()), sorted([self.fan_email, self.other_fan_email]))


class TestOrganizerFollowers(FollowersTestCase):
	def setUp(self):
		super().setUp()
		CommunityFollowerFactory.create(team=self.team, user=self.fan)
		CommunityFollowerFactory.create(team=self.team, user=self.other_fan, is_muted=1)

	def test_lists_muted_followers_too(self):
		frappe.set_user(self.viewer)
		everyone = get_community_followers(self.team)
		self.assertEqual((everyone.total, everyone.filtered_total), (2, 2))
		self.assertEqual({row.user for row in everyone.followers}, {self.fan, self.other_fan})

	def test_sorts(self):
		frappe.set_user(self.owner)
		frappe.db.set_value(
			"Community Follower", {"user": self.fan}, "creation", add_days(now_datetime(), -30)
		)

		def order(sort):
			return [row.user for row in get_community_followers(self.team, sort=sort).followers]

		self.assertEqual(order("recent"), [self.other_fan, self.fan])
		self.assertEqual(order("oldest"), [self.fan, self.other_fan])
		names = {row.user: row.full_name for row in get_community_followers(self.team).followers}
		self.assertEqual(order("name"), sorted(names, key=names.get))
		with self.assertRaises(InvalidFollowerSort):
			get_community_followers(self.team, sort="loudest")

	def test_search_matches_name_or_email(self):
		frappe.set_user(self.owner)
		by_name = get_community_followers(self.team, search="Zelda")
		self.assertEqual([row.user for row in by_name.followers], [self.other_fan])
		self.assertEqual(by_name.followers[0].full_name, "Zelda Quill")
		by_email = get_community_followers(self.team, search="followers-fan@")
		self.assertEqual([row.user for row in by_email.followers], [self.fan])
		self.assertEqual(by_email.filtered_total, 1)

	def test_pages(self):
		frappe.set_user(self.owner)
		first = get_community_followers(self.team, page=1, page_length=1)
		second = get_community_followers(self.team, page=2, page_length=1)
		self.assertEqual(len(first.followers), 1)
		self.assertNotEqual(first.followers[0].user, second.followers[0].user)

	def test_outsiders_are_rejected(self):
		for user in (self.outsider, self.fan):
			frappe.set_user(user)
			with self.assertRaises(CannotViewFollowers):
				get_community_followers(self.team)

	def test_doctype_reads_are_scoped_to_team_members(self):
		frappe.set_user(self.outsider)
		self.assertEqual(frappe.get_list("Community Follower", filters={"team": self.team}), [])
		self.assertFalse(
			frappe.has_permission("Community Follower", "read", self.followers_row(self.fan).name)
		)
		frappe.set_user(self.manager)
		self.assertEqual(len(frappe.get_list("Community Follower", filters={"team": self.team})), 2)
		self.assertTrue(
			frappe.has_permission("Community Follower", "read", self.followers_row(self.fan).name)
		)
