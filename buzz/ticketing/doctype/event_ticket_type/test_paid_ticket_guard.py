# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

from unittest.mock import patch

import frappe
from bwh_payments import testing as payment_testing

from buzz.api.events import get_event_ticket_types
from buzz.api.payouts.test_payouts import PayoutApiTestCase
from buzz.events.doctype.buzz_event.buzz_event import create_from_template
from buzz.events.doctype.payout_account_removal.payout_account_removal import PayoutAccountRemoval
from buzz.payments import PayoutsNotSetUp
from buzz.tests.factories import BuzzEventFactory, EventTemplateFactory, EventTicketTypeFactory


class TestPaidTicketGuard(PayoutApiTestCase):
	"""A team with no payout account, on an event that takes payments through the split gateway."""

	def setUp(self):
		super().setUp()
		self.enterContext(self.set_user("Administrator"))
		self.event = self.create_event(self.gateway)

	def create_event(self, *gateways: str) -> str:
		rows = [{"payment_gateway": gateway} for gateway in gateways]
		return str(BuzzEventFactory.create(team=self.team, payment_gateways=rows).name)

	def ticket(self, price: int = 500, published: int = 1, event: str | None = None):
		return EventTicketTypeFactory.create(
			event=event or self.event, is_published=published, prices=[{"currency": "INR", "price": price}]
		)

	def add_account(self) -> str:
		return payment_testing.create_test_linked_account("Buzz Team", self.team, self.gateway)

	def test_putting_a_paid_ticket_on_sale_is_refused(self):
		draft, free = self.ticket(published=0), self.ticket(price=0)
		draft.is_published = 1
		free.prices[0].price = 100

		for label, save in (("create", self.ticket), ("publish", draft.save), ("price", free.save)):
			with (
				self.subTest(label),
				self.assertRaisesRegex(PayoutsNotSetUp, "Set up payouts before you sell paid tickets."),
			):
				save()

	def test_other_edits_to_a_paid_ticket_on_sale_still_save(self):
		account = self.add_account()
		ticket = self.ticket()
		frappe.db.set_value("Gateway Linked Account", account, "status", "Pending")

		ticket.title = "Renamed"
		ticket.prices[0].price = 700
		ticket.save()
		ticket.is_published = 0
		ticket.save()

		self.assertEqual(frappe.db.get_value("Event Ticket Type", ticket.name, "title"), "Renamed")

	def test_an_active_account_allows_it_unless_it_is_being_removed(self):
		self.add_account()
		self.ticket()
		PayoutAccountRemoval.schedule(self.team, self.gateway)

		with self.assertRaises(PayoutsNotSetUp):
			self.ticket()

	def test_free_tickets_and_events_without_a_split_gateway_are_never_refused(self):
		# Another test here may have left its settings splitting.
		self.configure_other_gateway()
		self.ticket(price=0)
		self.ticket(event=self.create_event(self.other_gateway))
		frappe.db.set_value("Buzz Event", self.event, "disable_split_payments", 1)
		frappe.clear_document_cache("Buzz Event", self.event)
		self.ticket()
		self.set_split_settings(enable_split_payments=0)
		self.ticket(event=self.create_event(self.gateway))

	def test_any_split_gateway_without_an_account_refuses(self):
		route_gateway = payment_testing.configure_route_test_gateway()
		self.add_account()
		event = self.create_event(self.gateway, route_gateway)

		with self.assertRaises(PayoutsNotSetUp):
			self.ticket(event=event)

	def test_the_ticket_types_response_says_paid_tickets_are_blocked(self):
		self.assertTrue(get_event_ticket_types(self.event).payouts.paid_tickets_blocked)
		self.add_account()
		self.assertFalse(get_event_ticket_types(self.event).payouts.paid_tickets_blocked)

	def test_a_template_ticket_it_would_refuse_is_created_off_sale(self):
		template = EventTemplateFactory.create(
			team=self.team,
			template_ticket_types=[{"title": "Paid", "price": 500, "currency": "INR", "is_published": 1}],
		)
		source = frappe.get_cached_doc("Buzz Event", self.event)

		event = create_from_template(
			template.name,
			frappe.as_json({"ticket_types": 1}),
			frappe.as_json({"team": self.team, "category": source.category, "host": source.host}),
		)

		self.assertEqual(
			frappe.db.get_value("Event Ticket Type", {"event": event, "title": "Paid"}, "is_published"), 0
		)

	def test_the_playground_seed_is_not_refused(self):
		self.enterContext(patch.dict(frappe.flags, {"seeding_playground": True}))

		self.ticket()
