import frappe

from buzz.api.proposals.services import accept_proposal, reject_proposal
from buzz.tests.base_test_cases import TeamPermissionTestCase
from buzz.tests.factories import SponsorshipEnquiryFactory, TalkProposalFactory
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
