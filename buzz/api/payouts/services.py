import frappe
from bwh_payments import api as payments
from frappe import _

from buzz.api.payouts.exceptions import (
	GatewayNotSplitCapable,
	GatewayRequired,
	NotTeamOwner,
	SplitPaymentsDisabled,
)
from buzz.api.payouts.schemas import PayoutAccount
from buzz.emails import notify_by_email
from buzz.payouts import split_payments_enabled
from buzz.permissions import team_role_of
from buzz.users import email_of

PAYEE_DOCTYPE = "Buzz Team"


def resolve_gateway(gateway: str | None) -> str:
	"""The split gateway to onboard on: the one asked for, else the default, else the only one."""
	split_gateways = payments.get_split_gateways()
	if gateway:
		if gateway not in split_gateways:
			GatewayNotSplitCapable.throw()
		return gateway
	default = frappe.get_cached_value("Buzz Settings", "Buzz Settings", "default_payment_gateway")
	if default in split_gateways:
		return default
	if len(split_gateways) == 1:
		return split_gateways[0]
	if not split_gateways:
		GatewayNotSplitCapable.throw()
	GatewayRequired.throw(gateways=", ".join(split_gateways))


class PayoutService:
	"""A team's payout account. Owner only: it decides where the team's money goes."""

	def __init__(self, team: str, gateway: str | None = None):
		if not split_payments_enabled():
			SplitPaymentsDisabled.throw()
		if team_role_of(frappe.session.user, team) != "Owner":
			NotTeamOwner.throw()
		self.team = team
		self.gateway = resolve_gateway(gateway)

	def account(self) -> PayoutAccount | None:
		return self.respond(payments.get_linked_account(self.gateway, PAYEE_DOCTYPE, self.team))

	def submit(self, details: dict | str) -> PayoutAccount:
		"""`details` go to the gateway and nowhere else, so nothing here logs or keeps them."""
		account = payments.submit_linked_account(
			self.gateway, PAYEE_DOCTYPE, self.team, frappe.parse_json(details)
		)
		self.email_owners()
		return self.respond(account.name)

	def refresh(self) -> PayoutAccount | None:
		name = payments.get_linked_account(self.gateway, PAYEE_DOCTYPE, self.team)
		return self.respond(name and payments.sync_linked_account(name).name)

	def respond(self, name: str | None) -> PayoutAccount | None:
		if not name:
			return None
		account = frappe.db.get_value(
			"Gateway Linked Account", name, ["name", "gateway", "status", "requirements"], as_dict=True
		)
		return PayoutAccount(**{**account, "requirements": frappe.parse_json(account.requirements or "[]")})

	def email_owners(self) -> None:
		owners = frappe.get_all(
			"Buzz Team Membership", {"team": self.team, "enabled": 1, "team_role": "Owner"}, pluck="user"
		)
		notify_by_email(
			title=_("Payout details changed"),
			message=_("{0} changed the payout details of {1}. If this was not you, contact support.").format(
				frappe.session.user, frappe.db.get_value("Buzz Team", self.team, "team_name")
			),
			recipients=[email for user in owners if (email := email_of(user))],
		)
