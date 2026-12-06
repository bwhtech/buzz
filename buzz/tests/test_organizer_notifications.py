import frappe

from buzz.tests.base_test_cases import TeamPermissionTestCase
from buzz.tests.factories import (
	BuzzTeamMembershipFactory,
	EventBookingFactory,
	EventProposalFactory,
	SponsorshipEnquiryFactory,
	TalkProposalFactory,
	TicketCancellationRequestFactory,
	UserFactory,
)
from buzz.tests.utils import inbox, mute_outgoing_email, subjects_sent_to


class TestOrganizerNotifications(TeamPermissionTestCase):
	"""Alice owns team A; a Viewer on it must not hear about work they cannot act on."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.viewer = UserFactory.create_once("organizer-viewer@example.com").name
		BuzzTeamMembershipFactory.create(team=cls.team_a, user=cls.viewer, team_role="Viewer")
		cls.event_title = frappe.db.get_value("Buzz Event", cls.event_a, "title")

	def setUp(self):
		super().setUp()
		mute_outgoing_email(self)

	def assertTeamHears(self, subject: str):
		self.assertIn(("update", subject), inbox(self.alice))
		self.assertNotIn(("update", subject), inbox(self.viewer))

	def test_a_new_talk_proposal(self):
		TalkProposalFactory.create(event=self.event_a, title="Rust at the edge")
		self.assertTeamHears(f"New talk proposal for {self.event_title}: Rust at the edge")

	def test_a_new_event_proposal_reaches_system_managers(self):
		# Proposals come in through the public form, which inserts past permissions.
		proposal = EventProposalFactory.build(title="Founders' breakfast")
		with self.set_user(self.outsider):
			proposal.insert(ignore_permissions=True)
		self.assertIn(("update", "New event proposal: Founders' breakfast"), inbox("Administrator"))
		self.assertEqual(
			frappe.get_value("Notification Log", {"document_name": proposal.name}, "link"),
			frappe.utils.get_url(f"/app/event-proposal/{proposal.name}"),
		)

	def test_a_new_sponsorship_enquiry(self):
		SponsorshipEnquiryFactory.create(event=self.event_a, company_name="Acme Corp")
		self.assertTeamHears(f"Acme Corp enquired about sponsoring {self.event_title}")

	def test_a_new_cancellation_request(self):
		booking = EventBookingFactory.create(event=self.event_a).name
		TicketCancellationRequestFactory.create(booking=booking)
		self.assertTeamHears(f"Cancellation requested for booking {booking} of {self.event_title}")


class TestMembersHearAboutTheirAccess(TeamPermissionTestCase):
	def setUp(self):
		super().setUp()
		mute_outgoing_email(self)

	def test_a_member_hears_when_their_role_changes_and_when_they_are_removed(self):
		member = UserFactory.create_once("role-change-member@example.com").name
		membership = BuzzTeamMembershipFactory.create(team=self.team_a, user=member, team_role="Viewer")
		before = len(subjects_sent_to(member))

		membership.team_role = "Manager"
		membership.save()
		membership.enabled = 0  # How the dashboard removes a member.
		membership.save()

		self.assertEqual(
			subjects_sent_to(member)[before:],
			["Your role on Perm Team A is now Manager", "You were removed from Perm Team A"],
		)
