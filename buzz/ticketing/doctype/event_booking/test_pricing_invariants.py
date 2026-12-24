# Copyright (c) 2026, BWH Studios and Contributors
# See license.txt
"""Property tests for how a booking's amounts add up, whatever the prices, coupon and tax."""

from decimal import Decimal

import frappe
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from buzz.api.booking.schemas import BookingRequest
from buzz.tests.base_test_cases import (
	BookingTestCase,
	CouponTestCase,
	attendee_rows,
	create_paid_ticket_type,
)
from buzz.tests.factories import BuzzCouponCodeFactory

cents = st.integers(min_value=1, max_value=100_000).map(lambda cent: Decimal(cent) / 100)
coupons = st.one_of(
	st.none(),
	st.builds(lambda percentage: {"discount_percentage": percentage}, st.integers(1, 100)),
	st.builds(
		lambda amount: {
			"discount_type": "Flat Amount",
			"discount_amounts": [{"currency": "INR", "price": float(amount)}],
		},
		cents,
	),
)
tax_percentages = st.sampled_from([0, 5, 12.5, 18, 28])
DB_SETTINGS = settings(
	max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)


def money(value) -> Decimal:
	return Decimal(str(value))


class TestPricingInvariants(CouponTestCase):
	def setUp(self):
		self.enterContext(self.set_user("Administrator"))

	def book(self, price: Decimal, count: int, coupon: dict | None, tax_percentage, tax_inclusive: bool):
		values = {
			"apply_tax": int(bool(tax_percentage)),
			"tax_percentage": tax_percentage,
			"tax_inclusive": int(tax_inclusive),
		}
		frappe.db.set_value("Buzz Event", self.event.name, values)
		frappe.clear_document_cache("Buzz Event", self.event.name)
		ticket_type = create_paid_ticket_type(self.event.name, price=float(price))
		coupon_name = self.create_coupon(**coupon).name if coupon else None
		booking = frappe.get_doc(
			{
				"doctype": "Event Booking",
				"event": self.event.name,
				"user": self.other_user(),
				"coupon_code": coupon_name,
				"attendees": attendee_rows(ticket_type.name, count),
			}
		)
		booking.flags.ignore_permissions = True
		booking.run_method("validate")
		return booking

	@DB_SETTINGS
	@given(cents, st.integers(1, 5), coupons, tax_percentages, st.booleans())
	@example(Decimal("0.01"), 1, None, 5, False)
	@example(Decimal("0.05"), 2, {"discount_percentage": 5}, 0, False)
	@example(
		Decimal("0.05"),
		3,
		{"discount_type": "Flat Amount", "discount_amounts": [{"currency": "INR", "price": 0.16}]},
		0,
		False,
	)
	@example(
		Decimal("0.83"),
		3,
		{"discount_type": "Flat Amount", "discount_amounts": [{"currency": "INR", "price": 2.49}]},
		0,
		False,
	)
	def test_amounts_add_up(self, price, count, coupon, tax_percentage, tax_inclusive):
		booking = self.book(price, count, coupon, tax_percentage, tax_inclusive)
		net, discount = money(booking.net_amount), money(booking.discount_amount)
		tax, total = money(booking.tax_amount), money(booking.total_amount)

		self.assertEqual(net, price * count)
		self.assertTrue(0 <= discount <= net, (discount, net))
		self.assertEqual(total, net - discount + (0 if tax_inclusive else tax))
		self.assertTrue(0 <= tax <= total, (tax, total))
		for amount in (net, discount, tax, total):
			self.assertEqual(amount, round(amount, 2))


class TestFreeBooking(BookingTestCase):
	def test_a_full_discount_books_free(self):
		# 10.10 three times is 30.299999999999997 in floats, and the discount rounds to 30.3.
		ticket_type = create_paid_ticket_type(self.event.name, price=10.10)
		coupon = BuzzCouponCodeFactory.create(event=self.event.name, discount_percentage=100).name
		self.set_event({"apply_tax": 0})
		request = BookingRequest(
			event=str(self.event.name),
			coupon_code=frappe.db.get_value("Buzz Coupon Code", coupon, "code"),
			attendees=attendee_rows(str(ticket_type.name), 3),
		)

		response = self.process_as_booker(request)

		self.assertEqual(frappe.db.get_value("Event Booking", response.booking_name, "docstatus"), 1)
