import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from buzz.tasks import unpublish_ticket_types_after_last_date
from buzz.tests.factories import BuzzEventFactory, EventTicketTypeFactory


class TestUnpublishTicketTypesAfterLastDate(IntegrationTestCase):
	def setUp(self):
		self.event = BuzzEventFactory.create().name

	def create_ticket_type(self, auto_unpublish_after=None):
		return EventTicketTypeFactory.create(event=self.event, auto_unpublish_after=auto_unpublish_after)

	def is_published(self, ticket_type) -> int:
		return frappe.db.get_value("Event Ticket Type", ticket_type.name, "is_published")

	def test_ticket_type_without_a_last_date_stays_published(self):
		ticket_type = self.create_ticket_type()

		unpublish_ticket_types_after_last_date()

		self.assertEqual(self.is_published(ticket_type), 1)

	def test_ticket_type_stays_published_through_its_last_date(self):
		ticket_type = self.create_ticket_type(today())

		unpublish_ticket_types_after_last_date()

		self.assertEqual(self.is_published(ticket_type), 1)

	def test_ticket_type_past_its_last_date_is_unpublished(self):
		ticket_type = self.create_ticket_type(add_days(today(), -1))

		unpublish_ticket_types_after_last_date()

		self.assertEqual(self.is_published(ticket_type), 0)

	def test_unpublishing_is_noted_on_the_ticket_type_timeline(self):
		ticket_type = self.create_ticket_type(add_days(today(), -1))

		unpublish_ticket_types_after_last_date()

		filters = {"reference_doctype": "Event Ticket Type", "reference_name": str(ticket_type.name)}
		comments = frappe.get_all("Comment", filters=filters | {"comment_type": "Info"}, pluck="content")
		self.assertEqual(len(comments), 1)
