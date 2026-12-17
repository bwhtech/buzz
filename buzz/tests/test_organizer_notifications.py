import frappe
from frappe.tests import IntegrationTestCase

from buzz.api.booking.test_requests import RequestTestCase
from buzz.api.events import add_team_co_host
from buzz.permissions import EDIT, VIEW, event_users
from buzz.tests.base_test_cases import TeamPermissionTestCase
from buzz.tests.factories import (
	BuzzEventCollaboratorFactory,
	BuzzEventFactory,
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	EventBookingFactory,
	EventBookingRefundFactory,
	EventProposalFactory,
	OfflinePaymentMethodFactory,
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
			frappe.utils.get_url("/b/manage"),
		)

	def test_a_new_sponsorship_enquiry(self):
		SponsorshipEnquiryFactory.create(event=self.event_a, company_name="Acme Corp")
		self.assertTeamHears(f"Acme Corp enquired about sponsoring {self.event_title}")

	def test_a_new_cancellation_request(self):
		booking = EventBookingFactory.create(event=self.event_a).name
		TicketCancellationRequestFactory.create(booking=booking)
		self.assertTeamHears(f"Cancellation requested for {self.event_title}: booking {booking}")


class TestMembersHearAboutTheirAccess(TeamPermissionTestCase):
	def setUp(self):
		super().setUp()
		mute_outgoing_email(self)

	def test_a_member_hears_when_their_role_changes_and_when_they_are_removed(self):
		email = "role-change-member@example.com"
		member = UserFactory.create_once(email).name
		membership = BuzzTeamMembershipFactory.create(team=self.team_a, user=member, team_role="Viewer")
		before = len(subjects_sent_to(email))

		membership.team_role = "Manager"
		membership.save()
		membership.enabled = 0  # How the dashboard removes a member.
		membership.save()

		self.assertEqual(
			subjects_sent_to(email)[before:],
			["Your role on Perm Team A is now Manager", "You were removed from Perm Team A"],
		)


# Accepted collaborators on every delegated event, by label: what each one holds.
COLLABORATORS = {
	"talks-edit": {"talks_access": "Edit"},
	"talks-view": {"talks_access": "View"},
	"sponsors": {"sponsors_access": "Edit"},
	"payments": {"payments_access": "Edit"},
	"guests": {"guests_access": "Edit"},
}
# Collaborators who would hold talks, but whose row is not accepted.
UNACCEPTED_COLLABORATORS = {"pending": "Pending", "revoked": "Revoked"}


def delegate(label: str) -> str:
	return UserFactory.create_once(f"delegate-{label}@example.com").name


class DelegatesTestMixin:
	"""Collaborators and co-host teams around an event.

	`co_host` holds Edit on talks, guests and payments. `sponsor_host` holds View on talks and
	Edit on sponsors. `pending_host` and `declined_host` would hold talks but never accepted."""

	@classmethod
	def create_co_host_teams(cls):
		# Unpublished: one class books, which commits, and must leave no team in co-host search.
		cls.co_host = BuzzTeamFactory.create_owned_by(delegate("co-owner")).name
		for role in ("Manager", "Viewer", "Frontdesk"):
			BuzzTeamMembershipFactory.create(
				team=cls.co_host, user=delegate(f"co-{role.lower()}"), team_role=role
			)
		cls.other_hosts = {
			label: BuzzTeamFactory.create_owned_by(delegate(f"{label}-owner")).name
			for label in ("sponsor-host", "pending-host", "declined-host")
		}

	def add_delegates(self, event: str) -> None:
		for label, access in COLLABORATORS.items():
			BuzzEventCollaboratorFactory.create(
				"accepted", event=event, email=f"delegate-{label}@example.com", **access
			)
		for label, status in UNACCEPTED_COLLABORATORS.items():
			row = BuzzEventCollaboratorFactory.create(
				"accepted", event=event, email=f"delegate-{label}@example.com", talks_access="Edit"
			)
			frappe.db.set_value("Buzz Event Collaborator", row.name, "status", status)
		with self.set_user("Administrator"):
			add_team_co_host(
				event,
				self.co_host,
				{"talks_access": "Edit", "guests_access": "Edit", "payments_access": "Edit"},
			)
			add_team_co_host(
				event, self.other_hosts["sponsor-host"], {"talks_access": "View", "sponsors_access": "Edit"}
			)
			for label, status in (("pending-host", "Pending"), ("declined-host", "Declined")):
				add_team_co_host(event, self.other_hosts[label], {"talks_access": "Edit"})
				filters = {"parent": str(event), "team": self.other_hosts[label]}
				frappe.db.set_value("Event CoHost", filters, "status", status)
		frappe.clear_document_cache("Buzz Event", event)


class TestEventUsers(DelegatesTestMixin, IntegrationTestCase):
	"""Everyone on one event who holds a section: its team, collaborators and co-host teams."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.host_team = BuzzTeamFactory.create_owned_by(delegate("host-owner")).name
		for role in ("Admin", "Viewer", "Frontdesk", "Integration"):
			BuzzTeamMembershipFactory.create(
				team=cls.host_team, user=delegate(f"host-{role.lower()}"), team_role=role
			)
		cls.create_co_host_teams()
		# On the host team as a Manager and on the co-host team as one too.
		BuzzTeamMembershipFactory.create(team=cls.host_team, user=delegate("both"), team_role="Manager")
		BuzzTeamMembershipFactory.create(team=cls.co_host, user=delegate("both"), team_role="Manager")

	def setUp(self):
		self.enterContext(self.set_user("Administrator"))
		self.event = str(BuzzEventFactory.create(team=self.host_team).name)
		self.add_delegates(self.event)

	def assertUsers(self, section: str, level: str, labels: list[str]):
		self.assertEqual(
			event_users(self.event, section=section, level=level), sorted(delegate(label) for label in labels)
		)

	def test_who_can_act_on_talks(self):
		self.assertUsers(
			"talks", EDIT, ["host-owner", "host-admin", "both", "talks-edit", "co-owner", "co-manager"]
		)

	def test_who_can_see_payments(self):
		self.assertUsers(
			"payments", VIEW, ["host-owner", "host-admin", "both", "payments", "co-owner", "co-manager"]
		)

	def test_who_can_see_talks(self):
		self.assertUsers(
			"talks",
			VIEW,
			[
				"host-owner",
				"host-admin",
				"host-viewer",
				"host-frontdesk",
				"both",
				"talks-edit",
				"talks-view",
				"co-owner",
				"co-manager",
				"co-viewer",
				"co-frontdesk",
				"sponsor-host-owner",
			],
		)


class TestDelegatesHearWhatTheyCanActOn(DelegatesTestMixin, RequestTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.create_co_host_teams()

	def setUp(self):
		super().setUp()
		self.add_delegates(str(self.event.name))

	def assertHeard(self, subject: str, hear: list[str], miss: list[str]):
		def heard(label: str) -> bool:
			return bool(
				frappe.db.exists("Notification Log", {"for_user": delegate(label), "subject": subject})
			)

		self.assertEqual(
			{label: heard(label) for label in hear + miss},
			{**dict.fromkeys(hear, True), **dict.fromkeys(miss, False)},
		)

	def test_a_talk_proposal(self):
		TalkProposalFactory.create(event=self.event.name, title="Delegated talk")
		self.assertHeard(
			f"New talk proposal for {self.event.title}: Delegated talk",
			hear=["talks-edit", "co-manager"],
			miss=["sponsors", "talks-view", "co-viewer"],
		)

	def test_a_sponsorship_enquiry(self):
		SponsorshipEnquiryFactory.create(event=self.event.name, company_name="Delegated Corp")
		self.assertHeard(
			f"Delegated Corp enquired about sponsoring {self.event.title}",
			hear=["sponsors", "sponsor-host-owner"],
			miss=["talks-edit"],
		)

	def test_refunds_reach_payments(self):
		name = self.process_as_booker(self.booking_request()).booking_name
		for status in ("Processed", "Failed"):
			refund = EventBookingRefundFactory.create(booking=name)
			refund.status = status
			refund.save()
			self.assertHeard(
				f"Refund {status.lower()} for {self.event.title}: booking {name}",
				hear=["payments", "co-manager"],
				miss=["guests"],
			)

	def test_an_offline_payment_reaches_payments(self):
		OfflinePaymentMethodFactory.create(event=self.event.name)
		paid = self.paid_ticket_type()
		frappe.db.set_value("Event Ticket Type", paid.name, "requires_approval", 0)
		attendees = [{"first_name": "Booker", "email": "booker@example.com", "ticket_type": str(paid.name)}]
		name = self.process_as_booker(self.booking_request(attendees=attendees, is_offline=True)).booking_name
		self.assertHeard(
			f"Payment to verify for {self.event.title}: booking {name}",
			hear=["payments", "co-manager"],
			miss=["guests"],
		)

	def test_bookings_requests_and_cancellations_reach_guests(self):
		name = self.request_to_join()
		self.assertHeard(
			f"New request to join {self.event.title}: booking {name}",
			hear=["guests", "co-manager"],
			miss=["payments"],
		)
		name = self.process_as_booker(self.booking_request()).booking_name
		subject = f"New booking for {self.event.title}: booking {name}"
		self.assertHeard(subject, hear=["guests", "co-manager"], miss=["payments"])
		# A booking reaches the inbox only, unless the member asked for its email.
		types = frappe.get_all("Notification Log", filters={"subject": subject}, pluck="type", distinct=True)
		self.assertEqual(types, ["Buzz Inbox"])
		TicketCancellationRequestFactory.create(booking=name)
		self.assertHeard(
			f"Cancellation requested for {self.event.title}: booking {name}",
			hear=["guests", "co-manager"],
			miss=["payments"],
		)
