"""Which events a payout account removal stops from selling, and when they open again."""

import frappe

from buzz.api.booking.cache import invalidate_event_booking_cache
from buzz.payouts import shown_removal

DOCTYPE = "Payout Account Removal"


def events_to_close(team: str, gateway: str) -> list[frappe._dict]:
	"""The team's events that have not ended and are affected by losing the account on `gateway`."""
	# Imported here: the listing module reaches the event pages, which reach back into the doctypes.
	from buzz.www.events import TIME_FIELDS, has_ended

	events = frappe.get_all(
		"Buzz Event",
		filters={"team": team},
		fields=["name", "title", "is_published", "start_date", *TIME_FIELDS],
		order_by="start_date asc, start_time asc",
	)
	events = [event for event in events if not has_ended(event)]
	affected = affected_events([str(event.name) for event in events], gateway)
	return [event for event in events if str(event.name) in affected]


def affected_events(events: list[str], gateway: str) -> set[str]:
	"""Those that split payments, take them through `gateway` and sell something paid. Drafts count
	too, so publishing one later does not open sales."""
	if not events:
		return set()
	filters = {"name": ("in", events), "disable_split_payments": 0}
	splitting = {str(event) for event in frappe.get_all("Buzz Event", filters=filters, pluck="name")}
	return splitting & taking_payments_through(events, gateway) & selling_paid(events)


def taking_payments_through(events: list[str], gateway: str) -> set[str]:
	"""An event without gateways of its own takes payments through the site's default."""
	filters = {"parenttype": "Buzz Event", "parent": ("in", events)}
	rows = frappe.get_all("Event Payment Gateway", filters=filters, fields=["parent", "payment_gateway"])
	own = {str(row.parent) for row in rows}
	using = {str(row.parent) for row in rows if row.payment_gateway == gateway}
	default = frappe.get_cached_value("Buzz Settings", "Buzz Settings", "default_payment_gateway")
	return using | (set(events) - own if default == gateway else set())


def selling_paid(events: list[str]) -> set[str]:
	"""Events with a published ticket type or an enabled add-on priced above zero."""
	return paid_ticket_events(events) | paid_add_on_events(events)


def paid_ticket_events(events: list[str]) -> set[str]:
	ticket_type = frappe.qb.DocType("Event Ticket Type")
	price = frappe.qb.DocType("Buzz Price")
	rows = (
		frappe.qb.from_(ticket_type)
		.join(price)
		.on((price.parent == ticket_type.name) & (price.parenttype == "Event Ticket Type"))
		.select(ticket_type.event)
		.distinct()
		.where(ticket_type.event.isin(events) & (ticket_type.is_published == 1) & (price.price > 0))
	).run(pluck=True)
	return {str(event) for event in rows}


def paid_add_on_events(events: list[str]) -> set[str]:
	filters = {"event": ("in", events), "enabled": 1, "price": (">", 0)}
	return {str(event) for event in frappe.get_all("Ticket Add-on", filters=filters, pluck="event")}


def close_events(removal):
	"""An event another removal already closed keeps pointing at that one."""
	for event in events_to_close(removal.team, removal.gateway):
		if not frappe.db.get_value("Buzz Event", event.name, "payout_removal"):
			link_event(event.name, removal.name)


def reopen_events(removals: list[str], team: str):
	"""Open the events these removals closed, unless another removal of the team still stops them."""
	for event in frappe.get_all("Buzz Event", {"payout_removal": ("in", removals)}, pluck="name"):
		link_event(event, None)
	filters = {"team": team, "status": ("!=", "Cancelled")}
	gateways = frappe.get_all(DOCTYPE, filters=filters, pluck="gateway")
	for removal in stopping_removals(team, set(gateways)):
		close_events(removal)


def stopping_removals(team: str, gateways: set[str]) -> list[frappe._dict]:
	"""Those still stopping sales: Scheduled, or Removed with no Active account since."""
	found = []
	for gateway in sorted(gateways):
		if removal := shown_removal(team, gateway):
			found.append(frappe._dict(name=removal.name, team=team, gateway=gateway))
	return found


def settle_event(event: str):
	"""Close or open the event to match the team's removals. One that has ended is never closed."""
	rows = team_removals(event)
	if not rows:
		return
	team, linked = rows[0].team, rows[0].payout_removal
	gateways = {row.gateway for row in rows if row.gateway}
	if not (linked or gateways):
		return
	removal = removal_affecting(str(event), team, gateways, linked)
	if removal != linked and (linked or not event_has_ended(event)):
		link_event(event, removal)


def team_removals(event: str) -> list[frappe._dict]:
	"""The event with the gateway of each removal its team has not cancelled. One query."""
	event_table = frappe.qb.DocType("Buzz Event")
	removal = frappe.qb.DocType(DOCTYPE)
	return (
		frappe.qb.from_(event_table)
		.left_join(removal)
		.on((removal.team == event_table.team) & (removal.status != "Cancelled"))
		.select(event_table.team, event_table.payout_removal, removal.gateway)
		.distinct()
		.where(event_table.name == event)
	).run(as_dict=True)


def removal_affecting(event: str, team: str, gateways: set[str], linked: str | None) -> str | None:
	"""The removal that should close the event, keeping the one it already points at if it can."""
	names = [
		removal.name
		for removal in stopping_removals(team, gateways)
		if affected_events([event], removal.gateway)
	]
	return linked if linked in names else next(iter(names), None)


def event_has_ended(event: str) -> bool:
	from buzz.www.events import TIME_FIELDS, has_ended

	fields = ["start_date", *TIME_FIELDS]
	return has_ended(frappe.db.get_value("Buzz Event", event, fields, as_dict=True))


def settle_saved_event(event, method=None):
	"""`doc_events` of Buzz Event: its gateways or its split opt-out may have changed."""
	settle_event(event.name)


def settle_sold_event(doc, method=None):
	"""`doc_events` of what an event sells: ticket types and add-ons."""
	settle_event(doc.event)


def link_event(event: str, removal: str | None):
	# `modified` stays, so an organiser with the event open can still save it.
	frappe.db.set_value("Buzz Event", event, "payout_removal", removal, update_modified=False)
	frappe.clear_document_cache("Buzz Event", str(event))
	invalidate_event_booking_cache(event)
