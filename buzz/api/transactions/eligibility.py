import frappe
from frappe import _
from frappe.utils import flt

from buzz.api.events.exceptions import CannotManageEvent
from buzz.api.events.services import get_event_doc
from buzz.payouts import split_payments_enabled
from buzz.permissions import is_unrestricted, transactions_allows


def may_refund(event: str) -> bool:
	return transactions_allows(event, "write")


def ensure_refund_access(event: str) -> None:
	get_event_doc(event)
	if not may_refund(event):
		CannotManageEvent.throw()


def splits_of(payment_request: str) -> list[frappe._dict]:
	return frappe.get_all(
		"Gateway Payment Split",
		filters={"parenttype": "Gateway Payment Request", "parent": payment_request},
		fields=["status", "hold_until"],
	)


def refunds_offered(booking) -> bool:
	"""With split payments off, a site only handles refunds of money it has split."""
	if split_payments_enabled():
		return True
	payment = booking.find_received_payment()
	return bool(payment and splits_of(payment.payment_request))


def payment_refusal(payment) -> str | None:
	"""Why the session user cannot send this payment back, whatever the amount."""
	if not payment:
		return _("No online payment was received for this booking.")
	splits = splits_of(payment.payment_request)
	if any(split.status == "Settled" for split in splits):
		return _("This money is already in your bank account. Refund the buyer directly.")
	# A team only returns money while its own share of it is still on hold.
	on_hold = any(split.status != "Failed" for split in splits)
	if not on_hold and not is_unrestricted(frappe.session.user):
		return _("The site collected this payment in full, so your team cannot refund it.")


def refund_refusal(booking, payment, remaining: float) -> str | None:
	if refusal := payment_refusal(payment):
		return refusal
	if flt(remaining, booking.precision("total_amount")) <= 0:
		return _("There is nothing left to refund on this booking.")
