from types import SimpleNamespace
from urllib.parse import urlsplit

import frappe
from bs4 import BeautifulSoup
from frappe.email.doctype.email_queue.email_queue import SendMailContext

from buzz.api.comments import add_comment
from buzz.api.email_log import get_announcement_emails, get_person_emails, track_open
from buzz.api.events.exceptions import CannotManageEvent
from buzz.api.exceptions import ResourceNotFound
from buzz.api.followers.exceptions import CannotViewFollowers
from buzz.events.doctype.buzz_email_log.test_buzz_email_log import DOCTYPE, EmailLogTestCase
from buzz.tests.factories import (
	BuzzEventCollaboratorFactory,
	BuzzEventFactory,
	CommunityCommunicationFactory,
	EventTicketFactory,
	TalkProposalFactory,
	UserFactory,
)
from buzz.tests.utils import html_part


class TestAnnouncementEmails(EmailLogTestCase):
	def test_team_reads_totals_and_searches_recipients(self):
		sent = self.announce("one@example.com", "two@example.com")
		with self.set_user(self.owner):
			everyone = get_announcement_emails("Event Communication", sent.name)
			found = get_announcement_emails("Event Communication", sent.name, search="two", status="Queued")
			second_page = get_announcement_emails("Event Communication", sent.name, page=2, page_length=1)

		self.assertEqual((everyone.stats.total, len(everyone.emails)), (2, 2))
		self.assertEqual(everyone.emails[0].subject, "Doors open at 9")
		self.assertEqual([row.recipient for row in found.emails], ["two@example.com"])
		self.assertEqual([row.recipient for row in second_page.emails], ["two@example.com"])

	def test_refuses_other_teams_and_other_records(self):
		sent = self.announce("one@example.com")
		community = CommunityCommunicationFactory.create(team=self.team, status="Cancelled")
		stranger = UserFactory.create_once("email-log-stranger@example.com").name
		with self.set_user(stranger):
			with self.assertRaises(CannotManageEvent):
				get_announcement_emails("Event Communication", sent.name)
			with self.assertRaises(CannotViewFollowers):
				get_announcement_emails("Community Communication", community.name)
		with self.set_user(self.owner), self.assertRaises(ResourceNotFound):
			get_announcement_emails("User", self.owner)


class TestPersonEmails(EmailLogTestCase):
	def test_joins_ticket_and_announcement_emails_of_this_event_only(self):
		ticket = self.issue_ticket("one@example.com")
		send_all = self.announce()
		other_event = BuzzEventFactory.create(team=self.team)
		EventTicketFactory.create("submitted", event=other_event.name, attendee_email="one@example.com")
		ticket.reload().cancel()
		with self.set_user(self.owner):
			rows = get_person_emails("Event Ticket", ticket.name)

		self.assertEqual({row.recipient for row in rows}, {"one@example.com"})
		self.assertIn((send_all.name, "Doors open at 9"), {(row.reference_name, row.subject) for row in rows})
		self.assertIn("Your ticket to Log Summit is cancelled.", {row.subject for row in rows})
		self.assertLessEqual({row.reference_name for row in rows}, {ticket.name, send_all.name})

	def test_collaborator_on_guests_sees_no_proposal_emails(self):
		ticket = self.issue_ticket("both@example.com")
		proposal = TalkProposalFactory.create(
			event=self.event, speakers=[{"first_name": "Bo", "email": "both@example.com"}]
		)
		for doc in (ticket, proposal):
			frappe.sendmail(
				recipients=["both@example.com"],
				subject=doc.doctype,
				message="Hi",
				reference_doctype=doc.doctype,
				reference_name=doc.name,
			)
		helper = UserFactory.create_once("email-log-helper@example.com").name
		BuzzEventCollaboratorFactory.create(
			event=self.event,
			user=helper,
			email="email-log-helper@example.com",
			status="Accepted",
			guests_access="View",
		)
		with self.set_user(helper):
			rows = get_person_emails("Event Ticket", ticket.name)
			with self.assertRaises(CannotManageEvent):
				get_person_emails("Talk Proposal", proposal.name)

		self.assertEqual({row.reference_doctype for row in rows}, {"Event Ticket"})


class TestTrackOpen(EmailLogTestCase):
	def send(self, *recipients: str, doctype: str = "Event Ticket", name: str | None = None) -> str:
		return frappe.sendmail(
			recipients=list(recipients),
			template="message",
			args={"title": "Hi", "message": "<p>Hi</p>", "event_doc": None},
			raw_html=True,
			subject="Hi",
			reference_doctype=doctype,
			reference_name=name or self.ticket,
		).name

	def setUp(self):
		super().setUp()
		self.ticket = self.issue_ticket("one@example.com").name

	def pixel_query(self, queue: str, recipient: str) -> str | None:
		raw = SendMailContext(frappe.get_doc("Email Queue", queue)).build_message(recipient)
		self.assertNotIn("track_open", BeautifulSoup(html_part(raw.decode()), "html.parser").get_text())
		for image in BeautifulSoup(html_part(raw.decode()), "html.parser").find_all("img"):
			if "track_open" in image["src"]:
				return urlsplit(image["src"]).query

	def open(self, query: str) -> frappe._dict:
		self.addCleanup(setattr, frappe.local, "request", getattr(frappe.local, "request", None))
		self.addCleanup(frappe.local.flags.pop, "signed_query_string", None)
		frappe.local.request = SimpleNamespace(
			method="GET", form=None, data=None, query_string=query.encode()
		)
		with self.set_user("Guest"):
			track_open()
		return frappe.local.response

	def opened(self, queue: str) -> set[str]:
		filters = {"email_queue": queue, "opened_at": ["is", "set"]}
		return set(frappe.get_all(DOCTYPE, filters=filters, pluck="recipient"))

	def test_marks_only_the_email_and_person_that_opened(self):
		first, second = self.send("a+b@example.com", "c@example.com"), self.send("a+b@example.com")
		response = self.open(self.pixel_query(first, "a+b@example.com"))

		self.assertEqual(response.type, "binary")
		self.assertEqual(self.opened(first), {"a+b@example.com"})
		self.assertEqual(self.opened(second), set())

	def test_open_marks_its_communication_as_read(self):
		with self.set_user(self.owner):
			communication = add_comment("Event Ticket", self.ticket, "<p>Hi</p>", email_recipients=True)
		queue = frappe.db.get_value("Email Queue", {"communication": communication})
		self.open(self.pixel_query(queue, "one@example.com"))

		self.assertTrue(frappe.db.get_value("Communication", communication, "read_by_recipient"))

	def test_keeps_the_first_open(self):
		queue = self.send("one@example.com")
		query = self.pixel_query(queue, "one@example.com")
		self.open(query)
		frappe.db.set_value(DOCTYPE, {"email_queue": queue}, "opened_at", "2026-01-01 10:00:00")
		self.open(query)

		self.assertEqual(
			str(frappe.db.get_value(DOCTYPE, {"email_queue": queue}, "opened_at")), "2026-01-01 10:00:00"
		)

	def test_broken_links_get_the_image_and_change_nothing(self):
		queue = self.send("one@example.com", "two@example.com")
		query = self.pixel_query(queue, "one@example.com")
		for broken in (query.replace("one%40", "two%40"), f"queue={queue}", ""):
			response = self.open(broken)
			self.assertEqual((response.type, response.http_status_code), ("binary", None))

		self.assertEqual(self.opened(queue), set())

	def test_emails_that_are_not_logged_are_not_tracked(self):
		queue = self.send("new@example.com", doctype="Buzz Team", name=self.team)

		self.assertIsNone(self.pixel_query(queue, "new@example.com"))
