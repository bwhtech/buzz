import frappe
from frappe.utils import get_url

from buzz.api.comments import add_comment
from buzz.api.notifications import get_notifications, mark_all_as_read, mark_as_read
from buzz.subscriptions import Subscriptions, notify_users
from buzz.tests.base_test_cases import TeamPermissionTestCase
from buzz.tests.factories import (
	BuzzTeamMembershipFactory,
	CommunicationFactory,
	EventBookingFactory,
	TalkProposalFactory,
	UserFactory,
)
from buzz.tests.utils import mute_outgoing_email
from buzz.users import email_of

SPEAKER = "notifications-speaker@example.com"


class TestNotifications(TeamPermissionTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.manager = UserFactory.create_once("notifications-manager@example.com").name
		BuzzTeamMembershipFactory.create(team=cls.team_a, user=cls.manager, team_role="Manager")
		cls.event_title = frappe.db.get_value("Buzz Event", cls.event_a, "title")

	def setUp(self):
		super().setUp()
		mute_outgoing_email(self)
		self.first = self.proposal("Scaling Postgres")
		self.second = self.proposal("Offline-first apps")
		for proposal in (self.first, self.second):
			Subscriptions("Talk Proposal", proposal).subscribe(self.alice)
		# Each new proposal told Alice's team about itself; the tests start from an empty inbox.
		frappe.db.delete("Notification Log", {"for_user": self.alice})
		self.started = frappe.utils.now_datetime()

	def proposal(self, title: str) -> str:
		return TalkProposalFactory.create(
			event=self.event_a, title=title, speakers=[{"first_name": "Speaker", "email": SPEAKER}]
		).name

	def comment_as(self, user: str, proposal: str, content: str) -> None:
		with self.set_user(user):
			add_comment("Talk Proposal", proposal, content)

	def notifications_as(self, user: str) -> list:
		proposals = (self.first, self.second)
		with self.set_user(user):
			return [entry for entry in get_notifications() if entry.reference_name in proposals]

	def test_lists_notes_and_replies_newest_first_with_their_talk(self):
		self.comment_as(self.manager, self.first, "<p>Push for the <b>main hall</b></p>")
		CommunicationFactory.create(
			reference_name=self.second,
			sender=SPEAKER,
			sender_full_name="Meera Krishnan",
			content="<p>Slides attached</p>",
		)

		reply, note = self.notifications_as(self.alice)

		self.assertEqual(
			(reply.kind, reply.actor, reply.snippet, reply.title),
			("reply", "Meera Krishnan", "Slides attached", "Offline-first apps"),
		)
		self.assertEqual(
			(note.kind, note.snippet, note.title), ("comment", "Push for the main hall", "Scaling Postgres")
		)
		self.assertFalse(note.read)

	def test_marks_one_or_all_as_read_for_the_session_user_only(self):
		self.comment_as(self.manager, self.first, "<p>One</p>")
		self.comment_as(self.manager, self.second, "<p>Two</p>")
		Subscriptions("Talk Proposal", self.first).subscribe(self.bob)
		self.comment_as(self.manager, self.first, "<p>Three</p>")

		with self.set_user(self.alice):
			mark_as_read(self.notifications_as(self.alice)[-1].name)
		self.assertEqual([entry.read for entry in self.notifications_as(self.alice)], [False, False, True])

		with self.set_user(self.alice):
			mark_all_as_read()
		self.assertTrue(all(entry.read for entry in self.notifications_as(self.alice)))
		self.assertEqual([entry.read for entry in self.notifications_as(self.bob)], [False])

	def test_lists_a_note_on_a_booking(self):
		booking = EventBookingFactory.create(event=self.event_a).name
		Subscriptions("Event Booking", booking).subscribe(self.alice)
		with self.set_user(self.manager):
			add_comment("Event Booking", booking, "<p>Paid at the door</p>")

		with self.set_user(self.alice):
			(note,) = [entry for entry in get_notifications() if entry.reference_name == booking]
		self.assertEqual((note.kind, note.title), ("comment", f"Booking {booking} · {self.event_title}"))

	def test_lists_an_update_with_its_subject(self):
		notify_users(
			"talk_proposal",
			[self.alice],
			"New talk proposal: Scaling Postgres",
			"Talk Proposal",
			self.first,
			"/b/manage",
		)

		(update,) = [entry for entry in self.notifications_as(self.alice) if entry.kind == "update"]
		self.assertEqual(
			(update.snippet, update.title, update.event_title, update.link),
			(
				"New talk proposal: Scaling Postgres",
				"Scaling Postgres",
				self.event_title,
				get_url("/b/manage"),
			),
		)

	def test_a_mention_shows_as_a_mention_and_is_emailed_once(self):
		mention = f'<span class="mention" data-type="mention" data-id="{self.alice}">@alice</span>'
		Subscriptions("Talk Proposal", self.first).unsubscribe(self.alice)
		self.comment_as(self.manager, self.first, f"<p>{mention} can you chair this?</p>")

		(entry,) = self.notifications_as(self.alice)
		self.assertEqual((entry.kind, entry.title), ("mention", "Scaling Postgres"))
		self.assertIn("can you chair this?", entry.snippet)
		emails = frappe.get_all(
			"Email Queue Recipient",
			filters={"recipient": email_of(self.alice), "creation": (">=", self.started)},
		)
		self.assertEqual(len(emails), 1)

	def test_an_update_is_emailed_unless_the_user_turned_updates_off(self):
		def emails_after_an_update() -> int:
			notify_users("refund_update", [self.alice], "Refund failed", "Talk Proposal", self.first)
			return frappe.db.count(
				"Email Queue Recipient", {"recipient": email_of(self.alice), "creation": (">=", self.started)}
			)

		self.assertEqual(emails_after_an_update(), 1)

		settings = frappe.get_doc("Notification Settings", self.alice)
		settings.set(
			"email_notification_types",
			[row for row in settings.email_notification_types if row.notification_type != "Buzz Update"],
		)
		settings.save(ignore_permissions=True)
		self.assertEqual(emails_after_an_update(), 1)

	def test_titles_updates_on_events_bookings_talks_and_deleted_records(self):
		booking = EventBookingFactory.create(event=self.event_a).name
		# Frappe deletes a record's own logs with it; one about a record already gone remains.
		gone = "deleted-talk-proposal"
		records = (
			("Buzz Event", str(self.event_a)),
			("Event Booking", booking),
			("Talk Proposal", self.first),
			("Talk Proposal", gone),
		)
		for doctype, name in records:
			notify_users("refund_update", [self.alice], f"Update on {name}", doctype, name)

		with self.set_user(self.alice):
			titles = {
				entry.reference_name: (entry.title, entry.event_title)
				for entry in get_notifications()
				if entry.snippet and entry.snippet.startswith("Update on ")
			}
		self.assertEqual(
			titles,
			{
				str(self.event_a): (self.event_title, self.event_title),
				booking: (f"Booking {booking} · {self.event_title}", self.event_title),
				self.first: ("Scaling Postgres", self.event_title),
				gone: (None, None),
			},
		)

	def test_an_update_sent_as_administrator_still_reaches_administrator(self):
		with self.set_user("Administrator"):
			notify_users("refund_update", ["Administrator"], "Refund failed", "Talk Proposal", self.first)
		log = {"for_user": "Administrator", "subject": "Refund failed", "document_name": self.first}
		self.assertIsNone(frappe.db.get_value("Notification Log", log, "from_user"))
		self.assertTrue(frappe.db.exists("Notification Log", log))
