# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

from datetime import datetime, time, timedelta

import frappe
from bwh_payments import api as payments
from bwh_payments.bwh_payments.utils import fresh_named_lock
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html, format_datetime, now_datetime

from buzz.api.transactions.cancellations import open_cancellation_requests
from buzz.events.doctype.payout_account_removal import closing
from buzz.events.doctype.payout_account_removal.exceptions import (
	NoPayoutAccountToRemove,
	RemovalAlreadyScheduled,
	RemovalBlocked,
	RemovalNotScheduled,
)
from buzz.payouts import PAYEE_DOCTYPE, email_team_owners, next_account_name, scheduled_removal

DOCTYPE = "Payout Account Removal"
NOTICE = timedelta(days=7)
REMOVAL_HOUR = time(1)


def removal_time(scheduled_at: datetime) -> datetime:
	"""The first 1 AM, system time, at least seven full days after `scheduled_at`."""
	earliest = scheduled_at + NOTICE
	removal = datetime.combine(earliest.date(), REMOVAL_HOUR)
	return removal if removal >= earliest else removal + timedelta(days=1)


class PayoutAccountRemoval(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		account: DF.Link
		delay_notified: DF.Check
		gateway: DF.Link
		remove_at: DF.Datetime | None
		scheduled_by: DF.Link | None
		status: DF.Literal["Scheduled", "Cancelled", "Removed", "Replaced"]
		team: DF.Link
	# end: auto-generated types

	@classmethod
	def schedule(cls, team: str, gateway: str) -> "PayoutAccountRemoval":
		# Two clicks at once would each find nothing scheduled.
		with fresh_named_lock(f"buzz_payout_removal:{gateway}:{team}"):
			if scheduled_removal(team, gateway):
				RemovalAlreadyScheduled.throw()
			doc = frappe.new_doc(DOCTYPE, team=team, gateway=gateway, account=active_account(team, gateway))
			return doc.insert(ignore_permissions=True)

	def before_insert(self):
		self.status = "Scheduled"
		self.remove_at = removal_time(now_datetime())
		self.scheduled_by = frappe.session.user

	def after_insert(self):
		closing.close_events(self)
		self.tell_scheduled()

	def call_off(self):
		"""Keep the account. A new one still in review is dropped."""
		self.set_status("Cancelled")
		closing.reopen_events([self.name], self.team)
		if new_account := next_account_name(self.team, self.gateway, self.account):
			payments.remove_linked_account(new_account)
		self.tell_cancelled()

	def remove_now(self):
		if self.is_blocked():
			RemovalBlocked.throw()
		self.carry_out()

	def carry_out_or_postpone(self):
		if self.is_blocked():
			self.postpone()
		else:
			self.carry_out()

	def is_blocked(self) -> bool:
		"""Money still to be paid out, or a buyer waiting for an answer."""
		if payments.get_unpaid_splits(self.account):
			return True
		events = frappe.get_all("Buzz Event", {"team": self.team}, pluck="name")
		return bool(open_cancellation_requests(events, self.gateway))

	def carry_out(self):
		"""The events stay closed until a new account is Active."""
		payments.remove_linked_account(self.account)
		self.set_status("Removed")
		self.tell_removed()

	def postpone(self):
		"""Owners hear of a delay once, not every night."""
		if self.delay_notified:
			return
		self.db_set("delay_notified", 1)
		self.tell_delayed()

	def replace(self):
		self.set_status("Replaced")
		self.tell_replaced()

	def set_status(self, status: str):
		self.status = status
		self.save(ignore_permissions=True)

	def tell_scheduled(self):
		self.tell_owners(
			_("Payout account removal scheduled"),
			_(
				"The payout account of {0} will be removed on {1}. Registration is now closed for your "
				"upcoming events that sell paid tickets."
			),
		)

	def tell_cancelled(self):
		self.tell_owners(
			_("Payout account removal cancelled"),
			_(
				"The payout account of {0} will not be removed. Registration is no longer closed by "
				"the removal."
			),
		)

	def tell_delayed(self):
		self.tell_owners(
			_("Payout account removal delayed"),
			_(
				"We could not remove the payout account of {0} on {1}. Money is still to be paid out, "
				"or a cancellation request is open. We will try again every night."
			),
		)

	def tell_removed(self):
		self.tell_owners(
			_("Payout account removed"),
			_(
				"The payout account of {0} was removed. Registration stays closed for your events that "
				"sell paid tickets until a new payout account is active."
			),
		)

	def tell_replaced(self):
		self.tell_owners(
			_("Payout account replaced"),
			_(
				"The new payout account of {0} is active and has replaced the old one. Registration is "
				"no longer closed by the removal."
			),
		)

	def tell_owners(self, title: str, message: str):
		"""`message` takes the team's name, then the date and time of removal."""
		name = frappe.db.get_value("Buzz Team", self.team, "team_name")
		when = format_datetime(self.remove_at, "d MMMM yyyy, h:mm a")
		email_team_owners(self.team, title, message.format(escape_html(name), when))


def active_account(team: str, gateway: str) -> str:
	account = payments.get_linked_account(gateway, PAYEE_DOCTYPE, team)
	if not account or frappe.db.get_value("Gateway Linked Account", account, "status") != "Active":
		NoPayoutAccountToRemove.throw()
	return account


def lock_removal(name: str) -> PayoutAccountRemoval:
	"""Read under a row lock, so one cancelled or finished meanwhile is not acted on again."""
	doc = frappe.get_doc(DOCTYPE, name, for_update=True)
	if doc.status != "Scheduled":
		RemovalNotScheduled.throw()
	return doc


def remove_due_accounts():
	"""Nightly at 1 AM."""
	due = {"status": "Scheduled", "remove_at": ("<=", now_datetime())}
	for name in frappe.get_all(DOCTYPE, filters=due, pluck="name"):
		remove_due_account(name)


def remove_due_account(name: str):
	"""One removal's failure is logged and must not stop the others."""
	# A new transaction, so the checks see what was committed while earlier ones ran.
	frappe.db.commit()  # nosemgrep: frappe-manual-commit
	try:
		doc = frappe.get_doc(DOCTYPE, name, for_update=True)
		if doc.status == "Scheduled":
			doc.carry_out_or_postpone()
		frappe.db.commit()  # nosemgrep: frappe-manual-commit
	except Exception:
		# Not to a savepoint: a deadlock ends the transaction and its savepoints with it.
		frappe.db.rollback()
		frappe.log_error(
			title=f"Could not remove payout account: {name}",
			reference_doctype=DOCTYPE,
			reference_name=name,
		)
	frappe.db.commit()  # nosemgrep: frappe-manual-commit


def replace_if_still_scheduled(name: str):
	"""A cancel or a removal may have finished it while we waited for the lock."""
	doc = frappe.get_doc(DOCTYPE, name, for_update=True)
	if doc.status == "Scheduled":
		doc.replace()


def on_linked_account_update(account, method=None):
	"""A team's new account takes over from the one being removed, and sales open again."""
	if account.ref_doctype != PAYEE_DOCTYPE or account.status != "Active":
		return
	if not account.has_value_changed("status"):
		return
	payee = {"team": account.ref_docname, "gateway": account.gateway}
	scheduled = scheduled_removal(**payee)
	if scheduled and scheduled.account == account.name:
		return
	if scheduled:
		replace_if_still_scheduled(scheduled.name)
	if removals := frappe.get_all(DOCTYPE, filters=payee, pluck="name"):
		closing.reopen_events(removals, account.ref_docname)
