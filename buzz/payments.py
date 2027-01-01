import frappe
from bwh_payments import api as payments
from frappe import _, _lt
from frappe.utils import flt, get_email_address
from frappe.utils.caching import redis_cache

from buzz.api.exceptions import BuzzAPIError
from buzz.payouts import get_payout_splits, has_usable_account, shown_removal, split_payments_enabled

# Their checkout needs the shopper's phone number.
GATEWAYS_NEEDING_PHONE = ("PayU Gateway Settings",)

# An enquiry still open for its applicant to pay for.
PAYABLE_ENQUIRY_STATUSES = ("Approval Pending", "Payment Pending")


def get_payment_gateways_for_event(event: str | int, event_doc=None) -> list[str]:
	"""Get the event's own payment gateways, or the site default when it has none.

	Only enabled gateways are returned, so a gateway switched off in bwh_payments is never offered.
	"""
	if event_doc is not None:
		gateways = [row.payment_gateway for row in event_doc.payment_gateways]
	else:
		gateways = frappe.get_all(
			"Event Payment Gateway",
			filters={"parent": event, "parenttype": "Buzz Event"},
			pluck="payment_gateway",
		)
	if not gateways:
		default = frappe.get_cached_value("Buzz Settings", "Buzz Settings", "default_payment_gateway")
		gateways = [default] if default else []
	if not gateways:
		return []
	enabled = set(payments.get_payment_gateways())
	return [gateway for gateway in gateways if gateway in enabled]


class PayoutsNotSetUp(BuzzAPIError):
	title = _lt("Set Up Payouts")
	message = _lt("Set up payouts before you sell paid tickets.")


def paid_tickets_blocked(event_doc) -> bool:
	"""Whether a split gateway of the event has no account to pay the team's share into."""
	if not split_payments_enabled() or event_doc.disable_split_payments or not event_doc.team:
		return False
	split_gateways = payments.get_split_gateways()
	gateways = get_payment_gateways_for_event(str(event_doc.name), event_doc=event_doc)
	return any(
		not has_usable_account(event_doc.team, gateway) for gateway in gateways if gateway in split_gateways
	)


def payouts_removed(event: str | int) -> bool:
	"""Whether a gateway of the event no longer has an account to pay the team into. Also true once the
	event stops selling, as a guest approved earlier may still hold a payment link."""
	team, opted_out = frappe.db.get_value("Buzz Event", event, ["team", "disable_split_payments"])
	if not split_payments_enabled() or opted_out or not team:
		return False
	removals = (shown_removal(team, gateway) for gateway in get_payment_gateways_for_event(str(event)))
	return any(removal and removal.status == "Removed" for removal in removals)


def is_paid(prices: list) -> bool:
	return any(flt(row.price) > 0 for row in prices)


@redis_cache(ttl=3600)
def get_gateways_needing_phone() -> list[str]:
	return frappe.get_all(
		"Payment Gateway Profile",
		filters={"enabled": 1, "gateway_settings": ("in", GATEWAYS_NEEDING_PHONE)},
		pluck="name",
	)


def clear_payment_gateway_caches(*args, **kwargs) -> None:
	get_gateways_needing_phone.clear_cache()


def resolve_payment_gateway(event: str, payment_gateway: str | None) -> str:
	"""The gateway the client picked, as long as the event takes payments through it."""
	gateways = get_payment_gateways_for_event(event)
	if not gateways:
		frappe.throw(_("No payment gateway configured for this event"))
	if payment_gateway and payment_gateway not in gateways:
		frappe.throw(_("{0} is not a payment gateway for this event").format(payment_gateway))
	return payment_gateway or gateways[0]


def get_payment_link_for_booking(
	booking_id: str, redirect_to: str = "/events", payment_gateway: str | None = None
) -> str:
	booking_doc = frappe.get_cached_doc("Event Booking", booking_id)
	if payouts_removed(booking_doc.event):
		# Imported here: the booking API imports this module.
		from buzz.api.booking.exceptions import PaymentsClosed

		PaymentsClosed.throw()
	payment_gateway = resolve_payment_gateway(booking_doc.event, payment_gateway)
	return get_payment_link(
		"Event Booking",
		booking_id,
		booking_doc.total_amount,
		booking_doc.currency,
		payment_gateway,
		redirect_to=redirect_to,
		customer=get_buyer_details(booking_doc),
		event=booking_doc.event,
	)


def get_payment_link_for_sponsorship(
	sponsorship_enquiry: str,
	sponsorship_tier: str,
	redirect_to: str = "/events",
	payment_gateway: str | None = None,
	currency: str | None = None,
) -> str:
	# Read fresh: the status is what gates a second payment, and `db_set` leaves the cache stale.
	enquiry = frappe.db.get_value(
		"Sponsorship Enquiry", sponsorship_enquiry, ["event", "status"], as_dict=True
	)
	tier_doc = frappe.get_cached_doc("Sponsorship Tier", sponsorship_tier)
	if str(tier_doc.event) != str(enquiry.event):
		frappe.throw(_("This sponsorship tier is not offered for this event."))
	if enquiry.status not in PAYABLE_ENQUIRY_STATUSES:
		frappe.throw(_("This sponsorship enquiry is not open for payment."))
	if not tier_doc.enabled:
		frappe.throw(_("This sponsorship tier is no longer available."))
	payment_gateway = resolve_payment_gateway(tier_doc.event, payment_gateway)
	price = tier_doc.price_for(currency)
	frappe.db.set_value(
		"Sponsorship Enquiry", sponsorship_enquiry, "tier", sponsorship_tier
	)  # TODO: rethink later

	return get_payment_link(
		"Sponsorship Enquiry",
		sponsorship_enquiry,
		price.price,
		price.currency,
		payment_gateway,
		redirect_to,
		event=tier_doc.event,
	)


def get_payment_link(
	reference_doctype: str,
	reference_docname: str,
	amount: float,
	currency: str,
	payment_gateway: str,
	redirect_to: str = "/events",
	customer: dict | None = None,
	event: str | None = None,
) -> str:
	"""Open a checkout and return its URL. bwh_payments brings the shopper back to `redirect_to`.

	With `event`, the event team's share is split off when the payout settings allow it.
	"""
	payments.validate_currency(payment_gateway, currency)
	payment = record_payment(reference_doctype, reference_docname, amount, currency, payment_gateway)
	splits = event and get_payout_splits(event, amount, currency, payment_gateway)
	payment_request = payments.create_payment(
		reference_doctype,
		reference_docname,
		amount,
		currency,
		payment_gateway,
		redirect_to=redirect_to,
		# Left out when empty, so a site without splits calls bwh_payments exactly as before.
		**({"splits": splits} if splits else {}),
		**(get_customer_details() if customer is None else customer),
	)
	payment.db_set({"payment_request": payment_request.name, "order_id": payment_request.order_ref})
	return payment_request.order_url


def get_buyer_details(booking) -> dict:
	"""The buyer on the booking, who may be a guest with no session. PayU needs their email and phone."""
	forenames, _separator, surname = (booking.buyer_name or "").partition(" ")
	return {
		"customer_email": booking.buyer_email,
		"customer_phone": booking.buyer_phone,
		"customer_forenames": forenames,
		"customer_surname": surname,
	}


def get_customer_details() -> dict:
	if frappe.session.user == "Guest":
		return {}
	first_name, last_name = frappe.get_cached_value("User", frappe.session.user, ["first_name", "last_name"])
	return {
		"customer_email": get_email_address(),
		"customer_forenames": first_name,
		"customer_surname": last_name,
	}


def record_payment(
	reference_doctype: str,
	reference_docname: str,
	amount: float,
	currency: str,
	payment_gateway: str | None = None,
):
	payment_doc = frappe.new_doc("Event Payment")
	payment_doc.update(
		{
			"user": frappe.session.user,
			"amount": amount,
			"currency": currency,
			"reference_doctype": reference_doctype,
			"reference_docname": reference_docname,
			"payment_gateway": payment_gateway,
		}
	)
	payment_doc.save(ignore_permissions=True)
	return payment_doc


def mark_payment_as_received(reference_doctype: str, reference_docname: str):
	"""Mark the Event Payment whose checkout bwh_payments has confirmed as received."""
	payment_request = frappe.db.get_value(
		"Gateway Payment Request",
		{"ref_doctype": reference_doctype, "ref_docname": reference_docname, "status": "Paid"},
		["name", "gateway_transaction_ref"],
		as_dict=True,
		order_by="creation desc",
	)
	if not payment_request:
		frappe.throw(_("No confirmed payment found for {0}").format(reference_docname))

	frappe.db.set_value(
		"Event Payment",
		{"payment_request": payment_request.name},
		{"payment_received": 1, "payment_id": payment_request.gateway_transaction_ref},
	)
