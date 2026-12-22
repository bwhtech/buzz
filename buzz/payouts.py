import frappe
from bwh_payments import api as payments


def split_payments_enabled() -> bool:
	return bool(frappe.db.get_single_value("Buzz Settings", "enable_split_payments", cache=True))


def get_payout_splits(event: str, amount: float, currency: str, gateway: str) -> list[dict]:
	"""The team's share of a payment, or no splits when the payment is collected in full."""
	if not split_payments_enabled():
		return []
	team, opted_out = frappe.db.get_value("Buzz Event", event, ["team", "disable_split_payments"])
	if opted_out or not team or not payments.supports_splits(gateway, currency):
		return []
	account = payments.get_linked_account(gateway, "Buzz Team", team)
	if not account or frappe.db.get_value("Gateway Linked Account", account, "status") != "Active":
		return []

	settings = frappe.get_cached_doc("Buzz Settings")
	paid = payments.to_minor_units(amount, currency)
	# Half up, in minor units: float rounding would drift by a paisa.
	fee = (paid * round(settings.platform_fee_percent * 100) + 5000) // 10000
	share = payments.from_minor_units(paid - fee, currency)
	# The gateway would refuse the whole checkout over a share this small.
	if paid <= fee or not payments.supports_splits(gateway, currency, share):
		return []
	return [
		{
			"linked_account": account,
			"amount": share,
			"hold_days": settings.payout_hold_days,
		}
	]
