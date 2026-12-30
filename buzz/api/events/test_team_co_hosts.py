from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from buzz.api.events import (
	add_team_co_host,
	get_co_hosting,
	get_event,
	remove_co_host,
	respond_to_co_host_request,
	search_co_host_candidates,
)
from buzz.api.events.co_hosts import co_hosted_events, co_hosts_of
from buzz.api.events.exceptions import (
	CannotCoHostOwnEvent,
	CannotManageEvent,
	CannotRespondToCoHostRequest,
	CoHostAlreadyAdded,
	TeamNotInvitable,
)
from buzz.events.doctype.buzz_team.buzz_team import create_personal_team_for
from buzz.events.doctype.buzz_team.team_page import TeamPage
from buzz.tests.factories import BuzzEventFactory, BuzzTeamFactory, BuzzTeamMembershipFactory, UserFactory
from buzz.tests.utils import inbox


class TestTeamCoHosts(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.organiser = UserFactory.create_once("linked-co-host-organiser@example.com").name
		cls.stranger = UserFactory.create_once("linked-co-host-stranger@example.com").name
		cls.viewer = UserFactory.create_once("linked-co-host-viewer@example.com").name
		cls.host_team = BuzzTeamFactory.create_owned_by(cls.organiser, team_name="Host Team").name
		cls.own_team = BuzzTeamFactory.create_owned_by(cls.organiser, team_name="Second Team").name
		cls.other_team = BuzzTeamFactory.create_owned_by(
			cls.stranger, "community", team_name="Stranger Team"
		).name
		BuzzTeamFactory.create_owned_by(cls.stranger, team_name="Stranger Hidden Team")
		BuzzTeamMembershipFactory.create(team=cls.host_team, user=cls.viewer, team_role="Viewer")
		BuzzTeamMembershipFactory.create(team=cls.other_team, user=cls.viewer, team_role="Viewer")

	def setUp(self):
		self.event = str(BuzzEventFactory.create(team=self.host_team).name)
		self.enterContext(self.set_user(self.organiser))

	def test_a_team_the_organiser_runs_is_accepted_and_shown(self):
		added = add_team_co_host(self.event, self.own_team)

		self.assertEqual((added.status, added.kind, added.label), ("Accepted", "team", "Second Team"))
		co_hosts = get_event(self.event).__json__()["co_hosts"]
		self.assertEqual([host["host"] for host in co_hosts], [self.own_team])
		self.assertEqual([host.host for host in co_hosts_of(self.event, public=True)], [self.own_team])

	def test_another_teams_request_stays_hidden_until_accepted(self):
		added = add_team_co_host(self.event, self.other_team)

		self.assertEqual(added.status, "Pending")
		self.assertEqual(co_hosts_of(self.event, public=True), [])
		self.assertNotIn(self.event, self.listed_on(self.other_team))

		with self.set_user(self.stranger):
			respond_to_co_host_request(self.event, self.other_team, accept=True)

		self.assertEqual([host.host for host in co_hosts_of(self.event, public=True)], [self.other_team])
		self.assertIn(self.event, self.listed_on(self.other_team))

	def test_declining_or_leaving_hides_the_event(self):
		add_team_co_host(self.event, self.other_team)
		with self.set_user(self.stranger):
			respond_to_co_host_request(self.event, self.other_team, accept=True)
			respond_to_co_host_request(self.event, self.other_team, accept=False)

		self.assertEqual(co_hosts_of(self.event, public=True), [])
		self.assertNotIn(self.event, co_hosted_events(self.other_team))

	def test_a_declined_team_can_be_asked_again(self):
		add_team_co_host(self.event, self.other_team)
		with self.set_user(self.stranger):
			respond_to_co_host_request(self.event, self.other_team, accept=False)

		self.assertEqual(add_team_co_host(self.event, self.other_team).status, "Pending")

	def test_only_an_admin_of_the_invited_team_can_answer(self):
		add_team_co_host(self.event, self.other_team)

		with self.set_user(self.viewer), self.assertRaises(CannotRespondToCoHostRequest):
			respond_to_co_host_request(self.event, self.other_team, accept=True)
		with self.set_user(self.viewer), self.assertRaises(CannotRespondToCoHostRequest):
			get_co_hosting(self.other_team)

	def test_the_invited_team_sees_the_request(self):
		add_team_co_host(self.event, self.other_team)

		with self.set_user(self.stranger):
			row = next(row for row in get_co_hosting(self.other_team) if row.event == self.event)

		self.assertEqual((row.status, row.host.label), ("Pending", "Host Team"))

	def test_the_host_team_cannot_co_host_its_own_event(self):
		with self.assertRaises(CannotCoHostOwnEvent):
			add_team_co_host(self.event, self.host_team)

	def test_an_unpublished_team_of_someone_else_cannot_be_invited(self):
		hidden = frappe.db.get_value("Buzz Team", {"team_name": "Stranger Hidden Team"})

		with self.assertRaises(TeamNotInvitable):
			add_team_co_host(self.event, hidden)

	def test_removing_with_no_co_host_named_keeps_linked_ones(self):
		add_team_co_host(self.event, self.own_team)

		with self.assertRaises(frappe.ValidationError):
			remove_co_host(self.event)
		self.assertEqual(len(co_hosts_of(self.event)), 1)

	def test_a_team_is_added_once(self):
		add_team_co_host(self.event, self.own_team)

		with self.assertRaises(CoHostAlreadyAdded):
			add_team_co_host(self.event, self.own_team)

	def test_co_hosts_are_read_in_the_same_queries_however_many_there_are(self):
		add_team_co_host(self.event, self.own_team)
		co_hosts_of(self.event)
		with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
			co_hosts_of(self.event)
		queries = sql.call_count

		with self.set_user("Administrator"):
			teams = [BuzzTeamFactory.create_owned_by(self.organiser).name for _ in range(3)]
		for team in teams:
			add_team_co_host(self.event, team)
		with self.assertQueryCount(queries):
			self.assertEqual(len(co_hosts_of(self.event)), 4)

	def test_only_host_admins_add_or_remove_linked_co_hosts(self):
		add_team_co_host(self.event, self.own_team)

		with self.set_user(self.viewer), self.assertRaises(CannotManageEvent):
			add_team_co_host(self.event, self.other_team)
		with self.set_user(self.viewer), self.assertRaises(CannotManageEvent):
			remove_co_host(self.event, team=self.own_team)

		remove_co_host(self.event, team=self.own_team)
		self.assertEqual(co_hosts_of(self.event), [])

	def test_a_person_co_hosts_as_their_personal_team(self):
		self.enterContext(self.change_settings("Buzz Settings", enable_personal_teams=1))
		person = UserFactory.create_once("linked-co-host-person@example.com")
		personal_team = create_personal_team_for(person.name).name

		with self.set_user("Administrator"):
			added = add_team_co_host(self.event, personal_team)

		self.assertEqual((added.kind, added.label), ("person", person.full_name))
		self.assertTrue(added.url.startswith("/@"))

	def test_search_shows_public_teams_only_and_never_matches_an_email(self):
		labels = [row.label for row in search_co_host_candidates(self.event, "Team")]

		self.assertIn("Stranger Team", labels)
		self.assertIn("Second Team", labels)
		self.assertNotIn("Host Team", labels)
		self.assertNotIn("Stranger Hidden Team", labels)
		self.assertEqual(search_co_host_candidates(self.event, "example.com"), [])

	def listed_on(self, team: str) -> list:
		return TeamPage(frappe.get_doc("Buzz Team", team)).event_filters()["name"][1]

	def test_the_invited_team_and_then_the_host_team_hear_about_a_request_in_their_inbox(self):
		add_team_co_host(self.event, self.other_team)
		title = frappe.db.get_value("Buzz Event", self.event, "title")
		self.assertIn(("update", f"Host Team invited Stranger Team to co-host {title}"), inbox(self.stranger))

		with self.set_user(self.stranger):
			respond_to_co_host_request(self.event, self.other_team, accept=True)
		self.assertIn(("update", f"Stranger Team accepted co-hosting {title}"), inbox(self.organiser))
