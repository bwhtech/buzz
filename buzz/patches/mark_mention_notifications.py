import frappe

from buzz.subscriptions import INBOX_ONLY_TYPE, MENTION_TYPE


def execute():
	"""Mentions had the inbox-only type, which now also holds notes a user reads in the inbox only."""
	log = frappe.qb.DocType("Notification Log")
	(
		frappe.qb.update(log)
		.set(log.type, MENTION_TYPE)
		.where((log.type == INBOX_ONLY_TYPE) & log.source_doctype.isnotnull() & (log.source_doctype != ""))
	).run()
