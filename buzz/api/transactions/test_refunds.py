from unittest.mock import patch

import frappe
from bwh_payments import testing as payment_testing
from frappe.utils import add_to_date, get_datetime, now_datetime

from buzz.api.checkin import checkin_ticket
from buzz.api.events.exceptions import CannotManageEvent
from buzz.api.transactions import answer_cancellation_request, get_transaction, refund_transaction
from buzz.api.transactions.cancellations import open_cancellation_requests
from buzz.api.transactions.exceptions import (
	CancellationAlreadyAnswered,
	CancellationRequestNotFound,
	CannotRefund,
	NothingRefundable,
	RefundOnItsWay,
	RefundsNotOffered,
	RefundUnavailable,
	RequestAwaitingAnswer,
	TransactionNotFound,
)
from buzz.api.transactions.test_transactions import collaborator, member
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	EventBookingFactory,
	EventTicketTypeFactory,
	TicketCancellationRequestFactory,
	UserFactory,
)
from buzz.tests.test_payouts import TICKET_PRICE, SplitPaymentsTestCase
from buzz.ticketing.doctype.ticket_cancellation_request.ticket_cancellation_request import (
	TicketCancellationRequest,
)

PAID_OUT = "This money is already in your bank account. Refund the buyer directly."
SITE_COLLECTED = "The site collected this payment in full"


class RefundsTestCase(SplitPaymentsTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.manager = member(cls.team, "refunds-manager@example.com", "Manager")
		cls.viewer = member(cls.team, "refunds-viewer@example.com", "Viewer")
		cls.outsider = UserFactory.create_once("refunds-outsider@example.com").name
		cls.other_owner = UserFactory.create_once("refunds-other-owner@example.com").name
		BuzzTeamFactory.create_owned_by(cls.other_owner)
		cls.payments_viewer = collaborator(cls.event, "refunds-payments@example.com", payments_access="View")
		cls.payments_editor = collaborator(cls.event, "refunds-editor@example.com", payments_access="Edit")
		cls.free_ticket_type = EventTicketTypeFactory.create(event=cls.event).name

	def setUp(self):
		super().setUp()
		self.set_split_settings(enable_split_payments=1, platform_fee_percent=10, payout_hold_days=2)
		self.account = self.create_active_account()

	def paid_booking(self, tickets: int = 2, ticket_types: list[str] | None = None):
		"""A paid booking of `ticket_types`, or of `tickets` of the event's usual type."""
		booking = EventBookingFactory.create(
			event=self.event,
			buyer_name="Asha Rao",
			buyer_email="asha@example.com",
			buyer_phone="9876543210",
			attendees=[
				{
					"ticket_type": ticket_type,
					"first_name": f"Buyer {index}",
					"email": f"buyer-{index}@example.com",
				}
				for index, ticket_type in enumerate(ticket_types or [self.ticket_type] * tickets)
			],
		)
		self.pay_for_booking(booking)
		return booking.reload()

	def paid_out_booking(self):
		self.set_split_settings(payout_hold_days=0)
		return self.paid_booking()

	def site_collected_booking(self):
		"""Collected in full while splits were off; the site has turned them on since."""
		self.set_split_settings(enable_split_payments=0)
		booking = self.paid_booking()
		self.set_split_settings(enable_split_payments=1)
		return booking

	def fully_refunded_booking(self):
		"""Refunded in full by amount, so its tickets are still valid."""
		booking = self.paid_booking()
		self.refund_as(self.owner, booking, amount=booking.total_amount)
		return booking.reload()

	def free_booking(self):
		booking = EventBookingFactory.create(
			event=self.event,
			attendees=[
				{"ticket_type": self.free_ticket_type, "first_name": "Ravi", "email": "ravi@example.com"}
			],
		)
		booking.submit()
		return booking

	def tickets_of(self, booking) -> list[str]:
		return frappe.get_all(
			"Event Ticket", {"booking": booking.name}, pluck="name", order_by="creation asc, name asc"
		)

	def ask_to_cancel(self, booking, tickets: list[str] | None = None) -> str:
		return TicketCancellationRequestFactory.create(
			booking=booking.name,
			cancel_full_booking=not tickets,
			tickets=[{"ticket": ticket} for ticket in tickets or []],
		).name

	def refunds_of(self, booking) -> list:
		return frappe.get_all(
			"Event Booking Refund",
			{"booking": booking.name},
			["name", "amount", "status", "cancellation_request", "gateway_refund"],
		)

	def docstatus_of(self, doctype: str, name: str) -> int:
		return frappe.db.get_value(doctype, name, "docstatus")

	def refund_as(self, user: str, booking, amount: float = TICKET_PRICE, tickets=None):
		"""Refund through the API, then let the gateway settle it, which this one never does at once."""
		with self.set_user(user):
			result = refund_transaction(str(self.event), booking.name, amount, tickets)
		self.settle_initiated(booking)
		return result

	def answer_as(
		self,
		user: str,
		request: str,
		accept: bool = True,
		settle: bool = True,
		without_refund: bool = False,
	):
		with self.set_user(user):
			answer = answer_cancellation_request(str(self.event), request, accept, without_refund)
		if settle:
			booking = frappe.db.get_value("Ticket Cancellation Request", request, "booking")
			self.settle_initiated(frappe._dict(name=booking))
		return answer

	def settle_initiated(self, booking) -> None:
		for refund in self.refunds_of(booking):
			if refund.status == "Initiated":
				self.settle(refund)

	def refunding_for(self, user: str, booking):
		with self.set_user(user):
			return get_transaction(str(self.event), booking.name).refunding

	def settle(self, refund, status: str = "Processed") -> None:
		payment_testing.send_refund_webhook(refund.gateway_refund, status)


class TestRefundTransaction(RefundsTestCase):
	def test_team_write_roles_editors_and_system_managers_may_refund(self):
		for user in (self.owner, self.manager, self.payments_editor, "Administrator"):
			with self.subTest(user):
				result = self.refund_as(user, self.paid_booking())

				self.assertEqual(result.status, "Initiated")

	def test_everyone_else_is_refused_before_anything_happens(self):
		booking = self.paid_booking()
		request = self.ask_to_cancel(booking)

		for user in (self.viewer, self.payments_viewer, self.outsider, self.other_owner, "Guest"):
			with self.subTest(user):
				with self.assertRaises(CannotManageEvent):
					self.refund_as(user, booking)
				for accept in (True, False):
					with self.assertRaises(CannotManageEvent):
						self.answer_as(user, request, accept)

		self.assertEqual(self.refunds_of(booking), [])
		self.assertEqual(frappe.db.get_value("Ticket Cancellation Request", request, "status"), "In Review")

	def test_a_booking_of_another_event_is_not_found(self):
		other_event = BuzzEventFactory.create(team=self.team).name
		booking = self.paid_booking()

		with self.set_user(self.owner), self.assertRaises(TransactionNotFound):
			refund_transaction(str(other_event), booking.name, TICKET_PRICE)

	def test_refunding_a_ticket_cancels_it(self):
		booking = self.paid_booking()
		ticket = self.tickets_of(booking)[0]

		self.refund_as(self.owner, booking, tickets=[ticket])

		self.assertEqual(self.docstatus_of("Event Ticket", ticket), 2)

	def test_a_paid_out_share_is_refused(self):
		booking = self.paid_out_booking()

		for user in (self.owner, "Administrator"):
			with self.subTest(user), self.assertRaisesRegex(CannotRefund, PAID_OUT):
				self.refund_as(user, booking)
		self.assertEqual(self.refunds_of(booking), [])

	def test_a_team_cannot_refund_what_the_site_collected_in_full(self):
		booking = self.site_collected_booking()

		with self.assertRaisesRegex(CannotRefund, SITE_COLLECTED):
			self.refund_as(self.owner, booking)

		self.assertEqual(self.refund_as("Administrator", booking).status, "Initiated")

	def test_a_split_the_gateway_refused_counts_as_site_collected(self):
		booking = self.paid_booking()
		frappe.db.set_value(
			"Gateway Payment Split", {"parent": self.last_request(booking).name}, "status", "Failed"
		)

		with self.assertRaisesRegex(CannotRefund, SITE_COLLECTED):
			self.refund_as(self.owner, booking)

	def test_more_than_what_is_left_is_refused(self):
		booking = self.paid_booking()

		with self.assertRaisesRegex(frappe.ValidationError, "left to refund"):
			self.refund_as(self.owner, booking, amount=booking.total_amount + 1)

	def test_the_desk_method_stays_with_system_managers(self):
		booking = self.paid_booking()

		with self.set_user(self.owner), self.assertRaises(frappe.PermissionError):
			booking.refund(amount=TICKET_PRICE)

		self.assertEqual(booking.refund(amount=TICKET_PRICE), "Initiated")
		self.assertIsNone(self.refunds_of(booking)[0].cancellation_request)

	def test_the_rest_of_an_uneven_amount_can_be_refunded(self):
		prices = [{"currency": "INR", "price": 100.10}]
		ticket_type = EventTicketTypeFactory.create(event=self.event, prices=prices).name
		booking = self.paid_booking(ticket_types=[ticket_type])

		self.refund_as(self.owner, booking, amount=33.37)
		self.refund_as(self.owner, booking, amount=66.73)

		self.assertEqual(booking.reload().refund_status, "Refunded")

	def test_a_booking_with_an_open_request_is_answered_not_refunded(self):
		booking = self.paid_booking()
		self.ask_to_cancel(booking, self.tickets_of(booking)[:1])

		with self.assertRaisesRegex(RequestAwaitingAnswer, "Answer the request first"):
			self.refund_as(self.owner, booking, tickets=self.tickets_of(booking)[:1])

		self.assertEqual(self.refunds_of(booking), [])
		self.assertEqual(frappe.db.count("Ticket Cancellation Request", {"booking": booking.name}), 1)


class TestSplitPaymentsOff(RefundsTestCase):
	def test_a_payment_without_splits_offers_and_allows_nothing(self):
		self.set_split_settings(enable_split_payments=0)
		booking = self.paid_booking()
		request = self.ask_to_cancel(booking)

		self.assertIsNone(self.refunding_for("Administrator", booking))
		with self.assertRaises(RefundsNotOffered):
			self.refund_as("Administrator", booking)
		for accept in (True, False):
			with self.assertRaises(RefundsNotOffered):
				self.answer_as("Administrator", request, accept, without_refund=True)

		self.assertEqual(self.refunds_of(booking), [])
		self.assertEqual(self.docstatus_of("Ticket Cancellation Request", request), 0)

	def test_a_payment_split_earlier_is_still_refunded(self):
		refunded, asked = self.paid_booking(), self.paid_booking()
		request = self.ask_to_cancel(asked)
		self.set_split_settings(enable_split_payments=0)

		self.assertTrue(self.refunding_for(self.owner, refunded).can_refund)
		self.assertEqual(self.refund_as(self.owner, refunded).status, "Initiated")
		self.assertEqual(self.answer_as(self.owner, request).outcome, "refunded")


class TestRefundDetails(RefundsTestCase):
	def test_a_refundable_booking_says_what_can_be_refunded_and_until_when(self):
		booking = self.paid_booking()
		request = self.ask_to_cancel(booking, self.tickets_of(booking)[:1])

		refunding = self.refunding_for(self.owner, booking)

		self.assertTrue(refunding.can_refund)
		self.assertIsNone(refunding.reason)
		self.assertEqual(refunding.remaining, booking.total_amount)
		self.assertEqual([ticket.ticket for ticket in refunding.tickets], self.tickets_of(booking))
		self.assertEqual([ticket.amount for ticket in refunding.tickets], [TICKET_PRICE, TICKET_PRICE])
		hold_until = frappe.db.get_value(
			"Gateway Payment Split", {"parent": self.last_request(booking).name}, "hold_until"
		)
		self.assertEqual(refunding.refund_by, get_datetime(hold_until))
		asked = refunding.cancellation_request
		self.assertEqual((asked.name, asked.full_booking), (request, False))
		self.assertEqual(asked.tickets, self.tickets_of(booking)[:1])
		self.assertIsNotNone(asked.asked_on)

	def test_a_paid_out_booking_says_why_it_cannot_be_refunded(self):
		refunding = self.refunding_for(self.owner, self.paid_out_booking())

		self.assertEqual((refunding.can_refund, refunding.reason), (False, PAID_OUT))
		self.assertIsNone(refunding.refund_by)

	def test_a_read_only_viewer_gets_no_refund_details(self):
		self.assertIsNone(self.refunding_for(self.payments_viewer, self.paid_booking()))


class TestAnswerCancellationRequest(RefundsTestCase):
	def test_declining_rejects_the_request_and_tells_the_buyer(self):
		booking = self.paid_booking()
		request = self.ask_to_cancel(booking)
		self.sendmail.reset_mock()

		answer = self.answer_as(self.owner, request, accept=False)

		self.assertEqual(answer.outcome, "declined")
		self.assertEqual(frappe.db.get_value("Ticket Cancellation Request", request, "status"), "Rejected")
		self.assertIn("declined", self.sendmail.call_args.kwargs["subject"])
		self.assertEqual(self.refunds_of(booking), [])

	def test_accepting_a_full_booking_refunds_the_total_and_cancels_it(self):
		booking = self.paid_booking()
		request = self.ask_to_cancel(booking)

		answer = self.answer_as(self.manager, request)

		self.assertEqual((answer.outcome, answer.amount), ("refunded", booking.total_amount))
		(refund,) = self.refunds_of(booking)
		self.assertEqual((refund.amount, refund.cancellation_request), (booking.total_amount, request))
		self.assertEqual(self.docstatus_of("Ticket Cancellation Request", request), 1)
		self.assertEqual(self.docstatus_of("Event Booking", booking.name), 2)

	def test_the_request_stays_open_until_the_refund_settles(self):
		booking = self.paid_booking()
		ticket = self.tickets_of(booking)[0]
		request = self.ask_to_cancel(booking, [ticket])
		self.answer_as(self.owner, request, settle=False)

		self.assertEqual(self.docstatus_of("Ticket Cancellation Request", request), 0)
		self.assertTrue(self.refunding_for(self.owner, booking).cancellation_request.refund_in_progress)
		for accept in (True, False):
			with self.assertRaises(RefundOnItsWay):
				self.answer_as(self.manager, request, accept)

		self.settle(self.refunds_of(booking)[0])

		self.assertEqual(self.docstatus_of("Ticket Cancellation Request", request), 1)
		self.assertEqual(self.docstatus_of("Event Ticket", ticket), 2)
		self.assertEqual(frappe.db.count("Ticket Cancellation Request", {"booking": booking.name}), 1)

	def test_a_failed_refund_leaves_the_request_to_be_answered_again(self):
		booking = self.paid_booking()
		request = self.ask_to_cancel(booking)
		self.answer_as(self.owner, request, settle=False)
		self.settle(self.refunds_of(booking)[0], "Failed")

		self.assertEqual(self.answer_as(self.owner, request).outcome, "refunded")

	def test_a_checked_in_ticket_is_neither_refunded_nor_cancelled(self):
		booking = self.paid_booking()
		used, unused = self.tickets_of(booking)
		checkin_ticket(used)
		request = self.ask_to_cancel(booking)

		answer = self.answer_as(self.owner, request)

		self.assertEqual(answer.amount, TICKET_PRICE)
		self.assertEqual(self.docstatus_of("Event Ticket", used), 1)
		self.assertEqual(self.docstatus_of("Event Ticket", unused), 2)
		self.assertEqual(self.docstatus_of("Event Booking", booking.name), 1)

	def test_a_request_with_nothing_left_to_refund_is_not_cancelled_unpaid(self):
		booking = self.paid_booking()
		used = self.tickets_of(booking)[0]
		checkin_ticket(used)
		request = self.ask_to_cancel(booking, [used])

		with self.assertRaises(NothingRefundable):
			self.answer_as(self.owner, request)

		self.assertEqual(self.docstatus_of("Event Ticket", used), 1)

	def test_cancelling_without_sending_money_back_has_to_be_asked_for(self):
		cases = (
			("free", self.free_booking, "No online payment"),
			("already refunded", self.fully_refunded_booking, "nothing left to refund"),
			# The last two change the split settings for the rest of the test.
			("paid out", self.paid_out_booking, PAID_OUT),
			("site collected", self.site_collected_booking, SITE_COLLECTED),
		)
		for label, make_booking, reason in cases:
			with self.subTest(label):
				booking = make_booking()
				request = self.ask_to_cancel(booking)
				refunds = self.refunds_of(booking)

				with self.assertRaisesRegex(RefundUnavailable, f"{reason}.*No tickets were cancelled"):
					self.answer_as(self.owner, request)
				self.assertEqual(self.docstatus_of("Ticket Cancellation Request", request), 0)
				self.assertEqual(self.docstatus_of("Event Booking", booking.name), 1)

				answer = self.answer_as(self.owner, request, without_refund=True)

				self.assertEqual((answer.outcome, answer.amount), ("cancelled", 0))
				self.assertEqual(self.refunds_of(booking), refunds)
				self.assertEqual(self.docstatus_of("Ticket Cancellation Request", request), 1)
				self.assertEqual(self.docstatus_of("Event Booking", booking.name), 2)

	def test_a_payout_after_the_booking_was_loaded_does_not_cancel_unpaid(self):
		booking = self.paid_booking()
		request = self.ask_to_cancel(booking)
		self.assertTrue(self.refunding_for(self.owner, booking).can_refund)
		with self.freeze_time(add_to_date(now_datetime(), days=3)):
			frappe.get_doc("Gateway Payment Request", self.last_request(booking).name).update_splits()

		with self.assertRaisesRegex(RefundUnavailable, PAID_OUT):
			self.answer_as(self.owner, request)

		self.assertEqual(self.docstatus_of("Ticket Cancellation Request", request), 0)
		self.assertEqual(self.docstatus_of("Event Booking", booking.name), 1)

	def test_money_that_can_go_back_is_refunded_even_when_told_to_go_without(self):
		booking = self.paid_booking()

		answer = self.answer_as(self.owner, self.ask_to_cancel(booking), without_refund=True)

		self.assertEqual((answer.outcome, answer.amount), ("refunded", booking.total_amount))

	def test_declining_ignores_going_without_a_refund(self):
		request = self.ask_to_cancel(self.free_booking())

		answer = self.answer_as(self.owner, request, accept=False, without_refund=True)

		self.assertEqual(answer.outcome, "declined")

	def test_a_refund_that_already_went_through_needs_no_further_consent(self):
		booking = self.paid_booking()
		request = self.ask_to_cancel(booking)
		with patch.object(TicketCancellationRequest, "on_submit", side_effect=frappe.ValidationError):
			self.answer_as(self.owner, request)
		self.assertEqual(self.docstatus_of("Ticket Cancellation Request", request), 0)

		answer = self.answer_as(self.owner, request)

		self.assertEqual(answer.outcome, "refunded")
		self.assertEqual(len(self.refunds_of(booking)), 1)
		self.assertEqual(self.docstatus_of("Ticket Cancellation Request", request), 1)

	def test_answering_again_cancels_only_what_was_refunded(self):
		booking = self.paid_booking()
		used, unused = self.tickets_of(booking)
		checkin_ticket(used)
		request = self.ask_to_cancel(booking)
		with patch.object(TicketCancellationRequest, "on_submit", side_effect=frappe.ValidationError):
			self.answer_as(self.owner, request)

		self.answer_as(self.owner, request)

		self.assertEqual(self.docstatus_of("Event Ticket", used), 1)
		self.assertEqual(self.docstatus_of("Event Ticket", unused), 2)
		self.assertEqual(self.docstatus_of("Event Booking", booking.name), 1)

	def test_a_ticket_that_cost_nothing_is_cancelled_without_a_refund(self):
		booking = self.paid_booking(ticket_types=[self.ticket_type, self.free_ticket_type])
		paid, free = self.tickets_of(booking)
		request = self.ask_to_cancel(booking, [free])

		answer = self.answer_as(self.owner, request)

		self.assertEqual((answer.outcome, answer.amount), ("cancelled", 0))
		self.assertEqual(self.refunds_of(booking), [])
		self.assertEqual(self.docstatus_of("Event Ticket", free), 2)
		self.assertEqual(self.docstatus_of("Event Ticket", paid), 1)

	def test_only_the_free_tickets_still_refundable_are_cancelled(self):
		booking = self.paid_booking(ticket_types=[self.ticket_type, self.free_ticket_type])
		paid, free = self.tickets_of(booking)
		checkin_ticket(paid)
		request = self.ask_to_cancel(booking)

		answer = self.answer_as(self.owner, request)

		self.assertEqual(answer.outcome, "cancelled")
		self.assertEqual(self.docstatus_of("Event Ticket", free), 2)
		self.assertEqual(self.docstatus_of("Event Ticket", paid), 1)

	def test_a_full_booking_with_a_cancelled_ticket_can_still_be_cancelled(self):
		booking = self.free_booking()
		for ticket in self.tickets_of(booking):
			frappe.get_doc("Event Ticket", ticket).cancel()
		request = self.ask_to_cancel(booking)

		answer = self.answer_as(self.owner, request, without_refund=True)

		self.assertEqual(answer.outcome, "cancelled")

	def test_a_request_is_answered_once(self):
		for accept in (True, False):
			with self.subTest(accept=accept):
				request = self.ask_to_cancel(self.free_booking())
				self.answer_as(self.owner, request, accept, without_refund=True)

				for again in (True, False):
					with self.assertRaises(CancellationAlreadyAnswered):
						self.answer_as(self.manager, request, again)

	def test_a_request_of_another_event_is_not_found(self):
		other_event = BuzzEventFactory.create(team=self.team).name
		request = self.ask_to_cancel(self.free_booking())

		with self.set_user(self.owner), self.assertRaises(CancellationRequestNotFound):
			answer_cancellation_request(str(other_event), request, True)


class TestOpenCancellationRequests(RefundsTestCase):
	def test_open_requests_of_the_events_paid_through_the_gateway(self):
		open_request = self.ask_to_cancel(self.paid_booking())
		self.ask_to_cancel(self.free_booking())
		declined = self.ask_to_cancel(self.paid_booking())
		accepted = self.ask_to_cancel(self.paid_booking())
		with patch("frappe.sendmail"):
			self.answer_as(self.owner, declined, accept=False)
			self.answer_as(self.owner, accepted)

		found = open_cancellation_requests([self.event], self.gateway)

		self.assertIn(open_request, found)
		self.assertNotIn(declined, found)
		self.assertNotIn(accepted, found)
		self.assertEqual(open_cancellation_requests([self.event], self.other_gateway), [])
		self.assertEqual(open_cancellation_requests([], self.gateway), [])
