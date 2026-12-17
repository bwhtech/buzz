import hashlib
from unittest.mock import patch

import frappe
from bwh_payments import api as payments
from bwh_payments import testing as payment_testing
from frappe.tests import IntegrationTestCase

from buzz.payments import get_buyer_details, get_payment_link_for_booking
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	EventBookingFactory,
	EventTicketTypeFactory,
	UserFactory,
)

TICKET_PRICE = 1000
SETTINGS = "Buzz Settings"
SPLIT_FIELDS = ("enable_split_payments", "platform_fee_percent", "payout_hold_days")


class SplitPaymentsTestCase(IntegrationTestCase):
	"""A team with a paid event on the in-memory split gateway. Switch and fee are set per test."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# Refunds and webhooks commit; held here so the class rollback still undoes them.
		cls.held_commits = payment_testing.without_commits()
		cls.held_commits.__enter__()
		cls.gateway = payment_testing.configure_split_test_gateway()
		cls.owner = UserFactory.create_once("payout-owner@example.com").name
		cls.team = BuzzTeamFactory.create_owned_by(cls.owner).name
		cls.event = BuzzEventFactory.create(
			team=cls.team, payment_gateways=[{"payment_gateway": cls.gateway}]
		).name
		cls.ticket_type = EventTicketTypeFactory.create(
			event=cls.event, prices=[{"currency": "INR", "price": TICKET_PRICE}]
		).name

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

	def create_active_account(self) -> str:
		return payment_testing.create_test_linked_account("Buzz Team", self.team)

	def last_request(self, booking):
		return frappe.get_last_doc("Gateway Payment Request", {"ref_docname": booking.name})


class TestSwitchOff(SplitPaymentsTestCase):
	def test_checkout_sends_no_splits_and_the_same_form(self):
		self.create_active_account()
		booking = self.create_booking()

		get_payment_link_for_booking(booking.name)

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
			get_payment_link_for_booking(booking.name)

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
				self.assertNotIn(frappe.db.get_value("User", "Administrator", "email"), kwargs["recipients"])
				self.assertIn(frappe.get_meta(SETTINGS).get_label(field), message)
				self.assertIn(str(old), message)
				self.assertIn(str(after), message)
				self.assertIn(frappe.session.user, message)
				self.set_split_settings(**before)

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

	def make_system_user(self) -> str:
		user = UserFactory.create_once("split-admin@example.com")
		frappe.db.set_value("User", user.name, {"user_type": "System User", "enabled": 1})
		return user.email
