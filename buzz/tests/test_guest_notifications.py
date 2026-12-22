import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from buzz.api.proposals.services import accept_proposal, reject_proposal
from buzz.tasks import email_ticket_holders, send_event_reminders, send_feedback_requests
from buzz.tests.base_test_cases import TeamPermissionTestCase
from buzz.tests.factories import (
	BuzzEventFactory,
	EventTicketFactory,
	SponsorshipEnquiryFactory,
	TalkProposalFactory,
)
from buzz.tests.utils import mute_outgoing_email, subjects_sent_to


class TestSpeakersAndSponsorsHearBack(TeamPermissionTestCase):
	def setUp(self):
		super().setUp()
		mute_outgoing_email(self)
		self.title = frappe.db.get_value("Buzz Event", self.event_a, "title")

	def proposal(self, speaker: str) -> str:
		return TalkProposalFactory.create(
			event=self.event_a, title="Rust at the edge", speakers=[{"first_name": "Sam", "email": speaker}]
		).name

	def test_speakers_hear_their_talk_was_accepted(self):
		proposal = self.proposal("accepted-speaker@example.com")
		with self.set_user(self.alice):
			accept_proposal(proposal)
		self.assertIn(
			f"Your talk Rust at the edge was accepted for {self.title}",
			subjects_sent_to("accepted-speaker@example.com"),
		)

	def test_speakers_hear_their_talk_was_not_accepted(self):
		proposal = self.proposal("rejected-speaker@example.com")
		with self.set_user(self.alice):
			reject_proposal(proposal)
		self.assertEqual(
			subjects_sent_to("rejected-speaker@example.com"),
			[f"Update on your talk Rust at the edge for {self.title}"],
		)

	def test_a_sponsor_hears_their_enquiry_was_cancelled(self):
		enquiry = SponsorshipEnquiryFactory.create(
			event=self.event_a, company_name="Acme", contact_email="cancelled-sponsor@example.com"
		)
		enquiry.status = "Cancelled"
		enquiry.save()
		self.assertIn(
			f"Update on your sponsorship enquiry for {self.title}",
			subjects_sent_to("cancelled-sponsor@example.com"),
		)


class TestTicketHoldersHearAboutTheirEvent(IntegrationTestCase):
	def setUp(self):
		self.enterContext(self.set_user("Administrator"))
		mute_outgoing_email(self)

	def event_with_guest(self, start_date: str, guest: str, **overrides):
		event = BuzzEventFactory.create(start_date=start_date, end_date=start_date, **overrides)
		EventTicketFactory.create("submitted", event=event.name, attendee_email=guest)
		EventTicketFactory.create("submitted", event=event.name, attendee_email=guest)
		return event

	def test_a_reminder_the_day_before_reaches_each_guest_once(self):
		event = self.event_with_guest(add_days(today(), 1), "reminded-guest@example.com")
		later = self.event_with_guest(add_days(today(), 3), "not-yet-reminded@example.com")

		send_event_reminders()

		self.assertEqual(
			subjects_sent_to("reminded-guest@example.com").count(f"Reminder: {event.title} is tomorrow"), 1
		)
		self.assertNotIn(
			f"Reminder: {later.title} is tomorrow", subjects_sent_to("not-yet-reminded@example.com")
		)

	def test_a_feedback_request_the_day_after_only_while_the_form_is_open(self):
		event = self.event_with_guest(add_days(today(), -1), "feedback-guest@example.com")
		closed = self.event_with_guest(add_days(today(), -1), "closed-feedback-guest@example.com")
		for e, publish in ((event, 1), (closed, 0)):
			form = frappe.get_doc("Buzz Form", {"event": e.name, "form_doctype": "Event Feedback"})
			form.set_closed(not publish)

		send_feedback_requests()

		self.assertIn(f"How was {event.title}?", subjects_sent_to("feedback-guest@example.com"))
		self.assertNotIn(f"How was {closed.title}?", subjects_sent_to("closed-feedback-guest@example.com"))

	def test_guests_hear_when_the_date_moves_but_not_when_the_description_changes(self):
		event = self.event_with_guest(add_days(today(), 10), "moved-guest@example.com")
		event.reload()

		event.short_description = "Now with snacks"
		event.save()
		self.assertNotIn(f"{event.title} has changed", subjects_sent_to("moved-guest@example.com"))

		event.start_date = event.end_date = add_days(today(), 12)
		event.save()
		self.assertIn(f"{event.title} has changed", subjects_sent_to("moved-guest@example.com"))

	def test_no_feedback_request_for_an_unpublished_event(self):
		event = self.event_with_guest(add_days(today(), -1), "hidden-feedback-guest@example.com")
		form = frappe.get_doc("Buzz Form", {"event": event.name, "form_doctype": "Event Feedback"})
		form.set_closed(False)
		frappe.db.set_value("Buzz Event", event.name, "is_published", 0)

		send_feedback_requests()

		self.assertNotIn(f"How was {event.title}?", subjects_sent_to("hidden-feedback-guest@example.com"))

	def test_no_change_email_from_a_patch_or_for_an_unpublished_event(self):
		event = self.event_with_guest(add_days(today(), 10), "patched-guest@example.com")
		hidden = self.event_with_guest(add_days(today(), 10), "hidden-guest@example.com", is_published=0)

		frappe.flags.in_patch = True
		try:
			self.move(event)
		finally:
			frappe.flags.in_patch = False
		self.move(hidden)

		self.assertNotIn(f"{event.title} has changed", subjects_sent_to("patched-guest@example.com"))
		self.assertNotIn(f"{hidden.title} has changed", subjects_sent_to("hidden-guest@example.com"))

	def move(self, event) -> None:
		event.reload()
		event.start_date = event.end_date = add_days(today(), 12)
		event.save()

	def test_each_guest_gets_an_individual_queued_email_once(self):
		event = self.event_with_guest(add_days(today(), 5), "first-guest@example.com")
		EventTicketFactory.create("submitted", event=event.name, attendee_email="first-guest@example.com")
		EventTicketFactory.create("submitted", event=event.name, attendee_email="second-guest@example.com")

		email_ticket_holders(event.name, "News about {0}", "Something changed at {0}.")

		filters = {"reference_doctype": "Buzz Event", "reference_name": str(event.name)}
		queued = frappe.get_all("Email Queue", filters=filters, pluck="name")
		self.assertEqual(len(queued), 2)
		recipients = frappe.get_all(
			"Email Queue Recipient", filters={"parent": ["in", queued]}, pluck="recipient"
		)
		self.assertCountEqual(recipients, ["first-guest@example.com", "second-guest@example.com"])
