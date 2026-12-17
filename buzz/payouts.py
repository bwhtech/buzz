import frappe


def split_payments_enabled() -> bool:
	return bool(frappe.db.get_single_value("Buzz Settings", "enable_split_payments", cache=True))
