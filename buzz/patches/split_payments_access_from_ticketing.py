import frappe


def execute():
	"""Money moved out of the ticketing section, so existing collaborators keep what ticketing gave them."""
	collaborator = frappe.qb.DocType("Buzz Event Collaborator")
	(
		frappe.qb.update(collaborator)
		.set(collaborator.payments_access, collaborator.ticketing_access)
		.where(collaborator.ticketing_access.isin(["View", "Edit"]))
		.where(collaborator.payments_access.isnull() | (collaborator.payments_access == ""))
	).run()
