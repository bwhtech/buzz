import io
import os
import re
import tempfile
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_url, set_request, today
from frappe.website.serve import get_response_content
from frappe.website.utils import cleanup_page_name
from PIL import Image

from buzz.events.city_og_image import (
	CityOgImage,
	cache_key,
	city_slug,
	existing_city_files,
	generate,
	get_city_og_url,
)
from buzz.events.doctype.event_venue.city_page import CityPage, city_routes
from buzz.events.og_image import delete_files
from buzz.tests.factories import BuzzEventFactory, BuzzTeamFactory, EventVenueFactory, WebsiteRouteMetaFactory
from buzz.www.route_meta import clear_route_meta_cache

META_TAG = re.compile(r'<meta (?:property|name)="([^"]*)" content="([^"]*)">')


class TestCityOgImage(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		cls.addClassCleanup(clear_route_meta_cache)
		super().setUpClass()

	def setUp(self):
		self.enterContext(patch("frappe.utils.get_assets_json", return_value={}))
		self.city = f"CityOg {frappe.generate_hash(length=6)}"
		self.slug = city_slug(self.city)
		self.team = BuzzTeamFactory.create_owned_by(team_name="City OG Team").name
		self.venue = EventVenueFactory.create(team=self.team, city=self.city)
		city_routes.clear_cache()

	def tearDown(self):
		delete_files(existing_city_files(self.slug))
		frappe.cache.delete_value(cache_key(self.city))
		city_routes.clear_cache()

	def create_upcoming_event(self):
		day = add_days(today(), 5)
		return BuzzEventFactory.create(
			"in_person", team=self.team, venue=self.venue.name, start_date=day, end_date=day
		)

	def city_files(self) -> list[str]:
		return frappe.get_all(
			"File",
			filters={"file_name": ["like", f"og-city-{self.slug}-%.png"], "is_private": 0},
			pluck="file_url",
		)

	def render_city_tags(self) -> dict[str, str]:
		path = f"/{self.slug}"
		with self.set_user("Guest"):
			set_request(method="GET", path=path)
			return dict(META_TAG.findall(get_response_content(path)))

	def test_renders_a_share_sized_png(self):
		self.create_upcoming_event()
		content = CityOgImage(self.city).render()
		self.assertEqual(Image.open(io.BytesIO(content)).size, (1200, 630))

	def test_generates_public_file_and_populates_cache(self):
		self.create_upcoming_event()
		url = generate(self.city)

		self.assertTrue(url)
		self.assertEqual(self.city_files(), [url])
		self.assertEqual(frappe.cache.get_value(cache_key(self.city)), url)

	def test_unchanged_city_skips_rerender(self):
		self.create_upcoming_event()
		first = generate(self.city)
		second = generate(self.city)

		self.assertEqual((first, self.city_files()), (second, [first]))

	def test_changed_event_count_replaces_previous_file(self):
		first = generate(self.city)
		self.create_upcoming_event()
		second = generate(self.city)

		self.assertNotEqual(first, second)
		self.assertEqual(self.city_files(), [second])

	def test_cache_miss_falls_back_to_file_table_and_handles_missing_disk_file(self):
		url = generate(self.city)
		frappe.cache.delete_value(cache_key(self.city))

		self.assertEqual(get_city_og_url(self.city), url)
		os.remove(frappe.get_site_path("public", url.lstrip("/")))
		self.assertIsNone(get_city_og_url(self.city))

	def test_venue_and_event_updates_enqueue_city_generation(self):
		other_city = f"OtherCity {frappe.generate_hash(length=6)}"
		self.addCleanup(frappe.cache.delete_value, cache_key(other_city))

		with patch("frappe.in_test", False), patch("frappe.enqueue") as enqueue:
			venue = frappe.get_doc("Event Venue", self.venue.name)
			venue.city = other_city
			venue.save()

		queued_cities = {
			call.kwargs["city"]
			for call in enqueue.call_args_list
			if call.args and call.args[0] == "buzz.events.city_og_image.generate"
		}
		self.assertEqual(queued_cities, {self.city, other_city})

		event = frappe.get_doc("Buzz Event", self.create_upcoming_event().name)
		with patch("frappe.in_test", False), patch("frappe.enqueue") as enqueue:
			event.title = "Updated City Event"
			event.save()

		queued_for_event = [
			call.kwargs["city"]
			for call in enqueue.call_args_list
			if call.args and call.args[0] == "buzz.events.city_og_image.generate"
		]
		self.assertEqual(queued_for_event, [other_city])

	def test_city_page_meta_prefers_dynamic_then_static_then_route_meta(self):
		with tempfile.TemporaryDirectory() as directory:
			root = os.path.join(os.path.realpath(directory), "og")
			os.makedirs(root, exist_ok=True)
			Image.new("RGB", (1200, 630)).save(os.path.join(root, "city.png"))

			with patch("buzz.events.default_og_image.og_images_root", return_value=root):
				static_meta = CityPage(self.city).meta("Desc")
				self.assertEqual(static_meta["image"], get_url("/assets/buzz/images/og/city.png"))
				self.assertEqual(static_meta["image_size"], (1200, 630))

				url = generate(self.city)
				dynamic_meta = CityPage(self.city).meta("Desc")
				self.assertEqual(dynamic_meta["image"], get_url(url))
				self.assertEqual(dynamic_meta["image_size"], (1200, 630))
				self.assertEqual(dynamic_meta["card"], "summary_large_image")

		tags = self.render_city_tags()
		self.assertTrue(tags["og:image"].endswith(url))

		WebsiteRouteMetaFactory.create(
			name=cleanup_page_name(self.city),
			meta_tags=[{"key": "og:image", "value": "/files/override-city.png"}],
		)
		override_tags = self.render_city_tags()
		self.assertTrue(override_tags["og:image"].endswith("/files/override-city.png"))
		self.assertNotIn("og:image:width", override_tags)
