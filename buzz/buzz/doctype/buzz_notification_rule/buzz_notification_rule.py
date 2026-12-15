import frappe
from frappe import _
from frappe.model.document import Document

from buzz.notifications.kinds import KINDS
from buzz.permissions import delegated_access, event_team_of, is_unrestricted, team_role_of

KEY_FIELDS = ("scope_doctype", "scope_name", "kind")


class BuzzNotificationRule(Document):
	"""How one user hears one kind of news, or every kind, on one team or event, or everywhere."""

	def before_validate(self):
		for field in KEY_FIELDS:
			self.set(field, str(self.get(field) or ""))

	def validate(self):
		if self.kind and self.kind not in KINDS:
			frappe.throw(_("Unknown notification kind: {0}").format(self.kind))
		if bool(self.scope_doctype) != bool(self.scope_name):
			frappe.throw(_("A rule needs both a scope and its name, or neither."))
		if self.scope_doctype and not is_staff(self.user, self.scope_doctype, self.scope_name):
			frappe.throw(_("You do not work on {0}.").format(self.scope_name), frappe.PermissionError)


def is_staff(user: str, scope_doctype: str, scope_name: str) -> bool:
	"""Whether `user` hears news about the team or event. Reading is not enough, since anyone
	reads a published event."""
	if scope_doctype == "Buzz Team":
		return bool(team_role_of(user, scope_name))
	if not frappe.db.exists("Buzz Event", scope_name):
		return False
	return (
		is_unrestricted(user)
		or bool(team_role_of(user, event_team_of(scope_name)))
		or any(delegated_access(user, scope_name).values())
	)


def on_doctype_update():
	frappe.db.add_unique("Buzz Notification Rule", ["user", *KEY_FIELDS])


def delete_rules(doc, method=None):
	"""Rules about a deleted team or event, or of a deleted user."""
	if doc.doctype == "User":
		frappe.db.delete("Buzz Notification Rule", {"user": doc.name})
	else:
		frappe.db.delete(
			"Buzz Notification Rule", {"scope_doctype": doc.doctype, "scope_name": str(doc.name)}
		)
