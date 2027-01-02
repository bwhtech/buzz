import traceback
from functools import wraps

import frappe


def keep_details_out_of_logs(endpoint):
	"""For an endpoint that takes a payee's PAN and bank account as `details`.

	On an error Frappe logs the whole form, and in developer mode every local variable of the traceback.
	Sentry also gets the request's JSON. So both drop `details` first, and an unexpected error is logged here
	instead, by where it happened.
	"""

	@wraps(endpoint)
	def wrapper(*args, **kwargs):
		drop_details_from_request()
		try:
			return endpoint(*args, **kwargs)
		except Exception as error:
			error.skip_error_log = True
			if getattr(error, "http_status_code", 500) >= 500:
				log_without_values(error)
			raise

	return wrapper


def drop_details_from_request():
	frappe.form_dict.pop("details", None)
	# The parsed body is cached on the request, so this is the one a later reader gets.
	body = frappe.request.get_json(silent=True) if frappe.request else None
	if isinstance(body, dict):
		body.pop("details", None)


def log_without_values(error: Exception):
	"""Without the error's message, which can quote what the payee typed. Not `frappe.log_error`: it adds
	the traceback's local variables in developer mode."""
	frappe.get_doc(
		{
			"doctype": "Error Log",
			"method": f"Payout details not submitted: {type(error).__name__}",
			"error": "".join(traceback.format_tb(error.__traceback__)),
		}
	).deferred_insert()
