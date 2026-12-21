from typing import Any

import frappe
from frappe.email.doctype.email_account.email_account import EmailAccount
from frappe_factory_bot.frappe_factory_bot.base_factory import BaseFactory


class EmailAccountFactory(BaseFactory[EmailAccount]):
	"""An outgoing Email Account inserted without contacting SMTP."""

	doctype = "Email Account"

	@property
	def default_attributes(self) -> dict[str, Any]:
		suffix = frappe.generate_hash(length=8)
		return {
			"email_account_name": f"Test Email Account {suffix}",
			"email_id": f"sender-{suffix}@example.com",
			"enable_outgoing": 1,
			"default_outgoing": 0,
			"smtp_server": "smtp.example.com",
			"smtp_port": 587,
			"use_tls": 1,
			"always_use_account_email_id_as_sender": 1,
			"add_reply_to_header": 1,
			"password": "dummy-password",
		}
