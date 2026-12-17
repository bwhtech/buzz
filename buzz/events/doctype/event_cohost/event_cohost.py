# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class EventCoHost(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		communications_access: DF.Literal["", "View", "Edit"]
		details_access: DF.Literal["", "View", "Edit"]
		email: DF.Data | None
		guests_access: DF.Literal["", "View", "Edit"]
		host: DF.Link | None
		invite_key_hash: DF.Data | None
		invited_at: DF.Datetime | None
		invited_by: DF.Link | None
		parent: DF.Data
		parentfield: DF.Data
		parenttype: DF.Data
		payments_access: DF.Literal["", "View", "Edit"]
		sponsors_access: DF.Literal["", "View", "Edit"]
		status: DF.Literal["Accepted", "Pending", "Declined"]
		talks_access: DF.Literal["", "View", "Edit"]
		team: DF.Link | None
		ticketing_access: DF.Literal["", "View", "Edit"]
	# end: auto-generated types

	pass
