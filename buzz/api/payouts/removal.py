"""What a payout account removal stops and what it waits for. Read only: no gateway call, no lock,
and no query per event."""

from collections import Counter, defaultdict

import frappe
from bwh_payments import api as payments
from frappe.query_builder.functions import Count
from frappe.utils import now_datetime

from buzz.api.events.schemas import CurrencyAmount
from buzz.api.payouts.schemas import PayoutAccount, PayoutRemoval, RemovalEvent, RemovalPreview
from buzz.api.transactions.cancellations import open_cancellation_requests
from buzz.events.doctype.payout_account_removal.closing import events_to_close
from buzz.events.doctype.payout_account_removal.payout_account_removal import removal_time
from buzz.payouts import next_account_name, payout_status, shown_removal

ACCOUNT_FIELDS = (
	"name",
	"gateway",
	"status",
	"gateway_status",
	"requirements",
	"bank_name",
	"bank_account_last4",
)
EVENT_FIELDS = ("name", "title", "is_published", "start_date")
EVENT_ORDER = "start_date asc, start_time asc"


def account_response(account, status: str | None = None) -> PayoutAccount:
	"""Pass `status` when the row already carries Buzz's own reading of it."""
	return PayoutAccount(
		name=account.name,
		gateway=account.gateway,
		status=status or payout_status(account),
		bank_name=account.bank_name,
		bank_account_last4=account.bank_account_last4,
		requirements=frappe.parse_json(account.requirements or "[]"),
	)


def stored_account(name: str) -> PayoutAccount:
	return account_response(frappe.db.get_value("Gateway Linked Account", name, ACCOUNT_FIELDS, as_dict=True))


class RemovalReport:
	def __init__(self, team: str, gateway: str):
		self.team = team
		self.gateway = gateway

	def preview(self, account: str) -> RemovalPreview:
		closing = events_to_close(self.team, self.gateway)
		return RemovalPreview(remove_at=removal_time(now_datetime()), **self.impact(account, closing))

	def current(self) -> PayoutRemoval | None:
		removal = shown_removal(self.team, self.gateway)
		if not removal:
			return None
		new_account = next_account_name(self.team, self.gateway, removal.account)
		return PayoutRemoval(
			name=removal.name,
			status=removal.status,
			remove_at=removal.remove_at,
			account=stored_account(removal.account),
			next_account=stored_account(new_account) if new_account else None,
			**self.impact(removal.account, self.events_closed_by(removal.name)),
		)

	def events_closed_by(self, removal: str) -> list[frappe._dict]:
		filters = {"payout_removal": removal}
		return frappe.get_all("Buzz Event", filters=filters, fields=EVENT_FIELDS, order_by=EVENT_ORDER)

	def impact(self, account: str, closed: list[frappe._dict]) -> dict:
		splits = payments.get_unpaid_splits(account)
		money = money_by_event(splits)
		requests = self.requests_by_event()
		closed_names = {str(event.name) for event in closed}
		others = self.events_named((money.keys() | requests.keys()) - closed_names)
		sold = tickets_sold([str(event.name) for event in [*closed, *others]])
		rows = [event_row(event, sold, money, requests) for event in [*closed, *others]]
		return {
			"events": rows[: len(closed)],
			"other_events": rows[len(closed) :],
			"money_on_hold": totals(splits),
			"open_requests": sum(requests.values()),
		}

	def events_named(self, names: set[str]) -> list[frappe._dict]:
		if not names:
			return []
		filters = {"name": ("in", list(names)), "team": self.team}
		return frappe.get_all("Buzz Event", filters=filters, fields=EVENT_FIELDS, order_by=EVENT_ORDER)

	def requests_by_event(self) -> Counter:
		events = frappe.get_all("Buzz Event", {"team": self.team}, pluck="name")
		requests = open_cancellation_requests(events, self.gateway)
		if not requests:
			return Counter()
		request = frappe.qb.DocType("Ticket Cancellation Request")
		booking = frappe.qb.DocType("Event Booking")
		rows = (
			frappe.qb.from_(request)
			.join(booking)
			.on(booking.name == request.booking)
			.select(booking.event)
			.where(request.name.isin(requests))
		).run(pluck=True)
		return Counter(str(event) for event in rows)


def money_by_event(splits: list) -> dict[str, list]:
	"""Unpaid splits under the event of what was paid for."""
	events = {}
	for doctype in {split.ref_doctype for split in splits}:
		names = [split.ref_docname for split in splits if split.ref_doctype == doctype]
		rows = frappe.get_all(doctype, {"name": ("in", names)}, ["name", "event"])
		events.update({(doctype, str(row.name)): str(row.event) for row in rows})
	by_event = defaultdict(list)
	for split in splits:
		if event := events.get((split.ref_doctype, split.ref_docname)):
			by_event[event].append(split)
	return by_event


def totals(splits: list) -> list[CurrencyAmount]:
	minor = Counter()
	for split in splits:
		minor[split.currency] += payments.to_minor_units(split.amount, split.currency)
	return [
		CurrencyAmount(currency=currency, amount=payments.from_minor_units(amount, currency))
		for currency, amount in sorted(minor.items())
	]


def tickets_sold(events: list[str]) -> dict[str, int]:
	if not events:
		return {}
	ticket = frappe.qb.DocType("Event Ticket")
	rows = (
		frappe.qb.from_(ticket)
		.select(ticket.event, Count(ticket.name))
		.where(ticket.event.isin(events) & (ticket.docstatus == 1))
		.groupby(ticket.event)
	).run()
	return {str(event): count for event, count in rows}


def event_row(event, sold: dict, money: dict, requests: Counter) -> RemovalEvent:
	name = str(event.name)
	splits = money.get(name, [])
	return RemovalEvent(
		name=name,
		title=event.title,
		is_published=bool(event.is_published),
		start_date=event.start_date,
		tickets_sold=sold.get(name, 0),
		money_on_hold=totals(splits),
		hold_until=min((split.hold_until for split in splits), default=None),
		open_requests=requests[name],
	)
