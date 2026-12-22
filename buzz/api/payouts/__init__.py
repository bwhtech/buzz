import frappe
from frappe.rate_limiter import rate_limit

from buzz.api.payouts.schemas import PayoutAccount
from buzz.api.payouts.services import PayoutService


@frappe.whitelist(methods=["GET"])
def get_payout_gateways(team: str) -> list[str]:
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
