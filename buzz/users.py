"""Frappe v17 gives new users random IDs, so a user ID is never an address.

Users made before v17 keep their email as ID. Use frappe.utils' helpers for the rest:
`get_user_by_email`, `get_email_addresses`, `get_user_display_id`, `get_mail_sender`.
"""

import frappe
from frappe.utils import get_email_address


def email_of(user: str | None) -> str | None:
	"""A person's address, or None for no user, Administrator and Guest.

	Frappe's `get_email_address` reads an empty user as the session user, and the standard
	users' addresses are placeholders that no inbox answers.
	"""
	if not user or user in frappe.STANDARD_USERS:
		return None
	return get_email_address(user)
