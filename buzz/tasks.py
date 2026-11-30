import frappe
from frappe import _
from frappe.utils import formatdate, today

from buzz.api.booking.cache import invalidate_event_booking_cache


def unpublish_ticket_types_after_last_date():
	# Without "is set", frappe compares an empty date as 0001-01-01, which is always past.
	filters = [
		["is_published", "=", 1],
		["auto_unpublish_after", "is", "set"],
		["auto_unpublish_after", "<", today()],
	]
	rows = frappe.get_all(
		"Event Ticket Type", filters=filters, fields=["name", "event", "auto_unpublish_after"]
	)
	if not rows:
		return
	frappe.db.set_value(
		"Event Ticket Type",
		{"name": ("in", [row.name for row in rows])},
		"is_published",
		False,
	)
	for row in rows:
		frappe.clear_document_cache("Event Ticket Type", str(row.name))
		note_sales_closed(row)
	for event_id in {str(row.event) for row in rows if row.event}:
		invalidate_event_booking_cache(event_id)


def note_sales_closed(row) -> None:
	"""db.set_value records no version, so the timeline would not show why the ticket type closed."""
	message = _("Unpublished automatically: sales closed after {0}").format(
		formatdate(row.auto_unpublish_after)
	)
	frappe.get_doc("Event Ticket Type", row.name).add_comment("Info", message)
