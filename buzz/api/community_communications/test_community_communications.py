from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qsl, urlparse

import frappe
from frappe.email.doctype.email_queue.email_queue import SendMailContext
from frappe.email.queue import get_unsubcribed_url
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, get_datetime, get_url, getdate, now_datetime, today

from buzz.api.communications.exceptions import NoRecipients
from buzz.api.communities.reviews import CommunityReview
from buzz.api.community_communications import (
	cancel_communication,
	count_recipients,
	get_community_communications,
	send_communication,
	update_automation_settings,
)
from buzz.api.community_communications.automations import (
	on_event_published,
	schedule_event_digests,
	schedule_event_reminders,
)
from buzz.api.community_communications.dispatcher import claim, dispatch_due_communications
from buzz.api.community_communications.exceptions import (
	CannotSendCommunityCommunication,
	NotCancellable,
)
from buzz.api.community_communications.services import item_of
from buzz.api.followers import email_unsubscribe
from buzz.api.followers.exceptions import CannotViewFollowers
from buzz.api.followers.services import UNSUBSCRIBE_METHOD
from buzz.api.teams.exceptions import CannotEditTeam
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	CommunityCommunicationFactory,
	CommunityEventRequestFactory,
	CommunityFollowerFactory,
	EventTicketFactory,
	UserFactory,
)
from buzz.tests.utils import html_part, mute_outgoing_email

DOCTYPE = "Community Communication"


def _future_monday_and_month_start():
	base = getdate(add_days(today(), 14))
	monday = getdate(add_days(base, (7 - base.weekday()) % 7))
	# Two months later on the 1st: guaranteed past MONDAY's week so weekly & monthly windows don't overlap.
	month = monday.month + 2
	year = monday.year + (month - 1) // 12
	month = ((month - 1) % 12) + 1
	return monday, monday.replace(year=year, month=month, day=1)


MONDAY, FIRST_OF_MONTH = _future_monday_and_month_start()


def queued(name: str) -> list:
	return frappe.get_all(
		"Email Queue",
		filters={"reference_doctype": DOCTYPE, "reference_name": name},
		fields=["name", "message"],
	)


def queued_recipients(name: str) -> set[str]:
	queues = [row.name for row in queued(name)]
	if not queues:
		return set()
	return set(frappe.get_all("Email Queue Recipient", filters={"parent": ["in", queues]}, pluck="recipient"))


class CommunityCommunicationsTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = UserFactory.create_once("cc-owner@example.com").name
		cls.manager = UserFactory.create_once("cc-manager@example.com").name
		cls.viewer = UserFactory.create_once("cc-viewer@example.com").name
		cls.outsider = UserFactory.create_once("cc-outsider@example.com").name
		# A Manager of some other team: Event Manager role, but none of this team's rows.
		frappe.get_doc("User", cls.outsider).add_roles("Event Manager")
		cls.fan_email = "cc-fan@example.com"
		cls.other_fan_email = "cc-other-fan@example.com"
		cls.fan = UserFactory.create_once(cls.fan_email).name
		cls.other_fan = UserFactory.create_once(cls.other_fan_email).name

	def setUp(self):
		mute_outgoing_email(self)
		frappe.set_user("Administrator")
		self.team = BuzzTeamFactory.create_owned_by(self.owner, "community").name
		BuzzTeamMembershipFactory.create(team=self.team, user=self.manager, team_role="Manager")
		BuzzTeamMembershipFactory.create(team=self.team, user=self.viewer, team_role="Viewer")
		frappe.db.delete("Event User Preferences", {"user": ["in", [self.fan, self.other_fan]]})
		for user in (self.fan, self.other_fan):
			CommunityFollowerFactory.create(team=self.team, user=user)

	def tearDown(self):
		frappe.set_user("Administrator")

	def settings(self, **values):
		BuzzTeamFactory.set_settings(self.team, values)

	def communications(self, **filters) -> list:
		return frappe.get_all(DOCTYPE, filters={"team": self.team, **filters}, fields=["*"])

	def mute(self, user: str):
		frappe.db.set_value("Community Follower", {"team": self.team, "user": user}, "is_muted", 1)


class TestManualSend(CommunityCommunicationsTestCase):
	def test_immediate_send_mails_every_emailable_follower(self):
		self.mute(self.other_fan)
		frappe.set_user(self.manager)
		self.assertEqual(count_recipients(self.team).count, 1)

		item = send_communication(self.team, "Hello", "<p>Meetup news</p>")

		self.assertEqual(item.status, "Sent")
		self.assertEqual(item.recipient_count, 1)
		self.assertEqual(queued_recipients(item.name), {self.fan_email})
		queue = frappe.get_doc("Email Queue", queued(item.name)[0].name)
		html = html_part(frappe.safe_decode(SendMailContext(queue).build_message(self.fan_email)))
		self.assertIn("Meetup news", html)
		link = html.split("Mute or unfollow")[0].rsplit('href="', 1)[1].split('"')[0].strip()
		self.assertTrue(link.startswith(get_url(UNSUBSCRIBE_METHOD) + "?"), link)
		self.assertIn("_signature=", link)

	def test_scheduled_send_resolves_recipients_when_it_goes_out(self):
		frappe.set_user(self.manager)
		item = send_communication(self.team, "Later", "<p>Soon</p>", add_days(now_datetime(), 1))
		self.assertEqual(item.status, "Scheduled")
		self.assertFalse(queued(item.name))

		# A follower who mutes or leaves after scheduling is not mailed.
		frappe.set_user("Administrator")
		self.mute(self.fan)
		frappe.db.set_value(DOCTYPE, item.name, "scheduled_at", add_to_date(now_datetime(), minutes=-1))
		dispatch_due_communications()
		dispatch_due_communications()  # a second run claims nothing

		doc = frappe.get_doc(DOCTYPE, item.name)
		self.assertEqual(doc.status, "Sent")
		self.assertEqual(doc.recipient_count, 1)
		self.assertEqual(queued_recipients(item.name), {self.other_fan_email})
		self.assertEqual(len(queued(item.name)), 1)

	def test_exclude_registered_skips_ticket_holders(self):
		event = str(BuzzEventFactory.create(team=self.team).name)
		EventTicketFactory.create("submitted", event=event, attendee_email=self.fan_email)
		frappe.set_user(self.manager)
		self.assertEqual(count_recipients(self.team, event, exclude_registered=True).count, 1)
		item = send_communication(self.team, "Join", "<p>Come</p>", event=event, exclude_registered=True)
		self.assertEqual(queued_recipients(item.name), {self.other_fan_email})

	def test_nobody_to_send_to(self):
		self.mute(self.fan)
		self.mute(self.other_fan)
		frappe.set_user(self.manager)
		with self.assertRaises(NoRecipients):
			send_communication(self.team, "Hello", "<p>Hi</p>")

	def test_event_of_another_team_is_rejected(self):
		event = str(BuzzEventFactory.create().name)
		frappe.set_user(self.manager)
		with self.assertRaises(frappe.ValidationError):
			send_communication(self.team, "Hello", "<p>Hi</p>", event=event)

	def test_cancel_only_while_scheduled(self):
		frappe.set_user(self.manager)
		item = send_communication(self.team, "Later", "<p>Soon</p>", add_days(now_datetime(), 1))
		self.assertEqual(cancel_communication(item.name).status, "Cancelled")
		with self.assertRaises(NotCancellable):
			cancel_communication(item.name)
		sent = send_communication(self.team, "Now", "<p>Now</p>")
		with self.assertRaises(NotCancellable):
			cancel_communication(sent.name)

		frappe.set_user("Administrator")
		frappe.db.set_value(DOCTYPE, item.name, "scheduled_at", add_to_date(now_datetime(), minutes=-1))
		dispatch_due_communications()
		self.assertFalse(queued(item.name))

	def test_claim_takes_a_scheduled_row_once(self):
		frappe.set_user(self.manager)
		item = send_communication(self.team, "Later", "<p>Soon</p>", add_days(now_datetime(), 1))
		frappe.set_user("Administrator")

		self.assertEqual((claim(item.name), claim(item.name)), (True, False))
		self.assertEqual(frappe.db.get_value(DOCTYPE, item.name, "status"), "Sending")

	def test_claim_leaves_other_statuses_alone(self):
		frappe.set_user(self.manager)
		item = send_communication(self.team, "Later", "<p>Soon</p>", add_days(now_datetime(), 1))
		cancel_communication(item.name)
		frappe.set_user("Administrator")

		self.assertFalse(claim(item.name))
		self.assertEqual(frappe.db.get_value(DOCTYPE, item.name, "status"), "Cancelled")

	def test_cancel_stamps_modified(self):
		frappe.set_user(self.manager)
		item = send_communication(self.team, "Later", "<p>Soon</p>", add_days(now_datetime(), 1))
		frappe.db.set_value(DOCTYPE, item.name, "modified", "2026-01-01 00:00:00", update_modified=False)

		cancel_communication(item.name)

		self.assertGreater(frappe.db.get_value(DOCTYPE, item.name, "modified"), get_datetime("2026-01-01"))

	def test_send_error_marks_failed(self):
		frappe.set_user(self.manager)
		with patch("frappe.sendmail", side_effect=RuntimeError("smtp down")):
			item = send_communication(self.team, "Hello", "<p>Hi</p>")
		self.assertEqual(item.status, "Failed")

	def test_blank_dedupe_keys_do_not_collide(self):
		first = CommunityCommunicationFactory.create(team=self.team, dedupe_key=" ")
		second = CommunityCommunicationFactory.create(team=self.team, dedupe_key="")
		self.assertIsNone(first.reload().dedupe_key)
		self.assertIsNone(second.reload().dedupe_key)


class TestSenderName(CommunityCommunicationsTestCase):
	def test_a_middle_name_reads_the_same_on_send_cancel_and_list(self):
		sender = UserFactory.create_once("cc-middle-name@example.com")
		sender.update({"first_name": "Ada", "middle_name": "Byron", "last_name": "Lovelace"})
		sender.save(ignore_permissions=True)
		BuzzTeamMembershipFactory.create(team=self.team, user=sender.name, team_role="Manager")
		frappe.set_user(sender.name)

		sent = send_communication(self.team, "Later", "<p>Soon</p>", add_days(now_datetime(), 1))
		listed = get_community_communications(self.team).communications[0]
		cancelled = cancel_communication(sent.name)

		self.assertEqual({sent.sent_by, listed.sent_by, cancelled.sent_by}, {"Ada Byron Lovelace"})

	def test_a_row_without_an_owner_has_no_sender(self):
		for owner in ("", None):
			with self.subTest(owner=owner):
				row = CommunityCommunicationFactory.create(team=self.team)
				frappe.db.set_value(DOCTYPE, row.name, "owner", owner, update_modified=False)
				frappe.set_user(self.owner)

				listed = get_community_communications(self.team).communications
				self.assertEqual({item.sent_by for item in listed if item.name == row.name}, {""})
				stored = frappe.get_doc(DOCTYPE, row.name)
				stored.owner = owner
				self.assertEqual(item_of(stored).sent_by, "")
				frappe.set_user("Administrator")


class TestPermissions(CommunityCommunicationsTestCase):
	def test_viewer_reads_but_cannot_send(self):
		frappe.set_user(self.viewer)
		response = get_community_communications(self.team)
		self.assertFalse(response.can_write)
		self.assertEqual(response.emailable_followers, 2)
		with self.assertRaises(CannotSendCommunityCommunication):
			send_communication(self.team, "Hello", "<p>Hi</p>")

	def test_outsider_sees_nothing(self):
		CommunityCommunicationFactory.create(team=self.team)
		frappe.set_user(self.outsider)
		with self.assertRaises(CannotViewFollowers):
			get_community_communications(self.team)
		self.assertFalse(frappe.get_list(DOCTYPE, filters={"team": self.team}))

	def test_listing_uses_constant_queries_regardless_of_distinct_owners(self):
		def count_queries(fn):
			calls = 0
			orig_sql = frappe.db.__class__.sql

			def counting_sql(*args, **kwargs):
				nonlocal calls
				calls += 1
				return orig_sql(*args, **kwargs)

			frappe.db.__class__.sql = counting_sql
			try:
				result = fn()
				return calls, result
			finally:
				frappe.db.__class__.sql = orig_sql

		def unique_owner(index: int) -> str:
			user = UserFactory.create_once(f"cc-owner-{index}@example.com")
			frappe.db.set_value(
				"User",
				user.name,
				{"first_name": "Owner", "last_name": str(index), "full_name": f"Owner {index}"},
			)
			return str(user.name)

		first = CommunityCommunicationFactory.create(team=self.team)
		first.db_set("owner", unique_owner(0))
		frappe.set_user(self.owner)
		get_community_communications(self.team)  # Warm metadata, settings, and permission caches.

		frappe.local.fullnames = {}
		one_owner_queries, _ = count_queries(lambda: get_community_communications(self.team))

		for index in range(1, 5):
			doc = CommunityCommunicationFactory.create(team=self.team)
			doc.db_set("owner", unique_owner(index))

		frappe.local.fullnames = {}
		five_owner_queries, response = count_queries(lambda: get_community_communications(self.team))

		self.assertEqual(len(response.communications), 5)
		self.assertEqual({row.sent_by for row in response.communications}, {f"Owner {i}" for i in range(5)})
		self.assertEqual(five_owner_queries, one_owner_queries)

	def test_only_admins_change_settings(self):
		frappe.set_user(self.manager)
		with self.assertRaises(CannotEditTeam):
			update_automation_settings(self.team, auto_notify_new_event=True)
		with self.assertRaises(CannotEditTeam):
			update_automation_settings(self.team, support_email="help@example.com")

		frappe.set_user(self.owner)
		settings = update_automation_settings(
			self.team,
			auto_notify_new_event=True,
			auto_remind_before_days=2,
			event_digest_frequency="Weekly",
			support_email=" help@example.com ",
		)
		self.assertTrue(settings.auto_notify_new_event)
		self.assertFalse(settings.auto_notify_approved_events)
		self.assertEqual(settings.auto_remind_before_days, 2)
		self.assertEqual(settings.event_digest_frequency, "Weekly")
		self.assertEqual(get_community_communications(self.team).support_email, "help@example.com")

		# Turning reminders back off with 0 must save 0 rather than None.
		settings = update_automation_settings(self.team, auto_remind_before_days=0)
		self.assertEqual(settings.auto_remind_before_days, 0)

		with self.assertRaises(frappe.ValidationError):
			update_automation_settings(self.team, event_digest_frequency="Daily")

		# The address stays off event pages until the team turns it on.
		self.assertFalse(settings.show_support_email)
		shown = update_automation_settings(
			self.team, support_email="ask@example.com", show_support_email=True
		)
		self.assertTrue(shown.show_support_email)
		self.assertTrue(update_automation_settings(self.team).show_support_email)
		self.assertFalse(update_automation_settings(self.team, show_support_email=False).show_support_email)

	def test_clearing_the_support_email_stops_showing_it(self):
		update_automation_settings(self.team, support_email="old@example.com", show_support_email=True)
		cleared = update_automation_settings(self.team, support_email="", show_support_email=True)
		self.assertFalse(cleared.show_support_email)
		self.assertFalse(
			update_automation_settings(self.team, support_email="new@example.com").show_support_email
		)

	def test_only_admins_publish_the_support_email(self):
		frappe.set_user(self.manager)
		with self.assertRaises(CannotEditTeam):
			update_automation_settings(self.team, show_support_email=True)


class TestEmailUnsubscribe(CommunityCommunicationsTestCase):
	def setUp(self):
		super().setUp()
		self.item = CommunityCommunicationFactory.create(team=self.team).name
		request = getattr(frappe.local, "request", None)
		self.addCleanup(setattr, frappe.local, "request", request)
		self.addCleanup(setattr, frappe.local.flags, "signed_query_string", None)
		frappe.local.request = SimpleNamespace(method="GET", form={}, data=b"")

	def open_link(self, url: str):
		"""What a mail client does with the footer link, as a guest."""
		query = urlparse(url).query
		frappe.local.flags.signed_query_string = query
		params = {key: value for key, value in parse_qsl(query) if key != "_signature"}
		frappe.set_user("Guest")
		email_unsubscribe(**params)
		frappe.set_user("Administrator")

	def link(self, email: str) -> str:
		return get_unsubcribed_url(DOCTYPE, self.item, email, UNSUBSCRIBE_METHOD, {"team": self.team})

	def follower(self, user: str):
		return frappe.db.get_value("Community Follower", {"team": self.team, "user": user}, "is_muted")

	def test_link_mutes_then_offers_unfollow(self):
		self.open_link(self.link(self.fan_email))
		self.assertEqual(self.follower(self.fan), 1)
		self.assertEqual(self.follower(self.other_fan), 0)

		# The confirmation page carries its own signed unfollow link.
		page = frappe.local.message
		unfollow_url = page.split('href="')[1].split('"')[0]
		self.assertIn("action=unfollow", unfollow_url)
		self.open_link(unfollow_url)
		self.assertIsNone(self.follower(self.fan))
		self.open_link(self.link(self.fan_email))  # mute after unfollow is a no-op

	def test_tampered_link_changes_nothing(self):
		url = self.link(self.fan_email).replace("cc-fan%40example.com", "cc-other-fan%40example.com")
		self.open_link(url)
		self.assertEqual(self.follower(self.other_fan), 0)
		self.open_link(self.link(self.fan_email) + "&action=unfollow")
		self.assertEqual(self.follower(self.fan), 0)

	def test_confirmation_escapes_team_name(self):
		frappe.db.set_value("Buzz Team", self.team, "team_name", "<script>alert(1)</script>")
		self.open_link(self.link(self.fan_email))
		self.assertNotIn("<script>", frappe.local.message)
		self.assertIn("&lt;script&gt;", frappe.local.message)


class TestAutomations(CommunityCommunicationsTestCase):
	def test_published_event_notifies_once(self):
		event = BuzzEventFactory.create(team=self.team, is_published=0)
		self.assertFalse(self.communications())  # off by default, and unpublished

		self.settings(auto_notify_new_event=1)
		event.reload()
		event.is_published = 1
		event.save()
		event.is_published = 0
		event.save()
		event.is_published = 1
		event.save()

		rows = self.communications(trigger_type="Event Published")
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].event, str(event.name))
		self.assertEqual(rows[0].status, "Scheduled")
		self.assertGreater(rows[0].scheduled_at, now_datetime())
		self.assertIn("New event from", rows[0].message)

		frappe.db.set_value(DOCTYPE, rows[0].name, "scheduled_at", add_to_date(now_datetime(), minutes=-1))
		dispatch_due_communications()
		self.assertEqual(queued_recipients(rows[0].name), {self.fan_email, self.other_fan_email})

	def test_unpublishing_during_grace_window_cancels_dispatch(self):
		self.settings(auto_notify_new_event=1)
		event = BuzzEventFactory.create(team=self.team)
		row = self.communications(trigger_type="Event Published")[0]
		event.reload()
		event.is_published = 0
		event.save()

		frappe.db.set_value(DOCTYPE, row.name, "scheduled_at", add_to_date(now_datetime(), minutes=-1))
		dispatch_due_communications()

		self.assertEqual(frappe.db.get_value(DOCTYPE, row.name, "status"), "Cancelled")
		self.assertEqual(queued_recipients(row.name), set())

	def test_past_event_or_no_takers_skip(self):
		self.settings(auto_notify_new_event=1)
		event = BuzzEventFactory.create(team=self.team, is_published=0)
		event.is_published = 1
		event.start_date = event.end_date = add_days(today(), -2)
		event.flags.in_insert = True
		on_event_published(event)
		self.assertFalse(self.communications())

		other = BuzzTeamFactory.create_owned_by(self.owner, "community").name
		BuzzTeamFactory.set_settings(other, {"auto_notify_new_event": 1})
		BuzzEventFactory.create(team=other)
		self.assertFalse(frappe.get_all(DOCTYPE, filters={"team": other}))

	def test_approved_community_event_notifies_once(self):
		self.settings(auto_notify_approved_events=1)
		request = CommunityEventRequestFactory.create(community=self.team)
		frappe.set_user(self.owner)
		review = CommunityReview(self.team)
		review.review(request, "Approved")
		review.remove(request)
		request.status = "Pending"
		review.review(request, "Approved")
		frappe.set_user("Administrator")

		rows = self.communications(trigger_type="Event Approved")
		self.assertEqual(len(rows), 1)
		self.assertIsNone(rows[0].event)
		self.assertIn(request.event_title, rows[0].message)
		self.assertIn("Open event link", rows[0].message)

	def test_reminder_skips_registered_followers(self):
		self.settings(auto_remind_before_days=1)
		day = add_days(today(), 1)
		event = str(BuzzEventFactory.create(team=self.team, start_date=day, end_date=day).name)
		BuzzEventFactory.create(team=self.team)  # a month out: no reminder yet
		EventTicketFactory.create("submitted", event=event, attendee_email=self.fan_email)

		schedule_event_reminders()
		schedule_event_reminders()

		rows = self.communications(trigger_type="Event Reminder")
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].dedupe_key, f"event_reminder:{self.team}:{event}:1d")
		self.assertTrue(rows[0].subject.endswith("is tomorrow"))
		self.assertEqual(rows[0].status, "Sent")
		self.assertEqual(queued_recipients(rows[0].name), {self.other_fan_email})

	def test_weekly_and_monthly_digests(self):
		self.settings(event_digest_frequency="Weekly")
		in_week = add_days(MONDAY, 2)
		BuzzEventFactory.create(team=self.team, start_date=in_week, end_date=in_week, title="Week Talk")
		listed = CommunityEventRequestFactory.create(
			"approved",
			community=self.team,
			start_datetime=f"{add_days(MONDAY, 5)} 18:00:00",
			end_datetime=f"{add_days(MONDAY, 5)} 20:00:00",
		)

		schedule_event_digests(add_days(MONDAY, 1))  # not a Monday
		self.assertFalse(self.communications())
		schedule_event_digests(MONDAY)
		schedule_event_digests(MONDAY)

		rows = self.communications(trigger_type="Digest")
		self.assertEqual(len(rows), 1)
		year, week, _ = MONDAY.isocalendar()
		self.assertEqual(rows[0].dedupe_key, f"digest:{self.team}:{year}-W{week:02d}")
		self.assertIn("Week Talk", rows[0].message)
		self.assertIn(listed.event_title, rows[0].message)
		self.assertEqual(queued_recipients(rows[0].name), {self.fan_email, self.other_fan_email})

		self.settings(event_digest_frequency="Monthly")
		schedule_event_digests(FIRST_OF_MONTH)  # nothing in that month yet
		self.assertEqual(len(self.communications(trigger_type="Digest")), 1)
		in_month = add_days(FIRST_OF_MONTH, 20)
		BuzzEventFactory.create(team=self.team, start_date=in_month, end_date=in_month)
		schedule_event_digests(FIRST_OF_MONTH)
		keys = {row.dedupe_key for row in self.communications(trigger_type="Digest")}
		self.assertIn(f"digest:{self.team}:{FIRST_OF_MONTH:%Y-%m}", keys)
