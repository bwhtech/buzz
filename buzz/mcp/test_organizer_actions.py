from unittest.mock import patch

import frappe

from buzz.api.proposals.exceptions import ProposalAlreadyAccepted
from buzz.tests.factories import BuzzEventCollaboratorFactory, TalkProposalFactory
from buzz.tests.mcp_test_case import REFUSED_ERRORS, McpToolTestCase


class TestRegistrationRequestTools(McpToolTestCase):
	def requests(self, request_type: str = "Approval", **arguments) -> dict:
		return self.call(
			self.alice,
			"list_registration_requests",
			event=str(self.event_a),
			request_type=request_type,
			**arguments,
		)

	def test_list_leaves_out_emails_and_pages(self):
		# Rollback is per class, so earlier tests' requests are on the list too.
		first = self.request(buyer_email="buyer@example.com")
		self.request()
		waiting = self.request("Waitlist")
		rows = {row["name"]: row for row in self.requests(limit=50)["requests"]}
		self.assertNotIn("buyer_email", rows[first])
		self.assertNotIn("email", rows[first]["attendees"][0])
		self.assertNotIn(waiting, rows)
		self.assertIn(waiting, [row["name"] for row in self.requests("Waitlist")["requests"]])
		total = self.requests(limit=1)["total"]
		self.assertTrue(self.requests(limit=1)["has_next_page"])
		self.assertFalse(self.requests(start=total - 1, limit=1)["has_next_page"])

	def test_approve_free_request_issues_ticket(self):
		booking = self.request()
		result = self.call(self.alice, "approve_registration_request", booking=booking)
		self.assertEqual(result, {"booking": booking, "status": "Confirmed"})
		self.assertEqual(frappe.db.count("Event Ticket", {"booking": booking, "docstatus": 1}), 1)

	def test_approve_waitlist_request(self):
		booking = self.request("Waitlist")
		result = self.call(self.alice, "approve_registration_request", booking=booking)
		self.assertEqual(result["status"], "Confirmed")

	def test_decline_request_with_message(self):
		booking = self.request()
		result = self.call(
			self.alice, "decline_registration_request", booking=booking, message="Venue is full"
		)
		self.assertEqual(result, {"booking": booking, "status": "Rejected"})

	def test_guests_editor_approves(self):
		editor = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, guests_access="Edit")
		booking = self.request()
		result = self.call(editor.user, "approve_registration_request", booking=booking)
		self.assertEqual(result["status"], "Confirmed")


class TestProposalTools(McpToolTestCase):
	def proposal(self, speaker_email: str = "speaker@example.com") -> str:
		speakers = [{"first_name": "Speaker", "email": speaker_email}]
		return TalkProposalFactory.create(event=self.event_a, speakers=speakers).name

	def test_accept_creates_talk(self):
		proposal = self.proposal()
		result = self.call(self.alice, "accept_proposal", proposal=proposal)["result"]
		self.assertEqual(result["status"], "Accepted")
		self.assertEqual(str(frappe.db.get_value("Event Talk", {"proposal": proposal})), result["talk"])

	def test_reject(self):
		proposal = self.proposal()
		result = self.call(self.alice, "reject_proposal", proposal=proposal)
		self.assertEqual(result, {"proposal": proposal, "status": "Rejected"})
		self.assertEqual(self.call(self.alice, "reject_proposal", proposal=proposal)["status"], "Rejected")

	def test_accepted_proposal_cannot_be_rejected(self):
		proposal = self.proposal()
		self.call(self.alice, "accept_proposal", proposal=proposal)
		with self.assertRaises(ProposalAlreadyAccepted):
			self.call(self.alice, "reject_proposal", proposal=proposal)

	def test_speaker_cannot_reject_own_proposal(self):
		proposal = self.proposal(self.booker)
		with self.assertRaises(REFUSED_ERRORS):
			self.call(self.booker, "reject_proposal", proposal=proposal)
		self.assertNotEqual(frappe.db.get_value("Talk Proposal", proposal, "status"), "Rejected")

	def test_talks_editor_accepts_and_rejects(self):
		editor = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, talks_access="Edit").user
		self.assertEqual(
			self.call(editor, "accept_proposal", proposal=self.proposal())["result"]["status"], "Accepted"
		)
		self.assertEqual(self.call(editor, "reject_proposal", proposal=self.proposal())["status"], "Rejected")


class TestAnnouncementTools(McpToolTestCase):
	def setUp(self):
		super().setUp()
		self.enterContext(patch("frappe.sendmail"))  # CI has no outgoing Email Account.

	def announce(self, user: str, **arguments) -> dict:
		return self.call(
			user,
			"send_event_announcement",
			event=str(self.event_a),
			audience="Guests",
			subject="Hello",
			message="Doors open at 9",
			**arguments,
		)["result"]

	def communications(self) -> int:
		return frappe.db.count("Event Communication", {"event": self.event_a, "subject": "Hello"})

	def test_count_recipients(self):
		count = self.call(
			self.alice, "count_announcement_recipients", event=str(self.event_a), audience="Guests"
		)
		self.assertEqual(count, {"count": 1})

	def test_changed_count_is_refused(self):
		before = self.communications()
		with self.assertRaisesRegex(frappe.ValidationError, "expected 5, but 1 recipients"):
			self.announce(self.alice, expected_recipient_count=5)
		self.assertEqual(self.communications(), before)

	def test_send_now_and_scheduled(self):
		before = self.communications()
		sent = self.announce(self.alice, expected_recipient_count=1)
		self.assertEqual((sent["recipient_count"], sent["scheduled_at"]), (1, None))
		later = self.announce(self.alice, expected_recipient_count=1, scheduled_at="2030-01-01 09:00:00")
		self.assertEqual(str(later["scheduled_at"]), "2030-01-01 09:00:00")
		self.assertEqual(self.communications(), before + 2)

	def test_only_communications_editors_send(self):
		sender = BuzzEventCollaboratorFactory.create(
			"accepted", event=self.event_a, communications_access="Edit"
		).user
		self.assertEqual(self.announce(sender, expected_recipient_count=1)["recipient_count"], 1)
		talks_editor = BuzzEventCollaboratorFactory.create(
			"accepted", event=self.event_a, talks_access="Edit"
		).user
		with self.assertRaises(REFUSED_ERRORS):
			self.announce(talks_editor, expected_recipient_count=1)
