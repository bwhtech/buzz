import frappe
from bwh_payments import api as payments
from frappe import _
from frappe.utils import escape_html

from buzz.api.payouts import lookups
from buzz.api.payouts.exceptions import (
	ConsentMissing,
	GatewayNotSplitCapable,
	NotTeamOwner,
	SplitPaymentsDisabled,
)
from buzz.api.payouts.removal import RemovalReport, account_response
from buzz.api.payouts.schemas import (
	PayoutAccount,
	PayoutDetails,
	PayoutGateway,
	PayoutRemoval,
	RemovalPreview,
)
from buzz.events.doctype.payout_account_removal.exceptions import RemovalNotScheduled
from buzz.events.doctype.payout_account_removal.payout_account_removal import (
	PayoutAccountRemoval,
	active_account,
	lock_removal,
)
from buzz.payouts import (
	PAYEE_DOCTYPE,
	current_account_name,
	email_team_owners,
	get_team_payout_account,
	next_account_name,
	scheduled_removal,
	split_payments_enabled,
)
from buzz.permissions import team_role_of


def parse_details(details: dict | str) -> dict:
	"""Parse without letting a bad string reach a traceback: it may hold PAN or bank details."""
	try:
		if isinstance(parsed := frappe.parse_json(details), dict):
			return parsed
	except ValueError:
		pass
	frappe.throw(_("Payout details are not valid JSON."))


def get_split_gateways() -> list[str]:
	"""Where a team can onboard, the site's default gateway first. An account pays out only on its own
	gateway, so a team needs one on each gateway its events take payments through."""
	default = frappe.get_cached_value("Buzz Settings", "Buzz Settings", "default_payment_gateway")
	return sorted(payments.get_split_gateways(), key=lambda gateway: (gateway != default, gateway))


def resolve_gateway(gateway: str | None = None) -> str:
	split_gateways = get_split_gateways()
	if not split_gateways or (gateway and gateway not in split_gateways):
		GatewayNotSplitCapable.throw()
	return gateway or split_gateways[0]


class PayoutService:
	"""A team's payout account. Owner only: it decides where the team's money goes."""

	def __init__(self, team: str, gateway: str | None = None):
		if not split_payments_enabled():
			SplitPaymentsDisabled.throw()
		if team_role_of(frappe.session.user, team) != "Owner":
			NotTeamOwner.throw()
		self.team = team
		self.gateway = resolve_gateway(gateway)

	def gateways(self) -> list[PayoutGateway]:
		options = {option.name: option for option in payments.get_gateway_options()}
		site_privacy_url = frappe.get_cached_value("Buzz Settings", "Buzz Settings", "privacy_policy_url")
		return [
			PayoutGateway(
				name=gateway,
				terms_url=options[gateway].terms_url,
				privacy_url=options[gateway].privacy_url,
				site_privacy_url=site_privacy_url or None,
			)
			for gateway in get_split_gateways()
		]

	def account(self) -> PayoutAccount | None:
		account = get_team_payout_account(self.team, self.gateway)
		return account and account_response(account, account.status)

	def submit(self, details: dict | str) -> PayoutAccount:
		"""`details` go to `bwh_payments` and nowhere else, so nothing here logs or keeps them."""
		details = parse_details(details)
		# Buzz's own question, so the gateway app never sees it. The account's `owner` and `creation` say who
		# first agreed, and when.
		if details.pop("sharing_accepted", None) is not True:
			ConsentMissing.throw()
		details["bank_name"] = self.bank_name(details)
		# The account being removed is left alone: a new one takes over from it.
		removal = scheduled_removal(self.team, self.gateway)
		replaces = {"replaces": removal.account} if removal else {}
		try:
			account = payments.submit_linked_account(
				self.gateway, PAYEE_DOCTYPE, self.team, details, **replaces
			)
		except Exception:
			# A failed submit may still have changed the bank account at the gateway. The request
			# rolls back on error, so the owners' email is committed before the error leaves.
			self.email_owners()
			frappe.db.commit()  # nosemgrep: frappe-manual-commit
			raise
		self.email_owners()
		return account_response(account)

	def details(self) -> PayoutDetails | None:
		name = current_account_name(self.team, self.gateway)
		summary = payments.get_linked_account_summary(name) if name else None
		return PayoutDetails(**summary.model_dump()) if summary else None

	def refresh(self) -> PayoutAccount | None:
		# The one in review first: if it turns Active, it is the current one below.
		if removal := scheduled_removal(self.team, self.gateway):
			if new_account := next_account_name(self.team, self.gateway, removal.account):
				payments.sync_linked_account(new_account)
		if name := current_account_name(self.team, self.gateway):
			payments.sync_linked_account(name)
		return self.account()

	def removal_preview(self) -> RemovalPreview:
		return RemovalReport(self.team, self.gateway).preview(active_account(self.team, self.gateway))

	def removal(self) -> PayoutRemoval | None:
		return RemovalReport(self.team, self.gateway).current()

	def schedule_removal(self) -> PayoutRemoval:
		PayoutAccountRemoval.schedule(self.team, self.gateway)
		return self.removal()

	def cancel_removal(self) -> PayoutRemoval | None:
		self.locked_removal().call_off()
		return self.removal()

	def remove_now(self) -> PayoutRemoval | None:
		self.locked_removal().remove_now()
		return self.removal()

	def locked_removal(self) -> PayoutAccountRemoval:
		removal = scheduled_removal(self.team, self.gateway)
		if not removal:
			RemovalNotScheduled.throw()
		return lock_removal(removal.name)

	def bank_name(self, details: dict) -> str | None:
		branch = lookups.find_bank_branch(str(details.get("ifsc_code") or ""))
		return branch and branch.bank

	def email_owners(self) -> None:
		team_name = frappe.db.get_value("Buzz Team", self.team, "team_name")
		email_team_owners(
			self.team,
			_("Payout details changed"),
			_("{0} submitted new payout details for {1}. If this was not you, contact support.").format(
				escape_html(frappe.session.user), escape_html(team_name)
			),
		)
