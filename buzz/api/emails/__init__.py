import frappe

from buzz.api.emails import services


@frappe.whitelist(allow_guest=True, methods=["POST"])  # nosemgrep: guest-whitelisted-method
def resend_webhook() -> dict:
	"""Receive Svix-signed Resend bounce and complaint webhooks."""
	return services.handle_resend_webhook()
