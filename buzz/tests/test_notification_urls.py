import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_url, now, today

from buzz.api.booking.requests import approve_request
from buzz.api.booking.test_requests import RequestTestCase
from buzz.api.comments import add_comment
from buzz.api.communities.notifications import notify_reviewed, notify_submitted
from buzz.api.events import add_team_co_host, respond_to_co_host_request
from buzz.comments import dashboard_url
from buzz.subscriptions import notify_users
from buzz.tasks import send_event_reminders, send_feedback_requests
from buzz.tests.base_test_cases import attendee_rows, authorize_payment
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	CommunityEventRequestFactory,
	EventBookingFactory,
	EventBookingRefundFactory,
	EventProposalFactory,
	EventTicketFactory,
	OfflinePaymentMethodFactory,
	SponsorshipEnquiryFactory,
	TalkProposalFactory,
	TicketCancellationRequestFactory,
	UserFactory,
)
from buzz.tests.utils import html_part, mute_outgoing_email
from buzz.ticketing.doctype.event_booking.booking_invoice import BookingInvoice
from buzz.users import email_of


def emails_to(user: str) -> list[str]:
	queue, to = frappe.qb.DocType("Email Queue"), frappe.qb.DocType("Email Queue Recipient")
	messages = (
		frappe.qb.from_(to)
		.join(queue)
		.on(queue.name == to.parent)
		.select(queue.message)
		.where(to.recipient == email_of(user))
	).run(pluck=True)
	return [html_part(message) for message in messages]


class TestNotificationLinks(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.user = UserFactory.create_once("notification-links@example.com").name
		cls.event = BuzzEventFactory.create().name

	def setUp(self):
		self.enterContext(self.set_user("Administrator"))
		mute_outgoing_email(self)

	def test_a_desk_link_is_refused(self):
		for link in ("/app", "/app/event-proposal/1", get_url("/app/buzz-event/1")):
			with self.subTest(link=link), self.assertRaises(ValueError):
				notify_users("refund_update", [self.user], "Desk link", "Talk Proposal", "1", link)

	def test_a_notification_without_a_link_opens_the_dashboard(self):
		notify_users("refund_update", [self.user], "No link given", "Talk Proposal", "1")

		link = frappe.db.get_value(
			"Notification Log", {"for_user": self.user, "subject": "No link given"}, "link"
		)
		self.assertEqual(link, get_url("/b/manage"))
		(email,) = [body for body in emails_to(self.user) if "No link given" in body]
		self.assertIn(get_url("/b/manage"), email)
		self.assertNotIn("/app/", email)

	def booking_in(self, **state) -> str:
		name = EventBookingFactory.create(event=self.event).name
		frappe.db.set_value("Event Booking", name, state)
		return name

	def test_each_booking_opens_the_page_that_shows_it(self):
		event_url = get_url(f"/b/manage/events/{self.event}")
		free = self.booking_in(docstatus=1, total_amount=0)
		request = self.booking_in(docstatus=0, request_type="Approval")
		waitlist = self.booking_in(docstatus=0, request_type="Waitlist")
		paid = self.booking_in(docstatus=1, total_amount=500)

		self.assertEqual(dashboard_url("Event Booking", free), f"{event_url}/guests")
		self.assertEqual(dashboard_url("Event Booking", free, "COM-1"), f"{event_url}/guests?activity=COM-1")
		self.assertEqual(
			dashboard_url("Event Booking", request, "COM-1"), f"{event_url}/approvals?activity=COM-1"
		)
		self.assertEqual(dashboard_url("Event Booking", waitlist), f"{event_url}/waitlist")
		self.assertEqual(
			dashboard_url("Event Booking", paid, "COM-1"),
			f"{event_url}/transactions?booking={paid}&activity=COM-1",
		)

	def test_the_invoice_links_to_the_booking_in_the_dashboard(self):
		booking = EventBookingFactory.create(event=self.event)
		self.assertEqual(
			BookingInvoice(booking).context()["booking_url"],
			get_url(f"/b/manage/events?booking={booking.name}"),
		)

	def test_a_community_without_a_page_sends_no_page_link(self):
		request = CommunityEventRequestFactory.create("approved", submitted_by=self.user)
		frappe.db.set_value("Buzz Team", request.community, "route", None)
		frappe.clear_document_cache("Buzz Team", request.community)

		notify_reviewed(request)

		(email,) = [body for body in emails_to(self.user) if request.event_title in body]
		self.assertNotIn("/None", email)
		self.assertNotIn("View community page", email)


class DeskLinkSweep:
	"""Whatever Buzz sends during a test, the inbox row and its email open the dashboard, never Desk."""

	def setUp(self):
		super().setUp()
		mute_outgoing_email(self)
		self.since = now()

	def tearDown(self):
		since = {"creation": ("between", [self.since, now()])}
		links = frappe.get_all("Notification Log", filters=since, pluck="link")
		messages = frappe.get_all("Email Queue", filters=since, pluck="message")
		self.assertTrue(links or messages)
		for link in links:
			self.assertTrue((link or "").startswith(get_url("/b/")), link)
		for message in messages:
			self.assertNotIn("/app/", html_part(message))
		super().tearDown()


class TestBookingAlertsStayInBuzz(DeskLinkSweep, RequestTestCase):
	"""Booking flows commit, so checks that create published teams live in the class below."""

	def paid_booking(self):
		paid = self.paid_ticket_type()
		frappe.db.set_value("Event Ticket Type", paid.name, "requires_approval", 0)
		return paid

	def test_bookings_requests_refunds_and_cancellations(self):
		frappe.db.set_value("Event Ticket Type", self.ticket_type.name, "requires_approval", 0)
		free = self.process_as_booker(self.booking_request()).booking_name
		booking = EventBookingFactory.create(
			event=self.event.name, attendees=attendee_rows(self.paid_booking().name, 1)
		)
		authorize_payment(booking)
		OfflinePaymentMethodFactory.create(event=self.event.name)
		offline = [
			{
				"first_name": "Booker",
				"email": "booker@example.com",
				"ticket_type": str(self.paid_booking().name),
			}
		]
		self.process_as_booker(self.booking_request(attendees=offline, is_offline=True))
		frappe.db.set_value("Event Ticket Type", self.ticket_type.name, "requires_approval", 1)
		approve_request(self.request_to_join())
		waitlist = self.waitlist_ticket_type()
		self.sell_out(waitlist)
		self.request_to_join(waitlist.name)
		for status in ("Processed", "Failed"):
			refund = EventBookingRefundFactory.create(booking=free)
			refund.status = status
			refund.save()
		TicketCancellationRequestFactory.create(booking=free)


class TestAlertsStayInBuzz(DeskLinkSweep, IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.organizer = UserFactory.create_once("links-organizer@example.com").name
		cls.event = BuzzEventFactory.create(team=BuzzTeamFactory.create_owned_by(cls.organizer).name)
		cls.event.reload()

	def setUp(self):
		self.enterContext(self.set_user("Administrator"))
		super().setUp()

	def test_proposals_and_enquiries(self):
		TalkProposalFactory.create(event=self.event.name)
		SponsorshipEnquiryFactory.create(event=self.event.name)
		EventProposalFactory.create(title="Founders' breakfast")

	def test_community_requests_and_co_hosts(self):
		community_owner = UserFactory.create_once("links-community-owner@example.com").name
		community = BuzzTeamFactory.create_owned_by(community_owner, "community").name
		request = CommunityEventRequestFactory.create(community=community, submitted_by=self.organizer)
		notify_submitted(request)
		request.status = "Approved"
		notify_reviewed(request)

		with self.set_user(self.organizer):
			add_team_co_host(str(self.event.name), community)
		with self.set_user(community_owner):
			respond_to_co_host_request(str(self.event.name), community, True)

	def test_mentions_and_membership_changes(self):
		manager = UserFactory.create_once("links-manager@example.com").name
		membership = BuzzTeamMembershipFactory.create(team=self.event.team, user=manager, team_role="Viewer")
		proposal = TalkProposalFactory.create(event=self.event.name).name
		mention = f'<span class="mention" data-type="mention" data-id="{manager}">@{manager}</span>'
		with self.set_user(self.organizer):
			add_comment("Talk Proposal", proposal, f"<p>{mention} take a look</p>")
		membership.team_role = "Manager"
		membership.save()
		membership.enabled = 0
		membership.save()

	def test_guest_reminders_feedback_and_event_changes(self):
		events = {}
		for day in (1, -1, 10):
			events[day] = BuzzEventFactory.create(
				start_date=add_days(today(), day), end_date=add_days(today(), day)
			)
			EventTicketFactory.create(
				"submitted", event=events[day].name, attendee_email="links-guest@example.com"
			)
		frappe.get_doc("Buzz Form", {"event": events[-1].name, "form_doctype": "Event Feedback"}).set_closed(
			False
		)
		send_event_reminders()
		send_feedback_requests()
		events[10].reload()
		events[10].start_date = events[10].end_date = add_days(today(), 12)
		events[10].save()
