import json
from functools import cached_property

import frappe
from frappe import _, _lt

from buzz.api.exceptions import BuzzAPIError, NotPermitted
from buzz.api.tickets.exceptions import TransferWindowClosed


class SoldOut(BuzzAPIError):
	# ruleid: buzz-api-error-eager-translation
	title = _("Sold Out")
	# ok: buzz-api-error-eager-translation
	message = _lt("Tickets are sold out.")


def transfer():
	# ruleid: buzz-api-error-raised-not-thrown
	raise TransferWindowClosed()


def forbid():
	# ruleid: buzz-api-error-raised-not-thrown
	raise NotPermitted


def forbid_properly():
	# ok: buzz-api-error-raised-not-thrown
	NotPermitted.throw()
	# ok: buzz-api-error-raised-not-thrown
	raise frappe.ValidationError


class Booking:
	# ruleid: buzz-whitelisted-lifecycle-hook
	@frappe.whitelist()
	def after_insert(self) -> None:
		pass

	# ok: buzz-whitelisted-lifecycle-hook
	@frappe.whitelist(methods=["POST"])
	def approve_booking(self) -> None:
		self.save()

	# ruleid: buzz-api-cached-property
	@cached_property
	def event(self):
		return frappe.get_cached_doc("Buzz Event", self.event_id)

	# ok: buzz-api-cached-property
	@cached_property
	def mapping(self):
		return {}


def parse(payload: str):
	# ruleid: buzz-api-json-loads
	return json.loads(payload)


# ruleid: buzz-whitelisted-write-without-post
@frappe.whitelist()
def rename_event(event: str, title: str) -> None:
	frappe.db.set_value("Buzz Event", event, "title", title)


# ok: buzz-whitelisted-write-without-post
@frappe.whitelist(methods=["POST"])
def save_event(event: str) -> None:
	frappe.get_doc("Buzz Event", event).save()


# ruleid: buzz-whitelisted-missing-return-type
@frappe.whitelist()
def get_event(event: str):
	return frappe.get_doc("Buzz Event", event)


# ok: buzz-whitelisted-missing-return-type
@frappe.whitelist()
def get_title(event: str) -> str:
	return frappe.db.get_value("Buzz Event", event, "title")


from .exceptions import CouponExpired


def expire():
	# ruleid: buzz-api-error-raised-not-thrown
	raise CouponExpired(code="X")
