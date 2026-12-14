import frappe
from frappe.query_builder.functions import Count, Date, Sum
from frappe.utils import flt

from buzz.api.booking.services import OFFLINE_PAYMENT_METHOD
from buzz.api.events.ticket_types import paid_bookings, revenue_by_currency
from buzz.api.transactions.schemas import (
	CurrencySummary,
	DailyRevenue,
	PaymentMethodTotal,
	PendingVerification,
	TransactionSummary,
)
from buzz.api.transactions.services import (
	VERIFICATION_PENDING,
	ensure_transactions_access,
)


def transaction_summary(event: str) -> TransactionSummary:
	ensure_transactions_access(event)
	event = str(event)
	currencies = currency_summaries(event)
	return TransactionSummary(
		currencies=currencies,
		pending_verification=pending_verification(event),
		by_payment_method=totals_by_payment_method(event) if currencies else [],
		daily=daily_revenue(event) if currencies else [],
	)


def currency_summaries(event: str) -> list[CurrencySummary]:
	summaries = []
	for revenue in revenue_by_currency(event):
		net = flt(revenue.collected) - flt(revenue.refunded)
		average = flt(revenue.collected) / revenue.bookings if revenue.bookings else 0
		summaries.append(CurrencySummary(**revenue.model_dump(), net=net, average_order_value=average))
	return summaries


def daily_revenue(event: str) -> list[DailyRevenue]:
	"""Paid bookings by the day they were made; a later refund counts against that day."""
	booking = frappe.qb.DocType("Event Booking")
	day = Date(booking.creation)
	rows = (
		paid_bookings(event)
		.select(
			day.as_("date"),
			booking.currency,
			Sum(booking.total_amount).as_("collected"),
			Sum(booking.refunded_amount).as_("refunded"),
			Count(booking.name).as_("bookings"),
		)
		.groupby(day, booking.currency)
		.orderby(day)
	).run(as_dict=True)
	return [DailyRevenue(**row) for row in rows]


def pending_verification(event: str) -> list[PendingVerification]:
	booking = frappe.qb.DocType("Event Booking")
	rows = (
		frappe.qb.from_(booking)
		.select(
			booking.currency,
			Count(booking.name).as_("bookings"),
			Sum(booking.total_amount).as_("amount"),
		)
		.where(
			(booking.event == event)
			& (booking.docstatus == 0)
			& (booking.payment_status == VERIFICATION_PENDING)
			& (booking.total_amount > 0)
		)
		.groupby(booking.currency)
	).run(as_dict=True)
	return [PendingVerification(**row) for row in rows]


def totals_by_payment_method(event: str) -> list[PaymentMethodTotal]:
	"""Paid bookings by currency and the method that took the money."""
	booking = frappe.qb.DocType("Event Booking")
	bookings = (
		paid_bookings(event).select(
			booking.name,
			booking.currency,
			booking.payment_method,
			booking.offline_payment_method,
			booking.total_amount,
		)
	).run(as_dict=True)
	gateways = latest_payment_gateways(event)
	totals: dict[tuple, list] = {}
	for row in bookings:
		total = totals.setdefault((row.currency, payment_method_of(row, gateways.get(row.name))), [0, 0])
		total[0] += 1
		total[1] += row.total_amount
	rows = [
		PaymentMethodTotal(currency=currency, payment_method=method, bookings=count, amount=flt(amount))
		for (currency, method), (count, amount) in totals.items()
	]
	return sorted(rows, key=lambda row: (row.currency or "", -row.amount))


def latest_payment_gateways(event: str) -> dict[str, str | None]:
	"""The gateway of each paid booking's latest payment, blank when that payment has none."""
	booking = frappe.qb.DocType("Event Booking")
	payment = frappe.qb.DocType("Event Payment")
	rows = (
		frappe.qb.from_(payment)
		.select(payment.reference_docname, payment.payment_gateway)
		.where(
			(payment.reference_doctype == "Event Booking")
			& payment.reference_docname.isin(paid_bookings(event).select(booking.name))
		)
		.orderby(payment.creation)
		.orderby(payment.name)
	).run()
	return dict(rows)  # in creation order, so each booking keeps its latest payment


def payment_method_of(booking: frappe._dict, gateway: str | None) -> str | None:
	"""The offline method the buyer picked, else the gateway that was paid, else the booking's method."""
	if booking.payment_method == OFFLINE_PAYMENT_METHOD:
		return booking.offline_payment_method or booking.payment_method
	return gateway or booking.payment_method
