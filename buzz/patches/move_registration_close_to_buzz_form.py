import frappe

from buzz.events.doctype.buzz_form.form_types import REGISTRATION_FORM_DOCTYPE


def execute():
	if not frappe.db.has_column("Buzz Event", "registrations_close_at"):
		return
	event = frappe.qb.DocType("Buzz Event")
	cutoffs = (
		frappe.qb.from_(event)
		.select(event.name, event.registrations_close_at)
		.where(event.registrations_close_at.isnotnull())
	).run(as_dict=True)
	for event in cutoffs:
		form = frappe.db.get_value(
			"Buzz Form", {"event": event.name, "form_doctype": REGISTRATION_FORM_DOCTYPE}
		)
		if not form:
			print(f"Buzz Event {event.name} has no registration form; cutoff not moved")
			continue
		frappe.db.set_value(
			"Buzz Form", form, "auto_close_at", event.registrations_close_at, update_modified=False
		)
