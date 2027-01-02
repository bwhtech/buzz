from unittest.mock import patch

import frappe
from bwh_payments import testing as payment_testing
from frappe.tests import IntegrationTestCase

from buzz.api.transactions import answer_cancellation_request
from buzz.api.transactions.exceptions import CancellationAlreadyAnswered, RefundOnItsWay
from buzz.payments import get_payment_link_for_booking
from buzz.tests.base_test_cases import make_payment_gateway
from buzz.tests.factories import (
	BuzzEventFactory,
	EventBookingFactory,
	EventTicketTypeFactory,
	TicketCancellationRequestFactory,
)
from buzz.tests.sessions import Session, SnapshotIsolation, in_session, overlap, run_again
from buzz.ticketing.doctype.event_booking_refund.event_booking_refund import EventBookingRefund
from buzz.ticketing.doctype.ticket_cancellation_request.ticket_cancellation_request import (
	TicketCancellationRequest,
)


class TestOverlappingCancellationAnswers(SnapshotIsolation, IntegrationTestCase):
	"""Two people answering one request on a paid ₹1,000 booking, each in a request of their own."""

	def setUp(self):
		# Patched once, here: sessions patching it at once would restore each other's mock, not sendmail.
		self.enterContext(patch("frappe.sendmail"))
		# The sessions read committed settings, so the switch is patched rather than saved.
		self.enterContext(
			patch("buzz.api.transactions.eligibility.split_payments_enabled", return_value=True)
		)
		payment_testing.reset()
		self.event, self.booking, self.request = in_session(self.paid_booking_asking_to_cancel)
		self.addCleanup(in_session, self.delete_fixtures)

	def paid_booking_asking_to_cancel(self):
		event = BuzzEventFactory.create(payment_gateways=[{"payment_gateway": make_payment_gateway()}]).name
		ticket_type = EventTicketTypeFactory.create(event=event, prices=[{"currency": "INR", "price": 1000}])
		attendee = {"ticket_type": ticket_type.name, "first_name": "Riya", "email": "riya@example.com"}
		booking = EventBookingFactory.create(event=event, attendees=[attendee]).name
		get_payment_link_for_booking(booking)
		payment_testing.pay(
			frappe.db.get_value("Event Payment", {"reference_docname": booking}, "payment_request")
		)
		request = TicketCancellationRequestFactory.create(booking=booking, cancel_full_booking=1)
		return str(event), booking, request.name

	def delete_fixtures(self):
		payment_request = frappe.db.get_value(
			"Event Payment", {"reference_docname": self.booking}, "payment_request"
		)
		frappe.db.delete("Gateway Refund", {"payment_request": payment_request})
		frappe.db.delete("Gateway Payment Request", payment_request)
		frappe.db.delete("Event Payment", {"reference_docname": self.booking})
		for doctype in ("Event Booking Refund", "Event Ticket", "Ticket Cancellation Request"):
			frappe.db.delete(doctype, {"booking": self.booking})
		frappe.db.delete("Event Booking Attendee", {"parent": self.booking})
		frappe.db.delete("Event Booking", self.booking)

	def answer(self, accept: bool):
		return lambda: answer_cancellation_request(self.event, self.request, accept)

	def assert_only_the_first_went_through(self, outer: Session, inner: Session, refusal: type | tuple):
		"""With snapshot isolation the overlapping one first fails at its lock, and is refused when run again."""
		if self.snapshot_isolated:
			self.assertIsInstance(inner.error, frappe.QueryDeadlockError)
			inner = run_again(inner)
		self.assertIsNone(outer.error)
		self.assertIsInstance(inner.error, refusal)

	def test_two_overlapping_accepts_refund_once(self):
		outer, inner = Session(self.answer(True)), Session(self.answer(True))

		overlap(outer, EventBookingRefund, "on_update", inner)

		self.assert_only_the_first_went_through(outer, inner, (RefundOnItsWay, CancellationAlreadyAnswered))
		refunds = in_session(lambda: frappe.get_all("Event Booking Refund", {"booking": self.booking}))
		self.assertEqual(len(refunds), 1)

	def test_an_accept_overlapping_a_refund_sends_only_the_rest(self):
		outer = Session(lambda: frappe.get_doc("Event Booking", self.booking).refund(amount=400))
		inner = Session(self.answer(True))

		overlap(outer, EventBookingRefund, "on_update", inner)

		if self.snapshot_isolated:
			self.assertIsInstance(inner.error, frappe.QueryDeadlockError)
			inner = run_again(inner)
		self.assertEqual([outer.error, inner.error], [None, None])
		self.assertEqual(inner.result.amount, 600)

	def test_an_accept_overlapping_a_decline_is_refused(self):
		outer, inner = Session(self.answer(False)), Session(self.answer(True))

		overlap(outer, TicketCancellationRequest, "on_update", inner)

		self.assert_only_the_first_went_through(outer, inner, CancellationAlreadyAnswered)


class TestOverlappingCancellationAnswersWithSnapshotIsolation(TestOverlappingCancellationAnswers):
	snapshot_isolated = True
