from frappe.utils import flt

from buzz.api.events.services import titles_of
from buzz.api.transactions.cancellations import open_request_of
from buzz.api.transactions.eligibility import (
	ensure_refund_access,
	payment_refusal,
	refund_refusal,
	refunds_offered,
	splits_of,
)
from buzz.api.transactions.exceptions import CannotRefund, RefundsNotOffered, RequestAwaitingAnswer
from buzz.api.transactions.schemas import RefundableTicket, RefundResult, TransactionRefunding
from buzz.api.transactions.services import transaction_booking


def refund_transaction(event: str, booking: str, amount: float, tickets=None) -> RefundResult:
	ensure_refund_access(event)
	doc = transaction_booking(event, booking)
	if not refunds_offered(doc):
		RefundsNotOffered.throw()
	payment = doc.find_received_payment()
	if payment:
		# Held before the splits are read, so a payout cannot slip in between.
		doc.lock_for_refund(payment.payment_request)
	if refusal := payment_refusal(payment):
		CannotRefund.throw(reason=refusal)
	# A refund beside the buyer's request would leave that request open.
	if open_request_of(doc.name, for_update=True):
		RequestAwaitingAnswer.throw()
	return RefundResult(status=doc.issue_refund(amount, tickets))


def refund_by(payment) -> str | None:
	splits = splits_of(payment.payment_request) if payment else []
	holds = [split.hold_until for split in splits if split.status != "Settled" and split.hold_until]
	return min(holds, default=None)


def refundable_tickets(tickets: list[dict]) -> list[RefundableTicket]:
	titles = titles_of("Event Ticket Type", {ticket["ticket_type"] for ticket in tickets})
	return [
		RefundableTicket(
			**ticket | {"ticket_type": titles.get(str(ticket["ticket_type"])) or ticket["ticket_type"]}
		)
		for ticket in tickets
	]


def refunding_details(booking) -> TransactionRefunding:
	summary = booking.get_refund_summary()
	payment = booking.find_received_payment()
	reason = refund_refusal(booking, payment, summary["remaining"])
	return TransactionRefunding(
		can_refund=not reason,
		reason=reason,
		remaining=flt(summary["remaining"], booking.precision("total_amount")),
		refund_by=None if reason else refund_by(payment),
		tickets=refundable_tickets(summary["tickets"]),
		cancellation_request=open_request_of(booking.name),
	)
