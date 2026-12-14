from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from buzz.tests.factories import BuzzEventFactory, BuzzTeamFactory

MEETING_CONTROLLER = "zoom_integration.zoom_integration.doctype.zoom_meeting.zoom_meeting"
WEBINAR_CONTROLLER = "zoom_integration.zoom_integration.doctype.zoom_webinar.zoom_webinar.ZoomWebinar"


class TestBuzzEventZoomMeeting(IntegrationTestCase):
	def setUp(self):
		self.event = BuzzEventFactory.create()

	def test_create_meeting_on_zoom_links_meeting_to_event(self):
		from zoom_integration.tests.zoom_fixtures import create_meeting_response

		response = create_meeting_response()
		with patch(f"{MEETING_CONTROLLER}.create_zoom_session", return_value=response):
			meeting = self.event.create_meeting_on_zoom()

		self.event.reload()
		self.assertEqual(self.event.zoom_meeting, meeting.name)
		self.assertEqual(meeting.zoom_meeting_id, str(response["id"]))

	def test_event_stores_the_zoom_meeting_id_the_desk_link_is_built_from(self):
		from zoom_integration.tests.zoom_fixtures import create_meeting_response

		response = create_meeting_response()
		with patch(f"{MEETING_CONTROLLER}.create_zoom_session", return_value=response):
			self.event.create_meeting_on_zoom()

		self.event.reload()
		self.assertEqual(self.event.zoom_meeting, str(response["id"]))

	def test_update_event_schedule_pushes_to_zoom_meeting(self):
		from zoom_integration.tests.zoom_fixtures import CREATE_MEETING_RESPONSE

		with patch(f"{MEETING_CONTROLLER}.create_zoom_session", return_value=CREATE_MEETING_RESPONSE):
			self.event.create_meeting_on_zoom()

		# No reload(): Time fields come back as timedelta and fail the time check.
		with patch(f"{MEETING_CONTROLLER}.update_zoom_session") as update_zoom_session:
			self.event.end_time = "12:00:00"
			self.event.save()

		update_zoom_session.assert_called_once()
		self.assertEqual(update_zoom_session.call_args.args[0], "meetings")

	def test_overnight_meeting_spans_both_days(self):
		from zoom_integration.tests.zoom_fixtures import create_meeting_response

		day = add_days(today(), 10)
		event = BuzzEventFactory.create(
			start_date=day, end_date=add_days(day, 1), start_time="22:00:00", end_time="02:00:00"
		)

		with patch(
			f"{MEETING_CONTROLLER}.create_zoom_session", return_value=create_meeting_response()
		) as create_zoom_session:
			meeting = event.create_meeting_on_zoom()

		self.assertEqual(meeting.duration, 14400)
		self.assertEqual(create_zoom_session.call_args.args[1]["duration"], 240)

	def test_moving_the_end_date_pushes_to_zoom_meeting(self):
		from zoom_integration.tests.zoom_fixtures import create_meeting_response

		day = add_days(today(), 10)
		event = BuzzEventFactory.create(
			start_date=day, end_date=day, start_time="10:00:00", end_time="11:00:00"
		)
		with patch(f"{MEETING_CONTROLLER}.create_zoom_session", return_value=create_meeting_response()):
			event.create_meeting_on_zoom()

		with patch(f"{MEETING_CONTROLLER}.update_zoom_session") as update_zoom_session:
			event.end_date = add_days(day, 1)
			event.save()

		update_zoom_session.assert_called_once()
		self.assertEqual(update_zoom_session.call_args.args[2]["duration"], 25 * 60)

	def test_webinar_template_comes_from_the_events_team(self):
		template = self.create_webinar_template()
		BuzzTeamFactory.set_settings(self.event.team, {"default_webinar_template": template})
		# Rollback restores the row but not its cached copy.
		self.addCleanup(frappe.clear_document_cache, "Buzz Team Settings", self.event.team)

		with patch(
			f"{WEBINAR_CONTROLLER}.create_webinar_on_zoom",
			autospec=True,
			side_effect=self.set_fake_webinar_id,
		):
			webinar = self.event.create_webinar_on_zoom()

		self.assertEqual(webinar.template, template)

	def test_update_event_schedule_pushes_to_zoom_webinar(self):
		template = self.create_webinar_template()
		BuzzTeamFactory.set_settings(self.event.team, {"default_webinar_template": template})
		self.addCleanup(frappe.clear_document_cache, "Buzz Team Settings", self.event.team)

		def set_unique_webinar_id(webinar):
			webinar.zoom_webinar_id = frappe.generate_hash(length=10)

		with patch(
			f"{WEBINAR_CONTROLLER}.create_webinar_on_zoom",
			autospec=True,
			side_effect=set_unique_webinar_id,
		):
			webinar = self.event.create_webinar_on_zoom()

		with patch(
			f"{WEBINAR_CONTROLLER}.update_webinar_on_zoom_if_applicable", autospec=True
		) as mock_update:
			self.event.end_time = "12:00:00"
			self.event.save()

		mock_update.assert_called_once()
		self.assertEqual(frappe.db.get_value("Zoom Webinar", webinar.name, "duration"), 7200)

	def test_updating_non_schedule_field_skips_zoom_updates(self):
		from zoom_integration.tests.zoom_fixtures import create_meeting_response

		with patch(f"{MEETING_CONTROLLER}.create_zoom_session", return_value=create_meeting_response()):
			self.event.create_meeting_on_zoom()

		with patch(f"{MEETING_CONTROLLER}.update_zoom_session") as update_zoom_session:
			self.event.title = "Updated Event Title"
			self.event.save()

		update_zoom_session.assert_not_called()

	def test_creating_zoom_session_requires_a_schedule(self):
		unscheduled = BuzzEventFactory.create(start_date=None, start_time=None, end_time=None)

		with self.assertRaises(frappe.ValidationError):
			unscheduled.create_meeting_on_zoom()
		with self.assertRaises(frappe.ValidationError):
			unscheduled.create_webinar_on_zoom()

	def create_webinar_template(self) -> str:
		"""Zoom is an optional app, so Buzz owns no factory for its doctypes."""
		name = f"Webinar Template {frappe.generate_hash(length=6)}"
		frappe.get_doc(doctype="Zoom Webinar Template", id=name, title=name, type=1).insert()
		return name

	@staticmethod
	def set_fake_webinar_id(webinar):
		"""Replaces the Zoom API call; validation needs the id."""
		webinar.zoom_webinar_id = "1234567890"
