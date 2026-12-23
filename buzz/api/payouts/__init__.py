import frappe
from frappe.rate_limiter import rate_limit

from buzz.api.payouts import lookups
from buzz.api.payouts.schemas import (
	BankBranch,
	PayoutAccount,
	PayoutDetails,
	PayoutGateway,
	PinCodeArea,
)
from buzz.api.payouts.services import PayoutService


@frappe.whitelist(methods=["GET"])
def get_payout_gateways(team: str) -> list[PayoutGateway]:
	return PayoutService(team).gateways()


# Without `gateway`, each of these works on the first of `get_payout_gateways`.
@frappe.whitelist(methods=["GET"])
def get_payout_account(team: str, gateway: str | None = None) -> PayoutAccount | None:
	return PayoutService(team, gateway).account()


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=10, seconds=3600)
def submit_payout_account(team: str, details: dict | str, gateway: str | None = None) -> PayoutAccount:
	return PayoutService(team, gateway).submit(details)


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=60, seconds=3600)
def refresh_payout_account(team: str, gateway: str | None = None) -> PayoutAccount | None:
	return PayoutService(team, gateway).refresh()


@frappe.whitelist(methods=["GET"])
@rate_limit(limit=60, seconds=3600)
def get_payout_details(team: str, gateway: str | None = None) -> PayoutDetails | None:
	return PayoutService(team, gateway).details()


@frappe.whitelist(methods=["GET"])
@rate_limit(limit=60, seconds=60)
def get_bank_branch(ifsc: str) -> BankBranch | None:
	return lookups.find_bank_branch(ifsc)


@frappe.whitelist(methods=["GET"])
@rate_limit(limit=60, seconds=60)
def get_pin_code_area(pin_code: str) -> PinCodeArea | None:
	return lookups.find_pin_code_area(pin_code)
