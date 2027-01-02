import frappe
from frappe.utils import flt

from buzz.api.transactions.eligibility import (
	ensure_refund_access,
	refund_refusal,
	refunds_offered,
)
from buzz.api.transactions.exceptions import (
	CancellationAlreadyAnswered,
	CancellationRequestNotFound,
	NothingRefundable,
	RefundOnItsWay,
	RefundsNotOffered,
	RefundUnavailable,
)
from buzz.api.transactions.schemas import CancellationAnswer, OpenCancellationRequest
from buzz.ticketing.doctype.event_booking_refund.event_booking_refund import COMMITTED_STATUSES

REQUEST = "Ticket Cancellation Request"


def open_cancellation_requests(events: list[str], gateway: str) -> list[str]:
	"""Unanswered requests on the events' bookings that were paid through `gateway`."""
	if not events:
		return []
	request = frappe.qb.DocType(REQUEST)
	booking = frappe.qb.DocType("Event Booking")
	payment = frappe.qb.DocType("Event Payment")
	paid_through_gateway = (
		frappe.qb.from_(payment)
		.select(payment.reference_docname)
		.where(
			(payment.reference_doctype == "Event Booking")
			& (payment.payment_received == 1)
			& (payment.payment_gateway == gateway)
		)
	)
	return (
		frappe.qb.from_(request)
		.join(booking)
		.on(booking.name == request.booking)
		.select(request.name)
		.where(
			(request.docstatus == 0)
			& (request.status == "In Review")
			& booking.event.isin([str(event) for event in events])
			& booking.name.isin(paid_through_gateway)
		)
	).run(pluck=True)


def linked_refund(request: str, for_update: bool = False) -> frappe._dict | None:
	"""The refund still holding money that answering this request raised."""
	return frappe.db.get_value(
		"Event Booking Refund",
		{"cancellation_request": request, "status": ("in", COMMITTED_STATUSES)},
		["name", "status", "amount"],
		as_dict=True,
		for_update=for_update,
	)


def requested_tickets(request: str) -> list[str]:
	return frappe.get_all(
		"Ticket Cancellation Item",
		filters={"parenttype": REQUEST, "parent": request},
		pluck="ticket",
		order_by="idx asc",
	)


def open_request_of(booking: str, for_update: bool = False) -> OpenCancellationRequest | None:
	row = frappe.db.get_value(
		REQUEST,
		{"booking": booking, "docstatus": 0, "status": "In Review"},
		["name", "creation", "cancel_full_booking"],
		as_dict=True,
		for_update=for_update,
	)
	if not row:
		return None
	refund = linked_refund(row.name)
	return OpenCancellationRequest(
		name=row.name,
		asked_on=row.creation,
		full_booking=bool(row.cancel_full_booking),
		tickets=[] if row.cancel_full_booking else requested_tickets(row.name),
		refund_in_progress=bool(refund) and refund.status == "Initiated",
	)


class CancellationAnswerer:
	"""Declines or accepts one cancellation request of the event."""

	def __init__(self, event: str, request: str):
		ensure_refund_access(event)
		booking = frappe.db.get_value(REQUEST, request, "booking")
		if not booking or str(frappe.db.get_value("Event Booking", booking, "event")) != str(event):
			CancellationRequestNotFound.throw()
		self.booking = frappe.get_doc("Event Booking", booking)
		if not refunds_offered(self.booking):
			RefundsNotOffered.throw()
		self.payment = self.booking.find_received_payment()
		self._lock_booking()
		# Locked last, in the order a settling refund takes these rows.
		self.request = frappe.get_doc(REQUEST, request, for_update=True)
		if self.request.docstatus != 0 or self.request.status != "In Review":
			CancellationAlreadyAnswered.throw()

	def _lock_booking(self) -> None:
		if self.payment:
			self.booking.lock_for_refund(self.payment.payment_request)
		else:
			frappe.db.get_value("Event Booking", self.booking.name, "name", for_update=True)

	def answer(self, accept: bool, without_refund: bool = False) -> CancellationAnswer:
		refund = linked_refund(self.request.name, for_update=True)
		if refund and (refund.status == "Initiated" or not accept):
			RefundOnItsWay.throw()
		if not accept:
			return self.decline()
		# Refunded already, but its tickets could not be cancelled then.
		if refund:
			self.limit_to_refund(refund.name)
			return self.cancel("refunded", flt(refund.amount), refund.status)
		return self.accept(without_refund)

	def limit_to_refund(self, refund: str) -> None:
		self.request.limit_to(frappe.get_doc("Event Booking Refund", refund).ticket_names())

	def accept(self, without_refund: bool) -> CancellationAnswer:
		summary = self.booking.refund_summary(for_update=True)
		if free := self.free_tickets(summary["tickets"]):
			self.request.limit_to(free)
			return self.cancel("cancelled")
		reason = refund_refusal(self.booking, self.payment, summary["remaining"])
		if not reason:
			return self.refund(summary)
		# The caller may have been shown a refund that has since become impossible.
		if not without_refund:
			RefundUnavailable.throw(reason=reason)
		return self.cancel("cancelled")

	def refund(self, summary: dict) -> CancellationAnswer:
		tickets = self.tickets_to_refund(summary["tickets"])
		if not tickets:
			NothingRefundable.throw()
		amount = self.amount_of(tickets, summary["remaining"])
		status = self.booking.issue_refund(
			amount, [ticket["ticket"] for ticket in tickets], cancellation_request=self.request.name
		)
		return self.answered("refunded", amount, status)

	def tickets_to_refund(self, refundable: list[dict]) -> list[dict]:
		if self.request.cancel_full_booking:
			return refundable
		asked = {row.ticket for row in self.request.tickets}
		return [ticket for ticket in refundable if ticket["ticket"] in asked]

	def free_tickets(self, refundable: list[dict]) -> list[str]:
		"""The asked tickets of a paid booking when none of them cost anything, else none."""
		tickets = self.tickets_to_refund(refundable)
		if not flt(self.booking.total_amount) or any(ticket["amount"] for ticket in tickets):
			return []
		return [ticket["ticket"] for ticket in tickets]

	def amount_of(self, tickets: list[dict], remaining: float) -> float:
		precision = self.booking.precision("total_amount")
		# Every ticket at once is all that is left: per-ticket shares can round a paisa off.
		every_ticket = len(tickets) == frappe.db.count("Event Ticket", {"booking": self.booking.name})
		shares = sum(ticket["amount"] for ticket in tickets)
		return flt(remaining if every_ticket else min(shares, remaining), precision)

	def decline(self) -> CancellationAnswer:
		self.request.status = "Rejected"
		self.request.save(ignore_permissions=True)
		return self.answered("declined")

	def cancel(self, outcome: str, amount: float = 0, refund_status: str | None = None) -> CancellationAnswer:
		self.request.status = "Accepted"
		self.request.flags.ignore_permissions = True
		self.request.submit()
		return self.answered(outcome, amount, refund_status)

	def answered(
		self, outcome: str, amount: float = 0, refund_status: str | None = None
	) -> CancellationAnswer:
		return CancellationAnswer(
			name=self.request.name, outcome=outcome, amount=amount, refund_status=refund_status
		)
