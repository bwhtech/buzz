import frappe
from bwh_payments import api as payments
from frappe import _
from frappe.utils import escape_html

from buzz.api.payouts.exceptions import (
	GatewayNotSplitCapable,
	NotTeamOwner,
	SplitPaymentsDisabled,
)
from buzz.api.payouts.schemas import PayoutAccount, PayoutDetails, PayoutGateway
from buzz.emails import notify_by_email
from buzz.payouts import split_payments_enabled
from buzz.permissions import team_role_of
from buzz.users import email_of

PAYEE_DOCTYPE = "Buzz Team"
ACCOUNT_FIELDS = ("name", "gateway", "status", "requirements")


def parse_details(details: dict | str) -> dict:
	"""Parse without letting a bad string reach a traceback: it may hold PAN or bank details."""
	try:
		return frappe.parse_json(details)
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
		return [
			PayoutGateway(
				name=gateway,
				terms_url=options[gateway].terms_url,
				privacy_url=options[gateway].privacy_url,
			)
			for gateway in get_split_gateways()
		]

	def account(self) -> PayoutAccount | None:
		name = payments.get_linked_account(self.gateway, PAYEE_DOCTYPE, self.team) or self.suspended_account()
		if not name:
			return None
		account = frappe.db.get_value(
			"Gateway Linked Account", name, (*ACCOUNT_FIELDS, "gateway_status"), as_dict=True
		)
		# The gateway refused the first submission, so nothing is in review.
		if account.gateway_status == payments.ONBOARDING_INCOMPLETE:
			account.status = "Incomplete"
		return self.respond(account)

	def suspended_account(self) -> str | None:
		"""`get_linked_account` leaves these out, but the team should see why it is not paid."""
		return frappe.db.get_value(
			"Gateway Linked Account",
			{
				"gateway": self.gateway,
				"ref_doctype": PAYEE_DOCTYPE,
				"ref_docname": self.team,
				"status": "Suspended",
			},
			order_by="creation desc",
		)

	def submit(self, details: dict | str) -> PayoutAccount:
		"""`details` go to the gateway and nowhere else, so nothing here logs or keeps them."""
		details = parse_details(details)
		try:
			account = payments.submit_linked_account(self.gateway, PAYEE_DOCTYPE, self.team, details)
		except Exception:
			# A failed submit may still have changed the bank account at the gateway. The request
			# rolls back on error, so the owners' email is committed before the error leaves.
			self.email_owners()
			frappe.db.commit()  # nosemgrep: frappe-manual-commit
			raise
		self.email_owners()
		return self.respond(account)

	def details(self) -> PayoutDetails | None:
		name = payments.get_linked_account(self.gateway, PAYEE_DOCTYPE, self.team)
		summary = payments.get_linked_account_summary(name) if name else None
		return PayoutDetails(**summary.model_dump()) if summary else None

	def refresh(self) -> PayoutAccount | None:
		name = payments.get_linked_account(self.gateway, PAYEE_DOCTYPE, self.team)
		return name and self.respond(payments.sync_linked_account(name))

	def respond(self, account) -> PayoutAccount:
		fields = {field: account.get(field) for field in ACCOUNT_FIELDS}
		return PayoutAccount(
			**{**fields, "requirements": frappe.parse_json(account.get("requirements") or "[]")}
		)

	def email_owners(self) -> None:
		owners = frappe.get_all(
			"Buzz Team Membership", {"team": self.team, "enabled": 1, "team_role": "Owner"}, pluck="user"
		)
		notify_by_email(
			title=_("Payout details changed"),
			message=_(
				"{0} submitted new payout details for {1}. If this was not you, contact support."
			).format(
				escape_html(frappe.session.user),
				escape_html(frappe.db.get_value("Buzz Team", self.team, "team_name")),
			),
			recipients=[email for user in owners if (email := email_of(user))],
		)
