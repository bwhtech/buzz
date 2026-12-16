import frappe
from frappe.tests import IntegrationTestCase

from buzz.api.events.design import get_event_design, reset_event_design, save_event_design
from buzz.api.events.exceptions import CannotManageEvent
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	UserFactory,
)

ASCII = {"background_family": "ambient", "background_style": "ascii", "palette": "amber"}


class TestEventDesign(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = UserFactory.create_once("event-design-owner@example.com").name
		cls.viewer = UserFactory.create_once("event-design-viewer@example.com").name
		cls.outsider = UserFactory.create_once("event-design-outsider@example.com").name
		cls.team = BuzzTeamFactory.create_owned_by(cls.owner, team_name="Event Design Team").name
		BuzzTeamMembershipFactory.create(team=cls.team, user=cls.viewer, team_role="Viewer")

	def setUp(self):
		self.event = str(BuzzEventFactory.create(team=self.team, theme="Classic").name)
		self.enterContext(self.change_settings("Buzz Settings", enable_event_design=1))
		self.enterContext(self.set_user(self.owner))

	def test_designer_off_reads_as_disabled_and_refuses_writes(self):
		with self.change_settings("Buzz Settings", enable_event_design=0):
			self.assertEqual(get_event_design(self.event), {"enabled": False})
			self.assertRaises(frappe.PermissionError, save_event_design, self.event, ASCII)
			self.assertRaises(frappe.PermissionError, reset_event_design, self.event)
		self.assertEqual(frappe.db.get_value("Buzz Event", self.event, "theme"), "Classic")

	def test_reads_the_event_and_its_current_theme(self):
		payload = get_event_design(self.event)
		self.assertTrue(payload["enabled"])
		self.assertEqual(payload["event"]["name"], self.event)
		self.assertEqual(payload["design"]["theme_name"], "Classic")
		self.assertTrue(payload["design"]["is_standard"])
		self.assertIn("Paper", [theme.name for theme in payload["themes"]])

	def test_first_save_copies_the_standard_theme_into_the_events_own(self):
		classic_modified = frappe.db.get_value("Buzz Theme", "Classic", "modified")
		design = save_event_design(self.event, {**ASCII, "color_scheme": "light"})

		own = f"Event Design {self.event}"
		self.assertEqual(design["theme_name"], own)
		self.assertEqual(frappe.db.get_value("Buzz Event", self.event, "theme"), own)
		self.assertEqual(
			frappe.db.get_value("Buzz Theme", own, ["background_family", "background_style", "is_standard"]),
			("Ambient", "ascii", 0),
		)
		self.assertEqual(frappe.db.get_value("Buzz Theme", "Classic", "modified"), classic_modified)
		self.assertTrue(design["tokens"])

	def test_later_saves_update_the_same_theme(self):
		save_event_design(self.event, ASCII)
		design = save_event_design(
			self.event,
			frappe.as_json(
				{
					"background_family": "minimal",
					"background_style": "solid",
					"typography": [{"role": "Title", "font_family": "Newsreader", "font_size": "46px"}],
				}
			),
		)
		self.assertEqual(design["background_family"], "minimal")
		self.assertEqual(design["typography"][0]["font_family"], "Newsreader")
		self.assertEqual(frappe.db.count("Buzz Theme", {"name": ["like", f"Event Design {self.event}%"]}), 1)

	def test_out_of_bounds_designs_are_rejected(self):
		for design in (
			{"background_family": "minimal", "background_style": "ascii"},
			{"typography": [{"role": "Body", "font_size": "400px"}]},
			{
				"tokens": [
					{"token": "accent", "type": "Color", "value": "red; } body {", "dark_value": "#fff"}
				]
			},
		):
			self.assertRaises(frappe.ValidationError, save_event_design, self.event, design)
		self.assertEqual(frappe.db.get_value("Buzz Event", self.event, "theme"), "Classic")

	def test_reset_points_back_at_a_preset_or_the_site_default(self):
		save_event_design(self.event, ASCII)
		reset_event_design(self.event, "Paper")
		self.assertEqual(frappe.db.get_value("Buzz Event", self.event, "theme"), "Paper")
		reset_event_design(self.event)
		self.assertIsNone(frappe.db.get_value("Buzz Event", self.event, "theme"))

	def test_reset_cannot_borrow_another_events_design(self):
		other = str(BuzzEventFactory.create(team=self.team).name)
		save_event_design(other, ASCII)
		self.assertRaises(frappe.ValidationError, reset_event_design, self.event, f"Event Design {other}")

	def test_viewer_reads_but_cannot_save(self):
		with self.set_user(self.viewer):
			self.assertTrue(get_event_design(self.event)["enabled"])
			self.assertRaises(CannotManageEvent, save_event_design, self.event, ASCII)

	def test_outsider_cannot_read(self):
		with self.set_user(self.outsider):
			self.assertRaises(CannotManageEvent, get_event_design, self.event)
