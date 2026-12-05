# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_datetime, now_datetime


def is_team_event(team: str, event: str) -> bool:
	"""The team hosts, co-hosts, or lists (approved request) the event."""
	return bool(
		frappe.db.get_value("Buzz Event", event, "team") == team
		or frappe.db.exists(
			"Community Event Request", {"community": team, "event": event, "status": "Approved"}
		)
		or frappe.db.exists(
			"Event CoHost",
			{"parenttype": "Buzz Event", "parent": event, "team": team, "status": "Accepted"},
		)
	)


class CommunityCommunication(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		dedupe_key: DF.Data | None
		event: DF.Link | None
		exclude_registered: DF.Check
		message: DF.TextEditor
		recipient_count: DF.Int
		scheduled_at: DF.Datetime | None
		sent_at: DF.Datetime | None
		status: DF.Literal["Scheduled", "Sending", "Sent", "Cancelled", "Failed"]
		subject: DF.Data
		team: DF.Link
		trigger_type: DF.Literal["Manual", "Event Published", "Event Approved", "Event Reminder", "Digest"]
	# end: auto-generated types

	def validate(self):
		# MariaDB's UNIQUE index allows many NULLs but only one "".
		self.dedupe_key = (self.dedupe_key or "").strip() or None
		if self.event and not is_team_event(self.team, str(self.event)):
			frappe.throw(_("This event is not hosted or listed by this community."))

	def after_insert(self):
		if self.status == "Scheduled" and (
			not self.scheduled_at or get_datetime(self.scheduled_at) <= now_datetime()
		):
			from buzz.api.community_communications.dispatcher import dispatch_communication

			frappe.enqueue(
				dispatch_communication,
				name=self.name,
				enqueue_after_commit=True,
				now=frappe.in_test,
			)


def on_doctype_update():
	frappe.db.add_index("Community Communication", ["status", "scheduled_at"])
