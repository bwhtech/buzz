import frappe

from buzz.api.notifications.schemas import Notification
from buzz.api.notifications.services import NotificationInbox, NotificationSettings
from buzz.notifications.kinds import DELIVERIES
from buzz.notifications.preferences import save_rule


@frappe.whitelist()
def get_notifications() -> list[Notification]:
	"""The session user's recent notifications, newest first."""
	return NotificationInbox(frappe.session.user).notifications()


@frappe.whitelist(methods=["POST"])
def mark_as_read(name: str) -> None:
	NotificationInbox(frappe.session.user).mark_as_read({"name": name})


@frappe.whitelist(methods=["POST"])
def mark_all_as_read() -> None:
	NotificationInbox(frappe.session.user).mark_as_read()


@frappe.whitelist()
def get_notification_rules(scope_doctype: str = "", scope_name: str = "") -> dict:
	"""The session user's rules on one team or event, or their global rules, with what each
	kind falls back to without them."""
	return NotificationSettings(frappe.session.user, scope_doctype, scope_name).as_dict()


@frappe.whitelist(methods=["POST"])
def set_rule(scope_doctype: str, scope_name: str, kind: str, delivery: str | None = None) -> None:
	"""Sets how the session user hears `kind` (or every kind, when empty) on the scope. No
	`delivery` removes the rule, so the wider scope applies."""
	delivery = delivery or None
	if delivery not in (*DELIVERIES, None):
		frappe.throw(frappe._("Unknown delivery: {0}").format(delivery))
	save_rule(frappe.session.user, scope_doctype, scope_name, kind, delivery)
