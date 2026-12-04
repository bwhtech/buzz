import io
import os
import re
import tempfile
from unittest.mock import MagicMock, patch

import frappe
import requests
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_url, set_request, today
from frappe.website.serve import get_response_content
from frappe.website.utils import cleanup_page_name
from PIL import Image, ImageDraw

from buzz.events.city_og_image import (
	RENDER_VERSION,
	CityOgImage,
	cache_key,
	city_slug,
	existing_city_files,
	fetch_map_backdrop,
	fitted_city_font,
	generate,
	get_city_og_url,
	is_drawable_in_joan,
)
from buzz.events.doctype.event_venue.city_page import CityPage, city_routes
from buzz.events.og_image import delete_files
from buzz.tests.factories import BuzzEventFactory, BuzzTeamFactory, EventVenueFactory, WebsiteRouteMetaFactory
from buzz.www.route_meta import clear_route_meta_cache

META_TAG = re.compile(r'<meta (?:property|name)="([^"]*)" content="([^"]*)">')


def synthetic_tile_png(line_color: str = "#404040") -> bytes:
	tile = Image.new("RGB", (256, 256), "#eaeaea")
	draw = ImageDraw.Draw(tile)
	for offset in range(16, 256, 48):
		draw.line([(offset, 0), (offset, 255)], fill=line_color, width=3)
		draw.line([(0, offset), (255, offset)], fill=line_color, width=3)
	buffer = io.BytesIO()
	tile.save(buffer, "PNG")
	return buffer.getvalue()


def mock_tile_response(payload: bytes, status_code: int = 200) -> MagicMock:
	response = MagicMock()
	response.content = payload
	response.status_code = status_code
	if status_code >= 400:
		response.raise_for_status.side_effect = requests.HTTPError(f"HTTP {status_code}")
	return response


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

	def set_venue_coordinates(self, latitude: float, longitude: float):
		venue = frappe.get_doc("Event Venue", self.venue.name)
		venue.latitude = latitude
		venue.longitude = longitude
		venue.save()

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

	def test_renders_a_share_sized_png_with_v2_hash(self):
		self.assertEqual(RENDER_VERSION, 2)
		self.set_venue_coordinates(12.97164, 77.59456)
		image = CityOgImage(self.city)
		self.assertEqual(image.hash_parts(), [self.city, [77.595, 12.972]])
		content = image.render()
		self.assertEqual(Image.open(io.BytesIO(content)).size, (1200, 630))

	def test_generates_public_file_and_populates_cache(self):
		self.create_upcoming_event()
		url = generate(self.city)

		self.assertTrue(url)
		self.assertEqual(self.city_files(), [url])
		self.assertEqual(frappe.cache.get_value(cache_key(self.city)), url)

	def test_event_count_change_skips_rerender_but_center_shift_replaces_file(self):
		self.set_venue_coordinates(12.9716, 77.5946)
		backdrop_a = Image.new("RGB", (1200, 630), "#ececec")
		backdrop_b = Image.new("RGB", (1200, 630), "#dfe4ea")
		with patch("buzz.events.city_og_image.fetch_map_backdrop", return_value=backdrop_a):
			first = generate(self.city)
			self.create_upcoming_event()
			after_event = generate(self.city)
		self.assertEqual((first, self.city_files()), (after_event, [first]))

		self.set_venue_coordinates(13.0200, 77.6400)
		with patch("buzz.events.city_og_image.fetch_map_backdrop", return_value=backdrop_b):
			after_shift = generate(self.city)
		self.assertNotEqual(first, after_shift)
		self.assertEqual(self.city_files(), [after_shift])

	def test_renders_map_backdrop_and_attribution_when_tiles_succeed(self):
		self.set_venue_coordinates(12.9716, 77.5946)
		tile_bytes = synthetic_tile_png()

		with (
			patch("frappe.in_test", False),
			patch("requests.Session.get", return_value=mock_tile_response(tile_bytes)),
		):
			rendered = Image.open(io.BytesIO(CityOgImage(self.city).render()))

		self.assertEqual(rendered.size, (1200, 630))
		edge_extrema = rendered.crop((0, 0, 200, 100)).convert("L").getextrema()
		self.assertLess(edge_extrema[0], edge_extrema[1])
		attribution_min = rendered.crop((1020, 585, 1190, 625)).convert("L").getextrema()[0]
		self.assertLess(attribution_min, 160)

	def test_falls_back_gracefully_when_offline_or_without_center(self):
		no_center = Image.open(io.BytesIO(CityOgImage(self.city).render()))
		self.assertEqual(no_center.size, (1200, 630))
		self.assertGreater(no_center.crop((1020, 585, 1190, 625)).convert("L").getextrema()[0], 200)

		self.set_venue_coordinates(12.9716, 77.5946)
		with (
			patch("frappe.in_test", False),
			patch("requests.Session.get", side_effect=requests.ConnectionError("offline")),
		):
			self.assertIsNone(fetch_map_backdrop([77.5946, 12.9716]))
			offline_rendered = Image.open(io.BytesIO(CityOgImage(self.city).render()))

		self.assertEqual(offline_rendered.size, (1200, 630))
		self.assertGreater(offline_rendered.crop((1020, 585, 1190, 625)).convert("L").getextrema()[0], 200)

	def test_long_city_name_shrinks_font_to_fit(self):
		self.assertEqual(fitted_city_font("Bengaluru").size, 112)
		long_font = fitted_city_font("Very Long Hypothetical Metropolitan City Name")
		self.assertLess(long_font.size, 112)
		self.assertGreaterEqual(long_font.size, 56)

	def test_cache_miss_falls_back_to_file_table_and_handles_missing_disk_file(self):
		url = generate(self.city)
		frappe.cache.delete_value(cache_key(self.city))

		self.assertEqual(get_city_og_url(self.city), url)
		os.remove(frappe.get_site_path("public", url.lstrip("/")))
		self.assertIsNone(get_city_og_url(self.city))

	def test_city_name_prefix_does_not_match_a_longer_city(self):
		for city in ("New", "New York"):
			self.addCleanup(delete_files, existing_city_files(city_slug(city)))
			self.addCleanup(frappe.cache.delete_value, cache_key(city))
			frappe.cache.delete_value(cache_key(city))
		longer_url = generate("New York")

		self.assertIsNone(get_city_og_url("New"))
		shorter_url = generate("New")
		frappe.cache.delete_value(cache_key("New York"))

		self.assertNotEqual(shorter_url, longer_url)
		self.assertEqual(get_city_og_url("New"), shorter_url)
		self.assertEqual(get_city_og_url("New York"), longer_url)
		self.assertEqual(len(existing_city_files("new")), 1)
		self.assertEqual(len(existing_city_files("new-york")), 1)

	def test_failed_tile_fetch_is_retried_on_the_next_run(self):
		self.set_venue_coordinates(12.9716, 77.5946)
		without_map = generate(self.city)
		self.assertTrue(without_map.endswith("-nomap.png"))

		backdrop = Image.new("RGB", (1200, 630), "#ececec")
		with patch("buzz.events.city_og_image.fetch_map_backdrop", return_value=backdrop):
			with_map = generate(self.city)

		self.assertFalse(with_map.endswith("-nomap.png"))
		self.assertEqual(self.city_files(), [with_map])

	def test_city_without_coordinates_is_not_marked_for_retry(self):
		self.assertFalse(generate(self.city).endswith("-nomap.png"))

	def test_joan_glyph_coverage_decides_whether_a_city_renders(self):
		for city in ("Київ", "Αθήνα"):
			with self.subTest(city):
				self.assertFalse(is_drawable_in_joan(city))
				self.assertFalse(CityOgImage(city).can_render())
		for city in ("Waitākere Ranges", "São Paulo", "Zürich", "Łódź", "İstanbul"):
			with self.subTest(city):
				self.assertTrue(is_drawable_in_joan(city))
		self.assertTrue(CityOgImage("São Paulo").can_render())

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

	def test_city_page_meta_prefers_dynamic_then_city_then_buzz_then_route_meta(self):
		with tempfile.TemporaryDirectory() as directory:
			root = os.path.join(os.path.realpath(directory), "og")
			os.makedirs(root, exist_ok=True)
			Image.new("RGB", (1200, 630)).save(os.path.join(root, "buzz.png"))

			with patch("buzz.events.default_og_image.og_images_root", return_value=root):
				buzz_fallback = CityPage(self.city).meta("Desc")
				self.assertEqual(buzz_fallback["image"], get_url("/assets/buzz/images/og/buzz.png"))
				self.assertEqual(buzz_fallback["image_size"], (1200, 630))

				Image.new("RGB", (1200, 630)).save(os.path.join(root, "city.png"))
				static_meta = CityPage(self.city).meta("Desc")
				self.assertEqual(static_meta["image"], get_url("/assets/buzz/images/og/city.png"))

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
