import frappe
from frappe.tests import IntegrationTestCase

from buzz.patches.email_buzz_updates import execute
from buzz.tests.factories import UserFactory


class TestEmailBuzzUpdates(IntegrationTestCase):
	def email_types(self, user: str) -> set[str]:
		settings = frappe.get_doc("Notification Settings", user)
		return {row.notification_type for row in settings.email_notification_types}

	def set_email_types(self, user: str, types: list[str]) -> None:
		settings = frappe.get_doc("Notification Settings", user)
		settings.set("email_notification_types", [{"notification_type": t} for t in types])
		settings.save(ignore_permissions=True)

	def test_adds_updates_to_users_who_get_emails_but_not_to_those_who_opted_out(self):
		keeps = UserFactory.create_once("updates-keeps@example.com").name
		opted_out = UserFactory.create_once("updates-opted-out@example.com").name
		self.set_email_types(keeps, ["Buzz Activity"])
		self.set_email_types(opted_out, [])

		execute()

		self.assertEqual(self.email_types(keeps), {"Buzz Activity", "Buzz Update"})
		self.assertEqual(self.email_types(opted_out), set())
