import frappe
from bwh_payments import api as payments

from buzz.emails import notify_by_email
from buzz.users import email_of

PAYEE_DOCTYPE = "Buzz Team"
ACCOUNT_FIELDS = (
	"name",
	"gateway",
	"status",
	"gateway_status",
	"requirements",
	"bank_name",
	"bank_account_last4",
)


def split_payments_enabled() -> bool:
	return bool(frappe.db.get_single_value("Buzz Settings", "enable_split_payments", cache=True))


def get_team_payout_account(team: str, gateway: str) -> frappe._dict | None:
	name = current_account_name(team, gateway) or get_suspended_account(team, gateway)
	if not name:
		return None
	account = frappe.db.get_value("Gateway Linked Account", name, ACCOUNT_FIELDS, as_dict=True)
	account.status = payout_status(account)
	return account


def current_account_name(team: str, gateway: str) -> str | None:
	"""While a removal waits, the account being removed, not the one in review to replace it."""
	if removal := scheduled_removal(team, gateway):
		return removal.account
	return payments.get_linked_account(gateway, PAYEE_DOCTYPE, team)


def next_account_name(team: str, gateway: str, removing: str) -> str | None:
	return payments.get_linked_account(gateway, PAYEE_DOCTYPE, team, exclude=removing)


def scheduled_removal(team: str, gateway: str) -> frappe._dict | None:
	return frappe.db.get_value(
		"Payout Account Removal",
		{"team": team, "gateway": gateway, "status": "Scheduled"},
		["name", "account"],
		as_dict=True,
	)


def shown_removal(team: str, gateway: str) -> frappe._dict | None:
	"""The Scheduled removal, or the last one carried out while no new account is Active."""
	removal = frappe.db.get_value(
		"Payout Account Removal",
		{"team": team, "gateway": gateway, "status": ("!=", "Cancelled")},
		["name", "account", "status", "remove_at"],
		as_dict=True,
		order_by="creation desc",
	)
	if not removal or removal.status == "Scheduled":
		return removal
	payee = {"gateway": gateway, "ref_doctype": PAYEE_DOCTYPE, "ref_docname": team, "status": "Active"}
	if removal.status == "Removed" and not frappe.db.exists("Gateway Linked Account", payee):
		return removal
	return None


def has_usable_account(team: str, gateway: str) -> bool:
	"""An Active account that is not on its way out."""
	payee = {"gateway": gateway, "ref_doctype": PAYEE_DOCTYPE, "ref_docname": team, "status": "Active"}
	account = frappe.db.get_value("Gateway Linked Account", payee)
	removing = {"account": account, "status": "Scheduled"}
	return bool(account) and not frappe.db.exists("Payout Account Removal", removing)


def email_team_owners(team: str, title: str, message: str) -> None:
	owners = frappe.get_all(
		"Buzz Team Membership", {"team": team, "enabled": 1, "team_role": "Owner"}, pluck="user"
	)
	recipients = [email for user in owners if (email := email_of(user))]
	notify_by_email(title=title, message=message, recipients=recipients)


def get_suspended_account(team: str, gateway: str) -> str | None:
	"""`get_linked_account` leaves these out, but the team should see why it is not paid."""
	return frappe.db.get_value(
		"Gateway Linked Account",
		{"gateway": gateway, "ref_doctype": "Buzz Team", "ref_docname": team, "status": "Suspended"},
		order_by="creation desc",
	)


def payout_status(account) -> str:
	"""The account's status, with the two kinds of Pending that a team should not read as "in review"."""
	if account.status != "Pending":
		return account.status
	# The gateway refused the first submission, so nothing is in review.
	if account.gateway_status == payments.ONBOARDING_INCOMPLETE:
		return "Incomplete"
	return "Approved" if account.gateway_status == payments.COOLING_PERIOD else "Pending"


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
