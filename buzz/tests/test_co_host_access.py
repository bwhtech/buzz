import frappe
from frappe.tests import IntegrationTestCase

from buzz.api.events import add_team_co_host, respond_to_co_host_request, update_co_host_access
from buzz.api.events.exceptions import CannotManageEvent
from buzz.permissions import (
	can_check_in,
	can_view_transactions,
	events_with_section_access,
	get_section_access,
	has_section_permission,
)
from buzz.tests.factories import BuzzEventFactory, BuzzTeamFactory, BuzzTeamMembershipFactory, UserFactory


class TestCoHostAccess(IntegrationTestCase):
	"""Team B co-hosts an event of team A; its members get the grant, capped by their role in B."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.host_owner = UserFactory.create_once("co-host-access-host@example.com").name
		cls.co_host_owner = UserFactory.create_once("co-host-access-owner@example.com").name
		cls.frontdesk = UserFactory.create_once("co-host-access-frontdesk@example.com").name
		cls.viewer = UserFactory.create_once("co-host-access-viewer@example.com").name
		cls.manager = UserFactory.create_once("co-host-access-manager@example.com").name
		cls.both = UserFactory.create_once("co-host-access-both@example.com").name
		cls.host_team = BuzzTeamFactory.create_owned_by(cls.host_owner, team_name="Access Host").name
		cls.co_host_team = BuzzTeamFactory.create_owned_by(
			cls.co_host_owner, "community", team_name="Access Co-host"
		).name
		for user, role in ((cls.frontdesk, "Frontdesk"), (cls.viewer, "Viewer"), (cls.manager, "Manager")):
			BuzzTeamMembershipFactory.create(team=cls.co_host_team, user=user, team_role=role)
		BuzzTeamMembershipFactory.create(team=cls.co_host_team, user=cls.both, team_role="Manager")
		BuzzTeamMembershipFactory.create(team=cls.host_team, user=cls.both, team_role="Viewer")

	def setUp(self):
		self.event = str(BuzzEventFactory.create(team=self.host_team).name)
		self.enterContext(self.set_user(self.host_owner))
		add_team_co_host(self.event, self.co_host_team)
		self.answer(accept=True)

	def test_a_guests_grant_lets_frontdesk_check_in_and_viewers_only_read(self):
		self.grant(guests_access="Edit")

		self.assertTrue(can_check_in(self.event, self.frontdesk))
		self.assertTrue(has_section_permission(self.event, "guests", "write", self.frontdesk))
		self.assertFalse(can_check_in(self.event, self.viewer))
		self.assertEqual(get_section_access(self.viewer, self.event)["guests"], "View")

	def test_no_grant_keeps_the_event_out_of_the_co_hosts_lists(self):
		self.assertNotIn(self.event_name, self.events_for(self.frontdesk, "guests"))

		self.grant(guests_access="View")
		self.assertIn(self.event_name, self.events_for(self.frontdesk, "guests"))
		self.assertNotIn(self.event_name, self.events_for(self.frontdesk, "talks"))

	def test_a_co_host_that_left_gets_nothing(self):
		self.grant(guests_access="Edit")
		self.answer(accept=False)

		self.assertIsNone(get_section_access(self.frontdesk, self.event)["guests"])
		self.assertNotIn(self.event_name, self.events_for(self.frontdesk, "guests"))

	def test_payments_need_a_grant_and_a_write_role(self):
		self.grant(payments_access="View")

		self.assertTrue(can_view_transactions(self.event, self.manager))
		self.assertFalse(can_view_transactions(self.event, self.viewer))

	def test_a_co_host_never_deletes(self):
		self.grant(guests_access="Edit")

		self.assertFalse(has_section_permission(self.event, "guests", "delete", self.manager))

	def test_a_co_host_cannot_change_its_own_grant(self):
		with self.set_user(self.co_host_owner), self.assertRaises(CannotManageEvent):
			update_co_host_access(self.event, self.co_host_team, {"guests_access": "Edit"})

	def test_a_member_of_both_teams_keeps_the_host_role(self):
		self.grant(guests_access="Edit")

		self.assertFalse(has_section_permission(self.event, "guests", "write", self.both))

	def test_a_co_host_cannot_raise_its_own_grant_by_saving_the_event(self):
		self.grant(details_access="Edit")

		with self.set_user(self.manager), self.assertRaises(frappe.PermissionError):
			event = frappe.get_doc("Buzz Event", self.event)
			event.co_hosts[0].guests_access = "Edit"
			event.save()

	@property
	def event_name(self):
		return frappe.db.get_value("Buzz Event", self.event, "name")

	def events_for(self, user: str, section: str) -> list:
		return events_with_section_access(user, section).run(pluck=True)

	def grant(self, **levels):
		update_co_host_access(self.event, self.co_host_team, levels)

	def answer(self, accept: bool):
		with self.set_user(self.co_host_owner):
			respond_to_co_host_request(self.event, self.co_host_team, accept)
