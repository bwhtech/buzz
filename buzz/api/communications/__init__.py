from datetime import datetime

import frappe

from buzz.api.communications import services
from buzz.api.communications.schemas import (
	CommunicationItem,
	EventCommunicationsResponse,
	RecipientCount,
)


@frappe.whitelist()
def get_event_communications(event: str) -> EventCommunicationsResponse:
	"""Everything sent for an event, newest first, with what the composer needs to offer."""
	return services.event_communications(event)


@frappe.whitelist()
def count_recipients(event: str, audience: str, filters: str | None = None) -> RecipientCount:
	"""How many people a message with these recipients would reach right now.

	`filters` is a JSON list of `[field, operator, value]`, the same the audience's list page sends.
	"""
	return services.count_recipients(event, audience, filters)


@frappe.whitelist(methods=["POST"])
def send_communication(
	event: str,
	audience: str,
	message: str,
	subject: str = "",
	filters: str = "",
	scheduled_at: datetime | None = None,
) -> CommunicationItem:
	"""Queue a message to the audience now, or at `scheduled_at`."""
	return services.send_communication(event, audience, message, subject, filters, scheduled_at)


@frappe.whitelist(methods=["POST"])
def update_support_email(event: str, support_email: str) -> None:
	"""Set the reply-to address for the team the event belongs to. Owner/Admin only."""
	services.update_support_email(event, support_email)


# No rate limit: mail providers send every reader's one-click POST from a few shared IPs, and the
# signature is checked first.
# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET", "POST"], rate_limit=None)
def email_unsubscribe(
	event: str,
	email: str | None = None,
	doctype: str | None = None,
	name: str | None = None,
) -> None:
	"""Signed unsubscribe link and RFC 8058 one-click POST target for event communications."""
	from buzz.emails import verify_signed_query

	if not verify_signed_query(allow_post=True) or not email:
		return
	services.email_unsubscribe(event, email)
