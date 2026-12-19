# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

from frappe.model.document import Document
from frappe.utils import now_datetime


class BuzzSuppressedEmail(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		detail: DF.SmallText | None
		email: DF.Data
		reason: DF.Literal["Hard Bounce", "Spam Complaint", "Invalid Domain", "Manual"]
		source: DF.Data | None
		suppressed_at: DF.Datetime | None
	# end: auto-generated types

	def autoname(self):
		self.email = (self.email or "").strip().lower()
		self.name = self.email

	def validate(self):
		self.email = (self.email or "").strip().lower()
		if not self.suppressed_at:
			self.suppressed_at = now_datetime()
