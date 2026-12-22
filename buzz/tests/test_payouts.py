import hashlib
from unittest.mock import patch

import frappe
from bwh_payments import api as payments
from bwh_payments import testing as payment_testing
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from buzz.payments import get_buyer_details, get_payment_link, get_payment_link_for_booking
from buzz.payouts import get_payout_splits
from buzz.tests.base_test_cases import make_payment_gateway
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	EventBookingFactory,
	EventTicketTypeFactory,
	SponsorshipEnquiryFactory,
	SponsorshipTierFactory,
	UserFactory,
)

TICKET_PRICE = 1000
SETTINGS = "Buzz Settings"


class SplitPaymentsTestCase(IntegrationTestCase):
	"""A team with a paid event on the in-memory split gateway. Switch and fee are set per test."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# Refunds and webhooks commit; held here so the class rollback still undoes them.
		cls.held_commits = payment_testing.without_commits()
		cls.held_commits.__enter__()
		cls.gateway = cls.configure_split_gateway()
		cls.owner = UserFactory.create_once("payout-owner@example.com").name
		cls.team = BuzzTeamFactory.create_owned_by(cls.owner).name
		cls.other_gateway = cls.configure_other_gateway()
		cls.event = BuzzEventFactory.create(
			team=cls.team,
			payment_gateways=[{"payment_gateway": cls.gateway}, {"payment_gateway": cls.other_gateway}],
		).name
		cls.ticket_type = EventTicketTypeFactory.create(
			event=cls.event, prices=[{"currency": "INR", "price": TICKET_PRICE}]
		).name

	@classmethod
	def configure_split_gateway(cls) -> str:
		return payment_testing.configure_split_test_gateway()

	@classmethod
	def configure_other_gateway(cls) -> str:
		"""A gateway that cannot split."""
		return make_payment_gateway()

	@classmethod
	def tearDownClass(cls):
		cls.held_commits.__exit__(None, None, None)
		super().tearDownClass()

	def setUp(self):
		self.enterContext(self.set_user("Administrator"))
		payment_testing.reset()
		self.sendmail = self.enterContext(patch("frappe.sendmail"))
		self.addCleanup(frappe.clear_document_cache, SETTINGS, SETTINGS)

	def set_split_settings(self, **values):
		"""Save Buzz Settings now and put the old values back when the test ends."""
		self.enterContext(self.change_settings(SETTINGS, **values))
		self.sendmail.reset_mock()

	def create_booking(self):
		return EventBookingFactory.create(
			event=self.event,
			buyer_name="Asha Rao",
			buyer_email="asha@example.com",
			buyer_phone="9876543210",
			attendees=[{"ticket_type": self.ticket_type, "first_name": "Asha", "email": "asha@example.com"}],
		)

	def check_out(self, booking, payment_gateway: str | None = None):
		"""Open the checkout. The event offers two gateways, and the order they come back in is not fixed."""
		return get_payment_link_for_booking(booking.name, payment_gateway=payment_gateway or self.gateway)

	def pay_for_booking(self, booking):
		"""The shopper pays, as on their return from the gateway. Returns the payment request."""
		self.check_out(booking)
		request = self.last_request(booking)
		payment_testing.pay(request.name)
		return request

	def refund_booking(self, booking, amount: float, status: str = "Processed"):
		payment_testing.set_next_refund_status("Pending")
		booking.refund(amount=amount)
		refund = frappe.get_last_doc("Event Booking Refund", {"booking": booking.name})
		payment_testing.send_refund_webhook(refund.gateway_refund, status)

	def create_active_account(self) -> str:
		account = payment_testing.create_test_linked_account("Buzz Team", self.team, self.gateway)
		# Frappe version-16 rolls back only after the whole class, and a team has one Active account.
		self.addCleanup(frappe.db.delete, "Gateway Linked Account", {"name": account})
		return account

	def last_request(self, booking):
		return frappe.get_last_doc("Gateway Payment Request", {"ref_docname": booking.name})

	def splits_of(self, request) -> list:
		return frappe.get_all(
			"Gateway Payment Split",
			filters={"parent": request.name},
			fields=["linked_account", "amount", "hold_days", "status"],
		)

	def given_back(self, request) -> float:
		"""What the team has paid back through Processed refunds, as the refunds record it."""
		rows = frappe.get_all(
			"Gateway Refund", {"payment_request": request.name, "status": "Processed"}, pluck="split_refunds"
		)
		minor = sum(share["amount_minor"] for row in rows for share in frappe.parse_json(row or "[]"))
		return payments.from_minor_units(minor, "INR")


class TestSwitchOff(SplitPaymentsTestCase):
	def test_checkout_sends_no_splits_and_the_same_form(self):
		self.create_active_account()
		booking = self.create_booking()

		self.check_out(booking)

		request = self.last_request(booking)
		_url, form = request.get_gateway_settings().build_checkout_form(request)
		self.assertEqual(len(request.splits), 0)
		self.assertEqual(
			set(form),
			{"key", "txnid", "amount", "productinfo", "firstname", "email", "phone", "hash", "surl", "furl"},
		)
		signed = [form[name] for name in ("key", "txnid", "amount", "productinfo", "firstname", "email")]
		expected = "|".join([*signed, *[""] * 10, "bwh_payments_test_salt"])
		self.assertEqual(form["hash"], hashlib.sha512(expected.encode()).hexdigest())

	def test_checkout_calls_create_payment_exactly_as_before(self):
		self.create_active_account()
		booking = self.create_booking()

		with patch("buzz.payments.payments.create_payment", wraps=payments.create_payment) as create_payment:
			self.check_out(booking)

		create_payment.assert_called_once_with(
			"Event Booking",
			booking.name,
			booking.total_amount,
			"INR",
			self.gateway,
			redirect_to="/events",
			**get_buyer_details(booking),
		)

	def test_settings_save_without_split_checks_when_off(self):
		with patch("bwh_payments.api.get_split_gateways", return_value=[]):
			self.set_split_settings(enable_split_payments=0, platform_fee_percent=None, payout_hold_days=None)

	def test_switch_on_needs_a_split_gateway(self):
		with (
			patch("bwh_payments.api.get_split_gateways", return_value=[]),
			self.assertRaises(frappe.ValidationError),
		):
			self.set_split_settings(enable_split_payments=1, platform_fee_percent=10, payout_hold_days=2)

	def test_fee_and_hold_bounds(self):
		cases = (
			("fee -1", {"platform_fee_percent": -1}, True),
			("fee 101", {"platform_fee_percent": 101}, True),
			("fee missing", {"platform_fee_percent": None}, True),
			("hold -1", {"payout_hold_days": -1}, True),
			("hold missing", {"payout_hold_days": None}, True),
			("fee 0", {"platform_fee_percent": 0}, False),
			("fee 100", {"platform_fee_percent": 100}, False),
			("hold 0", {"payout_hold_days": 0}, False),
		)
		for label, values, refused in cases:
			with self.subTest(label):
				values = {
					"enable_split_payments": 1,
					"platform_fee_percent": 10,
					"payout_hold_days": 2,
					**values,
				}
				if refused:
					with self.assertRaises(frappe.ValidationError):
						self.set_split_settings(**values)
				else:
					self.set_split_settings(**values)

	def test_every_split_field_change_emails_system_users(self):
		admin = self.make_system_user()
		switched_on = {"enable_split_payments": 1, "platform_fee_percent": 12.5, "payout_hold_days": 2}
		cases = (
			("switch on", {"enable_split_payments": 0}, "enable_split_payments", 1),
			("switch off", switched_on, "enable_split_payments", 0),
			("fee", switched_on, "platform_fee_percent", 15.5),
			("hold", switched_on, "payout_hold_days", 7),
		)
		for label, before, field, after in cases:
			with self.subTest(label):
				self.set_split_settings(**before)
				settings = frappe.get_doc(SETTINGS)
				old = settings.get(field)

				settings.set(field, after)
				settings.save(ignore_permissions=True)

				self.sendmail.assert_called_once()
				kwargs = self.sendmail.call_args.kwargs
				message = kwargs["args"]["message"]
				self.assertIn(admin, kwargs["recipients"])
				self.assertIn(frappe.db.get_value("User", "Administrator", "email"), kwargs["recipients"])
				self.assertIn(frappe.get_meta(SETTINGS).get_label(field), message)
				self.assertIn(str(old), message)
				self.assertIn(str(after), message)
				self.assertIn(frappe.session.user, message)
				self.set_split_settings(**before)

	def test_fee_and_hold_changes_while_off_send_nothing(self):
		self.make_system_user()
		self.set_split_settings(enable_split_payments=0, platform_fee_percent=10, payout_hold_days=2)

		settings = frappe.get_doc(SETTINGS)
		settings.update({"platform_fee_percent": 20, "payout_hold_days": 5})
		settings.save(ignore_permissions=True)

		self.sendmail.assert_not_called()

	def test_a_copied_event_does_not_carry_the_opt_out(self):
		self.assertTrue(frappe.get_meta("Buzz Event").get_field("disable_split_payments").no_copy)

	def test_a_save_without_split_changes_sends_nothing(self):
		self.make_system_user()
		self.set_split_settings(enable_split_payments=1, platform_fee_percent=10, payout_hold_days=2)

		settings = frappe.get_doc(SETTINGS)
		settings.support_email = "help@example.com"
		settings.save(ignore_permissions=True)

		self.sendmail.assert_not_called()

	def test_only_a_system_manager_sets_the_event_opt_out(self):
		frappe.get_doc("User", self.owner).add_roles("Event Manager")

		for user, expected in ((self.owner, 0), ("Administrator", 1)):
			with self.subTest(user), self.set_user(user):
				event = frappe.get_doc("Buzz Event", self.event)
				event.disable_split_payments = 1
				event.save()

				self.assertEqual(
					frappe.db.get_value("Buzz Event", self.event, "disable_split_payments"), expected
				)
				frappe.db.set_value("Buzz Event", self.event, "disable_split_payments", 0)

	def test_the_event_opt_out_is_refused_even_without_permission_checks(self):
		with self.set_user(self.owner):
			event = frappe.get_doc("Buzz Event", self.event)
			event.disable_split_payments = 1

			with self.assertRaises(frappe.PermissionError):
				event.save(ignore_permissions=True)

	def make_system_user(self) -> str:
		user = UserFactory.create_once("split-admin@example.com")
		frappe.db.set_value("User", user.name, {"user_type": "System User", "enabled": 1})
		return user.email


class TestPayoutSplits(SplitPaymentsTestCase):
	def setUp(self):
		super().setUp()
		self.set_split_settings(enable_split_payments=1, platform_fee_percent=10, payout_hold_days=2)
		self.account = self.create_active_account()

	def test_a_booking_on_the_split_gateway_splits_the_payee_share(self):
		booking = self.create_booking()

		self.check_out(booking)

		(split,) = self.splits_of(self.last_request(booking))
		self.assertEqual((split.linked_account, split.amount, split.hold_days), (self.account, 900, 2))

	def test_a_non_split_gateway_collects_in_full(self):
		booking = self.create_booking()

		self.check_out(booking, self.other_gateway)

		self.assertEqual(self.splits_of(self.last_request(booking)), [])

	def test_the_event_opt_out_collects_in_full(self):
		frappe.db.set_value("Buzz Event", self.event, "disable_split_payments", 1)
		self.addCleanup(frappe.db.set_value, "Buzz Event", self.event, "disable_split_payments", 0)
		booking = self.create_booking()

		self.check_out(booking)

		self.assertEqual(self.splits_of(self.last_request(booking)), [])

	def test_no_account_or_usd_collects_in_full(self):
		cases = (("pending account", "Pending", "INR"), ("usd", "Active", "USD"))
		for label, status, currency in cases:
			with self.subTest(label):
				frappe.db.set_value("Gateway Linked Account", self.account, "status", status)

				self.assertEqual(get_payout_splits(self.event, TICKET_PRICE, currency, self.gateway), [])

	def test_fee_bounds_and_rounding(self):
		cases = (
			("0%", 0, TICKET_PRICE, 1000),
			("100%", 100, TICKET_PRICE, None),
			("2.5%", 2.5, 999.99, 974.99),
		)
		for label, fee, amount, payee in cases:
			with self.subTest(label):
				self.set_split_settings(platform_fee_percent=fee)

				splits = get_payout_splits(self.event, amount, "INR", self.gateway)

				self.assertEqual([split["amount"] for split in splits], [payee] if payee else [])

	def test_a_sponsorship_splits_too(self):
		tier = SponsorshipTierFactory.create(event=self.event, prices=[{"currency": "INR", "price": 5000}])
		enquiry = SponsorshipEnquiryFactory.create(event=self.event, tier=tier.name)
		customer = {"customer_email": "sponsor@example.com", "customer_phone": "9876543210"}

		get_payment_link(
			"Sponsorship Enquiry",
			enquiry.name,
			5000,
			"INR",
			self.gateway,
			event=self.event,
			customer=customer,
		)

		request = frappe.get_last_doc("Gateway Payment Request", {"ref_docname": enquiry.name})
		self.assertEqual([split.amount for split in self.splits_of(request)], [4500])

	def test_hold_zero_releases_and_then_refunds_are_refused_with_the_payout_message(self):
		self.set_split_settings(payout_hold_days=0)
		booking = self.create_booking()

		request = self.pay_for_booking(booking)

		self.assertEqual([split.status for split in self.splits_of(request)], ["Settled"])
		with self.assertRaisesRegex(frappe.ValidationError, "already been paid out"):
			booking.refund(amount=100)

	def test_partial_and_full_refund_before_release(self):
		booking = self.create_booking()
		request = self.pay_for_booking(booking)
		booking.reload()

		self.refund_booking(booking, 300)
		self.assertEqual(self.given_back(request), 270)

		self.refund_booking(booking, 700)
		self.assertEqual(self.given_back(request), 900)

	def test_switch_off_after_payment_still_releases_and_refunds(self):
		released, refunded = self.create_booking(), self.create_booking()
		released_request = self.pay_for_booking(released)
		refunded_request = self.pay_for_booking(refunded)
		self.set_split_settings(enable_split_payments=0)

		self.refund_booking(refunded.reload(), TICKET_PRICE)
		with self.freeze_time(add_to_date(now_datetime(), days=3)):
			frappe.get_doc("Gateway Payment Request", released_request.name).update_splits()

		self.assertEqual([split.status for split in self.splits_of(released_request)], ["Settled"])
		self.assertEqual(self.given_back(refunded_request), 900)


class TestRoutePayoutSplits(TestPayoutSplits):
	"""The same payouts on Razorpay Route: a team is paid the same way on either gateway."""

	@classmethod
	def configure_split_gateway(cls) -> str:
		return payment_testing.configure_route_test_gateway()

	@classmethod
	def configure_other_gateway(cls) -> str:
		# Both in-memory Razorpay gateways share one settings record, so PayU stands in, with splits off.
		gateway = payment_testing.configure_split_test_gateway()
		frappe.db.set_single_value("PayU Gateway Settings", "enable_splits", 0)
		frappe.clear_document_cache("PayU Gateway Settings")
		return gateway

	def test_the_checkout_names_the_teams_account_and_share(self):
		booking = self.create_booking()

		self.check_out(booking)

		(transfer,) = payment_testing.StubRazorpayClient.created_links[-1]["options"]["order"]["transfers"]
		self.assertEqual(
			(transfer["account"], transfer["amount"], transfer["on_hold"]),
			(frappe.db.get_value("Gateway Linked Account", self.account, "account_id"), 90000, True),
		)

	def test_a_refund_takes_the_teams_share_back_from_its_account(self):
		booking = self.create_booking()
		self.pay_for_booking(booking)

		self.refund_booking(booking.reload(), 300)

		reversals = payment_testing.StubRazorpayClient.created_reversals
		self.assertEqual([reversal["amount"] for reversal in reversals], [27000])

	def test_a_share_under_the_gateways_minimum_is_collected_in_full(self):
		self.assertEqual(get_payout_splits(self.event, 1, "INR", self.gateway), [])
		self.assertEqual(len(get_payout_splits(self.event, 1.2, "INR", self.gateway)), 1)
