# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import add_days, now_datetime

from buzz.email_log import RETENTION_DAYS, keep_totals
from buzz.permissions import as_sql, is_unrestricted


class BuzzEmailLog(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		email_queue: DF.Data | None
		error: DF.SmallText | None
		event: DF.Link | None
		name: DF.Int | None
		opened_at: DF.Datetime | None
		recipient: DF.Data
		reference_doctype: DF.Link
		reference_name: DF.DynamicLink
		status: DF.Literal["Queued", "Failed", "Sent", "Delivered", "Bounced", "Spam"]
		subject: DF.Data | None
	# end: auto-generated types

	@staticmethod
	def clear_old_logs(days: int = RETENTION_DAYS) -> None:
		"""Run daily by Frappe's Log Settings. Announcements keep the totals of what goes."""
		cutoff = add_days(now_datetime(), -days)
		keep_totals(cutoff)
		frappe.db.delete("Buzz Email Log", {"creation": ("<", cutoff)})


def on_doctype_update():
	frappe.db.add_index("Buzz Email Log", ["event", "recipient"])


# Organizers read logs through `buzz.api.email_log`, which checks the section each email belongs to.
def get_permission_query_conditions(user: str | None = None, **kwargs) -> str | None:
	if is_unrestricted(user or frappe.session.user):
		return None
	return as_sql(frappe.qb.DocType("Buzz Email Log").name.isnull())


def has_permission(doc, ptype: str = "read", user: str | None = None, **kwargs) -> bool:
	return is_unrestricted(user or frappe.session.user)
