from unittest.mock import patch

import frappe
from frappe.email.doctype.email_queue.email_queue import EmailQueue
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime

from buzz.api.communications import send_communication
from buzz.api.communications.services import email_unsubscribe
from buzz.api.tickets.emails import send_ticket_transfer_emails
from buzz.email_log import email_stats, keep_scheduled_emails, sync_statuses
from buzz.events.doctype.buzz_email_log.buzz_email_log import BuzzEmailLog
from buzz.tasks import email_ticket_holders
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	CommentFactory,
	CommunityCommunicationFactory,
	EmailAccountFactory,
	EventTicketFactory,
	TalkProposalFactory,
	UserFactory,
)
from buzz.tests.utils import mute_outgoing_email

DOCTYPE = "Buzz Email Log"
FIELDS = ["name", "recipient", "subject", "event", "status", "error", "opened_at", "email_queue"]


class EmailLogTestCase(IntegrationTestCase):
	def setUp(self):
		mute_outgoing_email(self)
		self.owner = UserFactory.create_once("email-log-owner@example.com").name
		self.team = BuzzTeamFactory.create_owned_by(self.owner, "community").name
		self.event = str(BuzzEventFactory.create(team=self.team, title="Log Summit").name)

	def issue_ticket(self, email: str):
		return EventTicketFactory.create("submitted", event=self.event, attendee_email=email)

	def announce(self, *emails: str):
		for email in emails:
			self.issue_ticket(email)
		return send_communication(self.event, "Guests", "<p>Hi</p>", subject="Doors open at 9")

	def logs(self, name: str, doctype: str = "Event Communication") -> dict[str, frappe._dict]:
		filters = {"reference_doctype": doctype, "reference_name": str(name)}
		return {row.recipient: row for row in frappe.get_all(DOCTYPE, filters=filters, fields=FIELDS)}


class TestLogging(EmailLogTestCase):
	def test_announcement_logs_each_recipient_without_its_subject(self):
		logs = self.logs(self.announce("one@example.com", "Two@Example.com").name)

		self.assertEqual(set(logs), {"one@example.com", "two@example.com"})
		row = logs["two@example.com"]
		self.assertEqual((row.status, row.subject, str(row.event)), ("Queued", None, self.event))

	def test_one_to_one_email_keeps_its_subject_and_a_bare_address(self):
		ticket = self.issue_ticket("ann@example.com").name
		frappe.db.delete(DOCTYPE, {"reference_name": ticket})
		frappe.sendmail(
			recipients=["Ann Lee <Ann@Example.com>"],
			subject="Dein Tickét für den Gipfel",
			message="Hi",
			reference_doctype="Event Ticket",
			reference_name=ticket,
		)

		logs = self.logs(ticket, "Event Ticket")
		self.assertEqual(logs["ann@example.com"].subject, "Dein Tickét für den Gipfel")

	def test_leaves_out_emails_not_about_a_guest(self):
		before = frappe.db.count(DOCTYPE)
		frappe.sendmail(recipients=["code@example.com"], subject="Your code", message="1234")
		frappe.sendmail(
			recipients=["new@example.com"],
			subject="Join us",
			message="Hi",
			reference_doctype="Buzz Team",
			reference_name=self.team,
		)

		self.assertEqual(frappe.db.count(DOCTYPE), before)

	def test_leaves_out_the_archive_address_copied_on_every_email(self):
		frappe.flags.mute_emails = False
		EmailAccountFactory.create(default_outgoing=1, always_bcc="Archive@example.com")
		sent = self.announce("one@example.com")

		self.assertEqual(set(self.logs(sent.name)), {"one@example.com"})

	def test_leaves_out_a_mention_in_a_team_note(self):
		proposal = TalkProposalFactory.create(event=self.event)
		mention = f'<span class="mention" data-id="{self.owner}">@owner</span>'
		CommentFactory.create(reference_name=proposal.name, content=f"<p>{mention} see this</p>")

		filters = {"reference_doctype": proposal.doctype, "reference_name": proposal.name}
		self.assertTrue(frappe.db.exists("Email Queue", filters))
		self.assertFalse(self.logs(proposal.name, proposal.doctype))

	def test_community_announcement_does_not_name_the_event(self):
		doc = CommunityCommunicationFactory.create(team=self.team, event=self.event, status="Cancelled")
		frappe.sendmail(
			recipients=["fan@example.com"],
			subject="New event",
			message="Hi",
			reference_doctype=doc.doctype,
			reference_name=doc.name,
		)

		self.assertIsNone(self.logs(doc.name, doc.doctype)["fan@example.com"].event)

	def test_transferred_ticket_logs_both_holders(self):
		ticket = self.issue_ticket("old@example.com").name
		send_ticket_transfer_emails(ticket, "Old", "old@example.com", "New", "new@example.com")

		self.assertLessEqual({"old@example.com", "new@example.com"}, set(self.logs(ticket, "Event Ticket")))

	def test_essential_alert_reaches_and_logs_an_unsubscribed_guest(self):
		self.issue_ticket("opted-out@example.com")
		email_unsubscribe(self.event, "opted-out@example.com")
		email_ticket_holders(self.event, "{0} has moved", "<p>{0} has moved</p>", essential=True)

		row = self.logs(self.event, "Buzz Event")["opted-out@example.com"]
		self.assertEqual((row.subject, str(row.event)), ("Log Summit has moved", self.event))

	def test_email_is_still_queued_when_logging_fails(self):
		with patch("buzz.email_log.insert_logs", side_effect=ValueError("no table")):
			sent = self.announce("one@example.com")

		self.assertFalse(self.logs(sent.name))
		self.assertTrue(frappe.db.exists("Email Queue", {"reference_name": sent.name}))

	def test_logged_record_can_be_deleted(self):
		proposal = TalkProposalFactory.create(event=self.event)
		frappe.sendmail(
			recipients=["speaker@example.com"],
			subject="Your talk",
			message="Hi",
			reference_doctype=proposal.doctype,
			reference_name=proposal.name,
		)
		frappe.delete_doc(proposal.doctype, proposal.name)

		self.assertTrue(self.logs(proposal.name, proposal.doctype))


class TestSyncStatuses(EmailLogTestCase):
	def setUp(self):
		super().setUp()
		self.sent = self.announce("one@example.com")

	def row(self) -> frappe._dict:
		return self.logs(self.sent.name)["one@example.com"]

	def set_queue(self, status: str, recipient_status: str = "Not Sent", error: str | None = None):
		queue = self.row().email_queue
		frappe.db.set_value("Email Queue", queue, {"status": status, "error": error})
		frappe.db.set_value("Email Queue Recipient", {"parent": queue}, "status", recipient_status)
		sync_statuses()

	def test_failed_email_becomes_sent_once_a_retry_works(self):
		self.set_queue("Error", error="Traceback:\n  File x\nSMTPDataError: 550 no such user\n")
		self.assertEqual((self.row().status, self.row().error), ("Failed", "SMTPDataError: 550 no such user"))

		self.set_queue("Sent", "Sent")
		self.assertEqual((self.row().status, self.row().error), ("Sent", None))

	def test_waiting_and_already_delivered_emails_are_left_alone(self):
		self.set_queue("Not Sent")
		self.assertEqual(self.row().status, "Queued")

		frappe.db.set_value(DOCTYPE, self.row().name, "status", "Delivered")
		self.set_queue("Sent", "Sent")
		self.assertEqual(self.row().status, "Delivered")

	def test_cancelled_email_is_a_failure(self):
		self.set_queue("Cancelled")

		self.assertEqual(self.row().status, "Failed")

	def test_email_deleted_from_the_queue_unsent_is_a_failure(self):
		frappe.db.delete("Email Queue", {"name": self.row().email_queue})
		sync_statuses()

		self.assertEqual(self.row().status, "Failed")


class TestCleanup(EmailLogTestCase):
	def test_deletes_rows_after_90_days_and_keeps_the_totals(self):
		sent = self.announce("old@example.com", "new@example.com")
		logs = self.logs(sent.name)
		old, new = logs["old@example.com"].name, logs["new@example.com"].name
		frappe.db.set_value(DOCTYPE, old, {"status": "Bounced", "creation": add_days(now_datetime(), -91)})
		frappe.db.set_value(
			DOCTYPE,
			new,
			{"status": "Sent", "opened_at": now_datetime(), "creation": add_days(now_datetime(), -89)},
		)
		before = email_stats("Event Communication", sent.name)
		self.assertEqual(
			before,
			{
				"total": 2,
				"queued": 0,
				"sent": 2,
				"delivered": 0,
				"opened": 1,
				"bounced": 1,
				"spam": 0,
				"failed": 0,
			},
		)

		BuzzEmailLog.clear_old_logs()
		self.assertEqual(set(self.logs(sent.name)), {"new@example.com"})
		self.assertEqual(email_stats("Event Communication", sent.name), before)

		BuzzEmailLog.clear_old_logs(days=0)
		self.assertFalse(self.logs(sent.name))
		self.assertEqual(email_stats("Event Communication", sent.name), before)

	def test_email_scheduled_months_ahead_outlives_the_cleanups(self):
		self.issue_ticket("one@example.com")
		sent = send_communication(
			self.event, "Guests", "<p>Soon</p>", scheduled_at=add_days(now_datetime(), 120)
		)
		queue = self.logs(sent.name)["one@example.com"].email_queue
		long_ago = add_days(now_datetime(), -100)
		frappe.db.set_value("Email Queue", queue, "creation", long_ago)
		frappe.db.set_value("Email Queue Recipient", {"parent": queue}, "creation", long_ago)
		frappe.db.set_value(DOCTYPE, {"email_queue": queue}, "creation", long_ago)

		keep_scheduled_emails()
		EmailQueue.clear_old_logs(days=30)
		BuzzEmailLog.clear_old_logs()

		self.assertEqual(len(frappe.get_doc("Email Queue", queue).recipients), 1)
		self.assertEqual(self.logs(sent.name)["one@example.com"].status, "Queued")
