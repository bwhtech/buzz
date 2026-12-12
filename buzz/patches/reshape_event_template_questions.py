import frappe

from buzz.events.doctype.buzz_form.form_types import ATTENDEE_FORM_DOCTYPE, REGISTRATION_FORM_DOCTYPE


def execute():
	"""Name each template question's form; templates do not copy offline payment methods."""
	if not frappe.db.has_column("Event Template Custom Field", "applied_to"):
		return
	frappe.db.delete("Event Template Custom Field", {"applied_to": "Offline Payment Form"})
	field = frappe.qb.DocType("Event Template Custom Field")
	without_form = field.form_doctype.isnull() | (field.form_doctype == "")
	for applied_to, form_doctype in (
		("Booking", REGISTRATION_FORM_DOCTYPE),
		("Ticket", ATTENDEE_FORM_DOCTYPE),
		("Custom Form", field.custom_form_doctype),
	):
		(
			frappe.qb.update(field)
			.set(field.form_doctype, form_doctype)
			.where((field.applied_to == applied_to) & without_form)
		).run()
