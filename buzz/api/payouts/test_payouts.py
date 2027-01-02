from unittest.mock import patch

import frappe
from bwh_payments import api as payments
from bwh_payments import testing as payment_testing
from frappe.utils.error import log_error_snapshot
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from buzz.api.events import get_event_ticket_types
from buzz.api.payouts import (
	get_payout_account,
	get_payout_gateways,
	refresh_payout_account,
	submit_payout_account,
)
from buzz.api.payouts.exceptions import (
	ConsentMissing,
	GatewayNotSplitCapable,
	NotTeamOwner,
	SplitPaymentsDisabled,
)
from buzz.api.payouts.privacy import keep_details_out_of_logs
from buzz.api.payouts.schemas import BankBranch
from buzz.api.payouts.services import resolve_gateway
from buzz.payouts import get_team_payout_account
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	UserFactory,
)
from buzz.tests.test_payouts import SplitPaymentsTestCase

DETAILS = {
	"business_type": "trust",
	"business_category": "media_and_entertainment",
	"business_subcategory": "ticketing",
	"legal_name": "Asha Events Trust",
	"contact_name": "Asha",
	"email": "asha@example.com",
	"phone": "9876543210",
	"pan": "ABCTE1234F",
	"address": {"line1": "1 MG Road", "city": "Pune", "state": "MH", "postal_code": "411001"},
	"bank_account_number": "123456789012",
	"ifsc_code": "HDFC0000001",
	"beneficiary_name": "Asha Events Trust",
	"terms_accepted": True,
	"sharing_accepted": True,
}
SECRETS = ("ABCTE1234F", "123456789012", "HDFC0000001", "1 MG Road")


class PayoutApiTestCase(SplitPaymentsTestCase):
	"""Accounts outlive a test inside its class, so each test onboards its own team's Owner."""

	def setUp(self):
		super().setUp()
		self.set_split_settings(
			enable_split_payments=1,
			platform_fee_percent=10,
			payout_hold_days=2,
			default_payment_gateway=self.gateway,
		)
		self.team = BuzzTeamFactory.create_owned_by(self.owner).name
		self.enterContext(self.set_user(self.owner))
		# Submitting looks up the bank's name in a public directory.
		self.enterContext(patch("buzz.api.payouts.lookups.fetch", return_value=None))

	def endpoints(self) -> dict:
		return {
			"gateways": lambda: get_payout_gateways(self.team),
			"get": lambda: get_payout_account(self.team),
			"submit": lambda: submit_payout_account(self.team, DETAILS),
			"refresh": lambda: refresh_payout_account(self.team),
		}


class TestPayoutAccessRules(PayoutApiTestCase):
	def test_switch_off_refuses_every_endpoint(self):
		self.set_split_settings(enable_split_payments=0)

		for name, call in self.endpoints().items():
			with self.subTest(name), self.assertRaises(SplitPaymentsDisabled):
				call()

	def test_anyone_but_an_owner_is_refused(self):
		for team_role in ("Admin", "Manager", "Viewer", None):
			with self.set_user("Administrator"):
				user = UserFactory.create_once(f"payout-{team_role or 'outsider'}@example.com").name
				if team_role:
					BuzzTeamMembershipFactory.create(team=self.team, user=user, team_role=team_role)
			for name, call in self.endpoints().items():
				with (
					self.subTest(f"{team_role} {name}"),
					self.set_user(user),
					self.assertRaises(NotTeamOwner),
				):
					call()


class TestGatewayResolution(PayoutApiTestCase):
	def test_gateway_resolution(self):
		other_split = "Other Split Gateway"
		cases = (
			("the default is split-capable", self.gateway, [other_split, self.gateway], self.gateway),
			("the default cannot split", self.other_gateway, [self.gateway], self.gateway),
		)
		for label, default, split_gateways, expected in cases:
			with (
				self.subTest(label),
				patch("bwh_payments.api.get_split_gateways", return_value=split_gateways),
			):
				self.set_split_settings(default_payment_gateway=default)

				self.assertEqual(resolve_gateway(), expected)

	def test_a_team_onboards_on_each_split_gateway_separately(self):
		route_gateway = payment_testing.configure_route_test_gateway()
		# The other Razorpay test gateway shares the settings, so it splits here too.
		self.assertEqual(get_payout_gateways(self.team)[0].name, self.gateway)
		self.assertIn(route_gateway, [gateway.name for gateway in get_payout_gateways(self.team)])

		account = submit_payout_account(self.team, DETAILS, gateway=route_gateway)

		self.assertEqual((account.gateway, account.status), (route_gateway, "Pending"))
		self.assertEqual(get_payout_account(self.team, route_gateway).name, account.name)
		self.assertEqual(refresh_payout_account(self.team, route_gateway).name, account.name)
		self.assertIsNone(get_payout_account(self.team))

	def test_a_gateway_that_cannot_split_is_refused(self):
		for name, call in {
			"get": lambda: get_payout_account(self.team, self.other_gateway),
			"submit": lambda: submit_payout_account(self.team, DETAILS, self.other_gateway),
			"refresh": lambda: refresh_payout_account(self.team, self.other_gateway),
		}.items():
			with self.subTest(name), self.assertRaises(GatewayNotSplitCapable):
				call()

	def test_no_split_gateway_is_refused(self):
		with (
			patch("bwh_payments.api.get_split_gateways", return_value=[]),
			self.assertRaises(GatewayNotSplitCapable),
		):
			resolve_gateway()


class TestPayoutAccount(PayoutApiTestCase):
	def test_no_account_returns_none(self):
		self.assertIsNone(get_payout_account(self.team))
		self.assertIsNone(refresh_payout_account(self.team))

	def test_submit_creates_pending_and_emails_owners(self):
		account = submit_payout_account(self.team, DETAILS)

		self.assertEqual(
			(account.gateway, account.status, account.requirements), (self.gateway, "Pending", [])
		)
		self.assertEqual(get_payout_account(self.team).name, account.name)
		self.sendmail.assert_called_once()
		kwargs = self.sendmail.call_args.kwargs
		self.assertEqual(
			(kwargs["recipients"], kwargs["subject"]),
			(["payout-owner@example.com"], "Payout details changed"),
		)
		for secret in SECRETS:
			self.assertNotIn(secret, str(self.sendmail.call_args))

	def test_owners_hear_of_a_submit_the_gateway_refused(self):
		frappe.db.set_value("Buzz Team", self.team, "team_name", "<b>Asha</b>")
		payment_testing.StubPayUClient.fail_next_onboarding_call("bank")

		with self.assertRaises(frappe.ValidationError):
			submit_payout_account(self.team, DETAILS)

		self.sendmail.assert_called_once()
		self.assertIn("&lt;b&gt;Asha&lt;/b&gt;", self.sendmail.call_args.kwargs["args"]["message"])

	def test_the_refused_submit_email_is_committed_before_the_error_leaves(self):
		payment_testing.StubPayUClient.fail_next_onboarding_call("bank")
		calls = frappe._dict(commit_after_mail=False)
		self.sendmail.side_effect = lambda *args, **kwargs: calls.update(mailed=True)

		def commit():
			calls.commit_after_mail = calls.commit_after_mail or bool(calls.get("mailed"))

		with patch("frappe.db.commit", side_effect=commit), self.assertRaises(frappe.ValidationError):
			submit_payout_account(self.team, DETAILS)

		self.assertTrue(calls.commit_after_mail)

	def test_malformed_details_are_refused_without_echoing_them(self):
		with self.assertRaisesRegex(frappe.ValidationError, "not valid JSON") as error:
			submit_payout_account(self.team, '{"pan": "ABCTE1234F",')

		self.assertNotIn("ABCTE1234F", str(error.exception))
		self.assertIsNone(error.exception.__context__)

	def test_refresh_shows_requirements_then_active(self):
		mid = frappe.parse_json(
			frappe.db.get_value(
				"Gateway Linked Account", submit_payout_account(self.team, DETAILS).name, "gateway_reference"
			)
		)["mid"]

		payment_testing.StubPayUClient.set_sub_account(mid, False, None, [{"reason": "PAN name mismatch"}])
		needs_clarification = refresh_payout_account(self.team)
		payment_testing.StubPayUClient.set_sub_account(mid, True, "pg_key_1", [])
		active = refresh_payout_account(self.team)

		self.assertEqual(
			(needs_clarification.status, needs_clarification.requirements),
			("Needs Clarification", [{"reason": "PAN name mismatch"}]),
		)
		self.assertEqual((active.status, active.requirements), ("Active", []))

	def test_an_invalid_field_is_named(self):
		details = {key: value for key, value in DETAILS.items() if key != "ifsc_code"}

		with self.assertRaisesRegex(frappe.ValidationError, "ifsc_code") as error:
			submit_payout_account(self.team, details)

		self.assertIsNone(payments.get_linked_account(self.gateway, "Buzz Team", self.team))
		for secret in SECRETS:
			self.assertNotIn(secret, str(error.exception))

	def test_details_are_not_sent_without_consent(self):
		for answer in ({}, {"sharing_accepted": False}, {"sharing_accepted": "true"}):
			details = {key: value for key, value in DETAILS.items() if key != "sharing_accepted"}
			with self.subTest(answer), self.assertRaises(ConsentMissing):
				submit_payout_account(self.team, {**details, **answer})

		self.assertIsNone(payments.get_linked_account(self.gateway, "Buzz Team", self.team))
		self.assertEqual(payment_testing.StubPayUClient.created_children, [])

	def test_the_account_records_who_agreed(self):
		name = submit_payout_account(self.team, DETAILS).name

		self.assertEqual(frappe.db.get_value("Gateway Linked Account", name, "owner"), self.owner)

	def test_the_form_links_the_sites_own_privacy_policy(self):
		self.set_split_settings(privacy_policy_url="https://example.com/privacy")

		self.assertEqual(get_payout_gateways(self.team)[0].site_privacy_url, "https://example.com/privacy")

	def test_details_that_are_not_an_object_are_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "not valid JSON"):
			submit_payout_account(self.team, '["ABCTE1234F"]')

	def test_submit_keeps_only_the_bank_name_and_the_last_four_digits(self):
		with patch(
			"buzz.api.payouts.lookups.find_bank_branch",
			return_value=BankBranch(bank="HDFC Bank", branch="Pune"),
		):
			# A name from the browser is not trusted.
			submitted = submit_payout_account(self.team, {**DETAILS, "bank_name": "Another Bank"})
		account = get_payout_account(self.team)

		self.assertEqual((account.bank_name, account.bank_account_last4), ("HDFC Bank", "9012"))
		self.assertEqual(submitted, account)
		stored = frappe.as_json(frappe.get_doc("Gateway Linked Account", account.name))
		for secret in SECRETS:
			self.assertNotIn(secret, stored)

	def test_an_approved_account_that_cannot_be_paid_yet_is_not_in_review(self):
		name = submit_payout_account(self.team, DETAILS).name
		for gateway_status, expected in (
			(payments.COOLING_PERIOD, "Approved"),
			(payments.ONBOARDING_INCOMPLETE, "Incomplete"),
			("under_review", "Pending"),
		):
			with self.subTest(gateway_status):
				frappe.db.set_value("Gateway Linked Account", name, "gateway_status", gateway_status)

				self.assertEqual(get_payout_account(self.team).status, expected)
				self.assertEqual(get_team_payout_account(self.team, self.gateway).status, expected)


class TestPayoutPrivacy(PayoutApiTestCase):
	def test_the_rest_of_the_team_sees_the_status_and_no_account(self):
		with self.set_user("Administrator"):
			manager = UserFactory.create_once("payout-manager@example.com").name
			BuzzTeamMembershipFactory.create(team=self.team, user=manager, team_role="Manager")
			event = BuzzEventFactory.create(
				team=self.team, payment_gateways=[{"payment_gateway": self.gateway}]
			).name
			account = payment_testing.create_test_linked_account("Buzz Team", self.team, self.gateway)
			frappe.db.set_value(
				"Gateway Linked Account", account, {"bank_name": "HDFC Bank", "bank_account_last4": "9012"}
			)

		with self.set_user(manager):
			payload = get_event_ticket_types(str(event))

		self.assertEqual(
			payload.payouts.model_dump(),
			{
				"team": self.team,
				"gateway": self.gateway,
				"can_manage": False,
				"status": "Active",
				"paid_tickets_blocked": False,
				"removal": None,
			},
		)

	def test_a_failed_submit_logs_no_details(self):
		"""An unexpected error, handled as Frappe's request handler does, in developer mode where it logs most."""
		frappe.local.form_dict = frappe._dict(team=self.team, details=DETAILS)
		self.addCleanup(setattr, frappe.local, "form_dict", frappe._dict())
		logged = []

		with (
			patch.dict(frappe.local.conf, developer_mode=1),
			patch("bwh_payments.api.submit_linked_account", side_effect=RuntimeError(" ".join(SECRETS))),
			patch("frappe.model.document.Document.deferred_insert", autospec=True, side_effect=logged.append),
			self.assertLogs(frappe.logger(with_more_info=True), "ERROR") as file_log,
		):
			try:
				submit_payout_account(**frappe.form_dict)
			except RuntimeError as error:
				log_error_snapshot(error)
			# What any other line of this request's log carries.
			frappe.logger(with_more_info=True).error(f"Form: {frappe.form_dict}")

		self.assertEqual([log.doctype for log in logged], ["Error Log"])
		self.assertIn("RuntimeError", logged[0].method)
		for secret in SECRETS:
			self.assertNotIn(secret, frappe.as_json(logged[0]))
			self.assertNotIn(secret, str(file_log.output))

	def test_the_request_body_drops_the_details(self):
		"""Sentry reads the body again for any error logged while the request runs."""
		request = Request(
			EnvironBuilder(method="POST", json={"team": self.team, "details": DETAILS}).get_environ()
		)
		self.addCleanup(setattr, frappe.local, "request", getattr(frappe.local, "request", None))
		frappe.local.request = request

		received = keep_details_out_of_logs(lambda details: details)(DETAILS)

		self.assertEqual(received, DETAILS)
		self.assertEqual(request.json, {"team": self.team})

	def test_a_refusal_is_not_logged(self):
		payment_testing.StubPayUClient.fail_next_onboarding_call("bank")

		with (
			patch("frappe.model.document.Document.deferred_insert") as deferred_insert,
			self.assertRaises(frappe.ValidationError) as refused,
		):
			submit_payout_account(self.team, DETAILS)

		deferred_insert.assert_not_called()
		self.assertTrue(refused.exception.skip_error_log)
