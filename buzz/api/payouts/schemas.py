from datetime import date, datetime

from buzz.api.events.schemas import CurrencyAmount
from buzz.api.schemas import APIResponse


class PayoutGateway(APIResponse):
	name: str
	# What the team accepts when it submits its details.
	terms_url: str | None
	privacy_url: str | None
	# This site's own policy, for the consent to pass the details on.
	site_privacy_url: str | None


class PayoutAccount(APIResponse):
	name: str
	gateway: str
	# Incomplete and Approved are Buzz's own: see `buzz.payouts.payout_status`.
	status: str
	bank_name: str | None
	bank_account_last4: str | None
	# What the gateway still needs from the team, as it words them.
	requirements: list[dict]


class PayoutDetails(APIResponse):
	"""Read from the gateway for the Owner to check. A field it does not return is None."""

	legal_name: str | None
	contact_name: str | None
	email: str | None
	phone: str | None
	beneficiary_name: str | None
	ifsc_code: str | None
	bank_account_last4: str | None


class BankBranch(APIResponse):
	bank: str
	branch: str


class RemovalEvent(APIResponse):
	name: str
	title: str
	is_published: bool
	start_date: date | None
	tickets_sold: int
	# Still to be paid out to the account, and when the first of it goes.
	money_on_hold: list[CurrencyAmount]
	hold_until: datetime | None
	open_requests: int


class RemovalImpact(APIResponse):
	# The events the removal closes.
	events: list[RemovalEvent]
	# Events it leaves open that still hold money or an open request.
	other_events: list[RemovalEvent]
	money_on_hold: list[CurrencyAmount]
	open_requests: int


class RemovalPreview(RemovalImpact):
	remove_at: datetime


class PayoutRemoval(RemovalImpact):
	name: str
	# Scheduled or Removed.
	status: str
	remove_at: datetime
	account: PayoutAccount
	# A new account in review, which replaces `account` once Active.
	next_account: PayoutAccount | None
