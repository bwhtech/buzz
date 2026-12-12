import frappe
from frappe.utils import add_days, today

from buzz.api.events.exceptions import CannotManageEvent
from buzz.tests.factories import BuzzEventCollaboratorFactory, EventTicketTypeFactory
from buzz.tests.mcp_test_case import McpToolTestCase


class TestCouponTools(McpToolTestCase):
	def coupon(self, user: str, tool_name: str, **arguments) -> dict:
		return self.call(user, tool_name, **arguments)["result"]

	def test_create_list_update_and_delete_promo_code(self):
		created = self.coupon(
			self.alice,
			"create_coupon",
			event=str(self.event_a),
			code="early20",
			discount_type="Percentage",
			discount_percentage=20,
			usage_limit=50,
			once_per_buyer=True,
			expires_on=str(add_days(today(), 30)),
		)
		self.assertEqual(created["code"], "EARLY20")
		self.assertEqual(created["coupon_type"], "Promo Code")
		self.assertEqual(created["discount_percentage"], 20)
		self.assertEqual(created["status"], "Active")

		listed = self.coupon(self.alice, "list_event_coupons", event=str(self.event_a))
		self.assertIn(created["name"], [row["name"] for row in listed["coupons"]])

		updated = self.coupon(
			self.alice,
			"update_coupon",
			coupon=created["name"],
			enabled=False,
			expires_on="",
			usage_limit=100,
		)
		self.assertEqual(updated["status"], "Disabled")
		self.assertIsNone(updated["expires_on"])
		self.assertEqual(updated["usage_limit"], 100)
		self.assertEqual(updated["discount_percentage"], 20)

		deleted = self.call(self.alice, "delete_coupon", coupon=created["name"])
		self.assertEqual(deleted, {"deleted": created["name"], "code": "EARLY20"})
		self.assertFalse(frappe.db.exists("Buzz Coupon Code", created["name"]))

	def test_create_flat_amount_automatic_discount_scoped_to_ticket_type(self):
		created = self.coupon(
			self.alice,
			"create_coupon",
			event=str(self.event_a),
			coupon_type="Automatic",
			code="Group Savings",
			discount_type="Flat Amount",
			discount_amounts=[{"currency": "INR", "price": 250}],
			ticket_types=[self.ticket_type],
			minimum_requirement="Minimum Ticket Count",
			minimum_ticket_count=2,
		)
		self.assertEqual(created["coupon_type"], "Automatic")
		self.assertEqual(created["code"], "Group Savings")
		self.assertFalse(created["applies_to_all_ticket_types"])
		self.assertEqual(created["ticket_types"], [str(self.ticket_type)])
		self.assertEqual(created["discount_amounts"], [{"currency": "INR", "price": 250}])

	def test_access_code_unlocks_hidden_ticket_type_and_refuses_public(self):
		hidden = EventTicketTypeFactory.create(event=self.event_a, title="VIP Hidden", is_hidden=1).name
		access = self.coupon(
			self.alice,
			"create_coupon",
			event=str(self.event_a),
			coupon_type="Access Code",
			code="vip-pass",
			ticket_types=[hidden],
		)
		self.assertEqual(access["code"], "VIP-PASS")
		self.assertEqual(access["coupon_type"], "Access Code")
		self.assertEqual(access["discount_type"], "None")
		self.assertEqual(access["ticket_types"], [str(hidden)])

		with self.assertRaisesRegex(frappe.ValidationError, "hidden ticket types"):
			self.call(
				self.alice,
				"create_coupon",
				event=str(self.event_a),
				coupon_type="Access Code",
				code="PUBLIC-BAD",
				ticket_types=[self.ticket_type],
			)

	def test_ticketing_editor_manages_coupons_but_talks_editor_cannot(self):
		ticketing = BuzzEventCollaboratorFactory.create(
			"accepted", event=self.event_a, ticketing_access="Edit"
		).user
		talks = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, talks_access="Edit").user

		created = self.coupon(
			ticketing, "create_coupon", event=str(self.event_a), code="TEAM15", discount_percentage=15
		)
		self.assertEqual(created["code"], "TEAM15")
		disabled = self.coupon(ticketing, "update_coupon", coupon=created["name"], enabled=False)
		self.assertFalse(disabled["enabled"])
		with self.assertRaises(frappe.PermissionError):
			self.call(ticketing, "delete_coupon", coupon=created["name"])

		with self.assertRaises(CannotManageEvent):
			self.call(talks, "create_coupon", event=str(self.event_a), code="NOPE10", discount_percentage=10)
