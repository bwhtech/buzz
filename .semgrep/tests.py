import frappe
from frappe_factory_bot.frappe_factory_bot.base_factory import BaseFactory

from buzz.tests.factories import EventTopicFactory, TicketAddOnFactory


def build_fixtures():
	# ruleid: buzz-test-fixture-without-factory
	frappe.get_doc({"doctype": "Event Topic", "name": "Rust"}).insert()
	# ruleid: buzz-test-fixture-without-factory
	topic = frappe.new_doc("Event Topic")
	# ruleid: buzz-test-fixture-without-factory
	doc = frappe.get_doc({"doctype": "Event Topic", "name": "Go"})
	doc.insert(ignore_permissions=True)
	# ok: buzz-test-fixture-without-factory
	EventTopicFactory.create(name="Python")
	# ok: buzz-test-fixture-without-factory
	frappe.get_doc("Event Topic", "Python")
	return topic


class TopicFactory(BaseFactory):
	doctype = "Event Topic"

	# ruleid: buzz-factory-overrides-create
	@classmethod
	def create(cls, *traits, **overrides):
		return super().create(*traits, **overrides)


class TestAddOn:
	def test_price(self):
		self.add_on = TicketAddOnFactory.create(price=500)
		# ruleid: buzz-test-assert-reads-fixture-back
		self.assertEqual(total(self.add_on), self.add_on.price)
		# ok: buzz-test-assert-reads-fixture-back
		self.assertEqual(total(self.add_on), 500)


def total(add_on):
	return add_on.price
