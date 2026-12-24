"""Who an announcement reached, and what emails one person got for an event."""

import frappe

from buzz.api.email_log import services
from buzz.api.email_log.schemas import AnnouncementEmails, EmailLogItem


@frappe.whitelist()
def get_announcement_emails(
	doctype: str,
	name: str,
	status: str | None = None,
	search: str | None = None,
	page: int = 1,
	page_length: int = 50,
) -> AnnouncementEmails:
	"""An `Event Communication`'s or `Community Communication`'s totals and recipients."""
	return services.announcement_emails(doctype, name, status, search, page, page_length)


@frappe.whitelist()
def get_person_emails(doctype: str, name: str) -> list[EmailLogItem]:
	"""The event's latest emails to the person on a ticket, booking, proposal or sponsorship enquiry."""
	return services.person_emails(doctype, name)


@frappe.whitelist(allow_guest=True, methods=["GET"], rate_limit=None)  # nosemgrep: guest-whitelisted-method
def track_open() -> None:
	"""The invisible image in an email. Always answers with the image, whatever the link says."""
	services.track_open()
