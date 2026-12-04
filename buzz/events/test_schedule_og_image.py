import io
import os
import re
import tempfile
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_url, set_request
from frappe.website.serve import get_response_content
from PIL import Image

from buzz.events.og_image import clear
from buzz.events.og_image import generate as generate_event_og
from buzz.events.schedule_og_image import ScheduleOgImage, generate
from buzz.tests.factories import BuzzEventFactory, BuzzScheduleFactory, WebsiteRouteMetaFactory
from buzz.www.route_meta import clear_route_meta_cache

META_TAG = re.compile(r'<meta (?:property|name)="([^"]*)" content="([^"]*)">')


class TestScheduleOgImage(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		cls.addClassCleanup(clear_route_meta_cache)
		super().setUpClass()

	def setUp(self):
		self.enterContext(patch("frappe.utils.get_assets_json", return_value={}))
		self.event = frappe.get_doc("Buzz Event", BuzzEventFactory.create().name)
		self.schedule = self.create_schedule()

	def tearDown(self):
		if frappe.db.exists("Buzz Schedule", self.schedule.name):
			clear(frappe.get_doc("Buzz Schedule", self.schedule.name))
		if frappe.db.exists("Buzz Event", self.event.name):
			clear(frappe.get_doc("Buzz Event", self.event.name))

	def create_schedule(self):
		schedule = BuzzScheduleFactory.create(event=str(self.event.name), is_published=1)
		self.append_session(schedule, "Opening Keynote", "09:00:00", "10:00:00")
		schedule.save()
		return schedule

	def append_session(self, schedule, title: str, start_time: str, end_time: str):
		schedule.append(
			"items",
			{
				"date": self.event.start_date,
				"type": "Talk",
				"title": title,
				"all_tracks": 1,
				"start_time": start_time,
				"end_time": end_time,
			},
		)

	def og_image(self) -> str | None:
		return frappe.db.get_value("Buzz Schedule", self.schedule.name, "og_image")

	def og_files(self) -> list[str]:
		return frappe.get_all(
			"File",
			filters={
				"attached_to_doctype": "Buzz Schedule",
				"attached_to_name": self.schedule.name,
				"attached_to_field": "og_image",
			},
			pluck="file_url",
		)

	def render_schedule_tags(self) -> dict[str, str]:
		path = f"/events/{self.event.route}/schedule"
		with self.set_user("Guest"):
			set_request(method="GET", path=path)
			return dict(META_TAG.findall(get_response_content(path)))

	def test_renders_a_share_sized_png(self):
		content = ScheduleOgImage(frappe.get_doc("Buzz Schedule", self.schedule.name)).render()
		self.assertEqual(Image.open(io.BytesIO(content)).size, (1200, 630))

	def test_unchanged_schedule_keeps_its_image(self):
		generate(self.schedule.name)
		first = self.og_image()
		self.assertTrue(first)
		generate(self.schedule.name)

		self.assertEqual((self.og_image(), self.og_files()), (first, [first]))

	def test_changed_session_count_replaces_the_image(self):
		generate(self.schedule.name)
		first = self.og_image()
		schedule = frappe.get_doc("Buzz Schedule", self.schedule.name)
		self.append_session(schedule, "Second Talk", "10:30:00", "11:30:00")
		schedule.save()

		generate(self.schedule.name)
		self.assertNotEqual(self.og_image(), first)
		self.assertEqual(self.og_files(), [self.og_image()])

	def test_unpublished_schedule_clears_the_image(self):
		generate(self.schedule.name)
		frappe.db.set_value("Buzz Schedule", self.schedule.name, "is_published", 0)

		generate(self.schedule.name)
		self.assertIsNone(self.og_image())
		self.assertEqual(self.og_files(), [])

	def test_saving_schedule_queues_a_render(self):
		schedule = frappe.get_doc("Buzz Schedule", self.schedule.name)
		with patch("frappe.in_test", False), patch("frappe.enqueue") as enqueue:
			schedule.save()
		self.assertEqual(enqueue.call_args.kwargs["schedule_name"], self.schedule.name)

	def test_event_og_generation_enqueues_published_schedule(self):
		with patch("frappe.in_test", False), patch("frappe.enqueue") as enqueue:
			generate_event_og(str(self.event.name))
		schedule_calls = [
			call
			for call in enqueue.call_args_list
			if call.args[0] == "buzz.events.schedule_og_image.generate"
		]
		self.assertEqual([call.kwargs["schedule_name"] for call in schedule_calls], [self.schedule.name])

	def test_unpublishing_the_event_clears_the_schedule_image(self):
		generate(self.schedule.name)
		frappe.db.set_value("Buzz Event", self.event.name, "is_published", 0)
		with patch("frappe.in_test", False), patch("frappe.enqueue") as enqueue:
			generate_event_og(str(self.event.name))
		self.assertEqual(enqueue.call_args.kwargs["schedule_name"], self.schedule.name)

		generate(self.schedule.name)
		self.assertIsNone(self.og_image())

	def test_schedule_page_without_an_image_gets_the_shipped_buzz_image(self):
		frappe.db.set_value(
			"Buzz Event", self.event.name, {"meta_image": "", "banner_image": "", "card_image": ""}
		)
		tags = self.render_schedule_tags()

		self.assertEqual(tags["og:image"], get_url("/assets/buzz/images/og/buzz.png"))
		self.assertEqual((tags["og:image:width"], tags["og:image:height"]), ("1200", "630"))
		self.assertEqual(tags["twitter:card"], "summary_large_image")

	def test_schedule_page_image_precedence_and_route_meta_override(self):
		with tempfile.TemporaryDirectory() as directory:
			root = os.path.join(os.path.realpath(directory), "og")
			os.makedirs(root, exist_ok=True)
			Image.new("RGB", (1200, 630)).save(os.path.join(root, "event.png"))
			Image.new("RGB", (1200, 630)).save(os.path.join(root, "schedule.png"))

			with patch("buzz.events.default_og_image.og_images_root", return_value=root):
				static_tags = self.render_schedule_tags()
				self.assertEqual(static_tags["og:image"], get_url("/assets/buzz/images/og/schedule.png"))

				frappe.db.set_value("Buzz Event", self.event.name, "banner_image", "/files/event-banner.png")
				event_tags = self.render_schedule_tags()
				self.assertTrue(event_tags["og:image"].endswith("/files/event-banner.png"))
				self.assertEqual(event_tags["og:image:alt"], f"Schedule · {self.event.title}")

				generate(self.schedule.name)
				dynamic_tags = self.render_schedule_tags()
				self.assertTrue(dynamic_tags["og:image"].endswith(self.og_image()))
				self.assertEqual(
					(dynamic_tags["og:image:width"], dynamic_tags["og:image:height"]), ("1200", "630")
				)

				WebsiteRouteMetaFactory.create(
					name=f"events/{self.event.route}/schedule",
					meta_tags=[{"key": "og:image", "value": "/files/override-schedule.png"}],
				)
				override_tags = self.render_schedule_tags()
				self.assertTrue(override_tags["og:image"].endswith("/files/override-schedule.png"))
				self.assertNotIn("og:image:width", override_tags)
