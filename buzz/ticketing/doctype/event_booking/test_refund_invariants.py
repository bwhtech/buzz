# Copyright (c) 2026, BWH Studios and Contributors
# See license.txt
"""Property tests for what a paid booking charges and what its refunds may return."""

from decimal import Decimal

import frappe
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from buzz.tests.base_test_cases import BookingRefundTestCase
from buzz.tests.factories import EventTicketTypeFactory

# Prices in whole cents, so every generated price is one a buyer can be charged.
prices = st.lists(st.integers(min_value=1, max_value=100_000), min_size=1, max_size=4).map(
	lambda cents: [Decimal(cent) / 100 for cent in cents]
)
tax_percentages = st.sampled_from([0, 5, 10, 12.5, 18, 28])
DB_SETTINGS = settings(
	max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)


class TestRefundInvariants(BookingRefundTestCase):
	def setUp(self):
		self.enterContext(self.set_user("Administrator"))

	def book(self, ticket_prices: list[Decimal], tax_percentage: float, tax_inclusive: bool):
		values = {"apply_tax": 1, "tax_percentage": tax_percentage, "tax_inclusive": int(tax_inclusive)}
		frappe.db.set_value("Buzz Event", self.event, values)
		frappe.clear_document_cache("Buzz Event", self.event)
		ticket_types = [
			EventTicketTypeFactory.create(
				event=self.event, prices=[{"currency": "INR", "price": float(price)}]
			).name
			for price in ticket_prices
		]
		names = [f"Guest{index}" for index in range(len(ticket_prices))]
		self.booking = self.create_paid_booking(names, ticket_types)
		return self.booking

	@DB_SETTINGS
	@given(prices, tax_percentages, st.booleans())
	@example([Decimal("10.07")], 10, False)
	def test_the_total_is_charged_in_whole_cents(self, ticket_prices, tax_percentage, tax_inclusive):
		booking = self.book(ticket_prices, tax_percentage, tax_inclusive)

		self.assertEqual(booking.total_amount, round(booking.total_amount, 2))

	@DB_SETTINGS
	@given(prices, tax_percentages, st.booleans())
	@example([Decimal("10.07")] * 3, 10, False)
	def test_the_tickets_offered_never_add_up_to_more_than_is_left(
		self, ticket_prices, tax_percentage, tax_inclusive
	):
		booking = self.book(ticket_prices, tax_percentage, tax_inclusive)
		summary = booking.get_refund_summary()

		offered = sum(Decimal(str(ticket["amount"])) for ticket in summary["tickets"])
		self.assertLessEqual(offered, Decimal(str(summary["remaining"])))

	@DB_SETTINGS
	@given(prices, tax_percentages, st.booleans())
	@example([Decimal("10.07")] * 3, 10, False)
	@example([Decimal("0.01"), Decimal("0.02")], 0, False)
	def test_every_ticket_can_be_refunded_at_the_amount_offered(
		self, ticket_prices, tax_percentage, tax_inclusive
	):
		booking = self.book(ticket_prices, tax_percentage, tax_inclusive)

		for _ticket in ticket_prices:
			ticket = booking.get_refund_summary()["tickets"][0]
			self.initiate_refund(ticket["amount"], tickets=[ticket["ticket"]])
			booking = self.booking

		self.assertEqual(booking.get_refund_summary()["tickets"], [])
