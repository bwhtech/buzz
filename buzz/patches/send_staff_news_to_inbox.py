import frappe

from buzz.notifications.preferences import save_rule
from buzz.permissions import HUMAN_MEMBER_FILTERS


def execute():
	"""Staff news stops emailing everyone at once. Each member, collaborator and System Manager
	gets a global inbox-only rule, and turns email back on where they want it."""
	for user in staff_users():
		if not frappe.db.exists("Buzz Notification Rule", {"user": user, "scope_doctype": "", "kind": ""}):
			save_rule(user, "", "", "", "inbox")


def staff_users() -> set[str]:
	members = frappe.get_all("Buzz Team Membership", filters=HUMAN_MEMBER_FILTERS, pluck="user")
	collaborators = frappe.get_all(
		"Buzz Event Collaborator", filters={"status": "Accepted", "user": ("is", "set")}, pluck="user"
	)
	managers = frappe.get_all(
		"Has Role", filters={"role": "System Manager", "parenttype": "User"}, pluck="parent"
	)
	enabled = set(frappe.get_all("User", filters={"enabled": 1, "name": ("!=", "Guest")}, pluck="name"))
	return (set(members) | set(collaborators) | set(managers)) & enabled
