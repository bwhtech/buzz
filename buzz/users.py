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


def users_by_email(emails, fields: tuple[str, ...] = ()) -> dict[str, frappe._dict]:
	"""The users with these addresses, keyed by lowercase email.

	Administrator and Guest never match: their addresses are placeholders anyone can type.
	"""
	if not emails:
		return {}
	rows = frappe.get_all(
		"User",
		filters={"email": ["in", list(emails)], "name": ["not in", frappe.STANDARD_USERS]},
		fields=["name", "email", *fields],
	)
	return {row.email.lower(): row for row in rows}


def user_full_name(user: str | None) -> str:
	"""Display name for one user from `User.full_name`, falling back to the user ID."""
	if not user:
		return ""
	return frappe.db.get_value("User", user, "full_name") or user


def user_full_names(users) -> dict[str, str]:
	"""Batch-load display names for `users`, falling back to the user ID when blank."""
	unique = list({user for user in users if user})
	if not unique:
		return {}
	rows = frappe.get_all("User", filters={"name": ["in", unique]}, fields=["name", "full_name"])
	return {row.name: row.full_name or row.name for row in rows}
