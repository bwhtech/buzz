from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_url, set_request
from frappe.website.serve import get_response_content

from buzz.tests.factories import WebsiteRouteMetaFactory
from buzz.www.route_meta import PageMeta, static_image

PAGE_TAGS = {
	"description": "Page description",
	"og:title": "Page title",
	"og:image": "https://example.com/page.png",
	"og:image:width": 400,
	"og:image:height": 400,
	"twitter:card": "summary",
}


def record(route: str, tags: dict) -> str:
	rows = [{"key": key, "value": value} for key, value in tags.items()]
	return WebsiteRouteMetaFactory.create(name=route, meta_tags=rows).name


class TestPageMeta(IntegrationTestCase):
	def test_without_a_record_the_page_keeps_its_tags(self):
		self.assertEqual(
			PageMeta("/nothing-here", PAGE_TAGS).merged(), {k: str(v) for k, v in PAGE_TAGS.items()}
		)

	def test_a_page_without_an_image_shares_the_buzz_image(self):
		tags = PageMeta("/nothing-here", {"og:title": "Schedule", "twitter:card": "summary"}).merged()
		self.assertEqual(tags["og:image"], static_image("buzz"))
		self.assertEqual((tags["og:image:width"], tags["og:image:height"]), ("1200", "630"))
		self.assertEqual(tags["twitter:card"], "summary_large_image")

	def test_a_record_replaces_tags_one_by_one_and_adds_its_own(self):
		route = record(
			f"meta-{frappe.generate_hash(length=8)}", {"og:title": "Record title", "keywords": "events"}
		)
		tags = PageMeta(f"/{route}/", PAGE_TAGS).merged()
		self.assertEqual(tags["og:title"], "Record title")
		self.assertEqual(tags["description"], "Page description")
		self.assertEqual(tags["keywords"], "events")

	def test_a_record_image_drops_the_page_image_details(self):
		route = record(f"meta-{frappe.generate_hash(length=8)}", {"og:image": "/files/launch.png"})
		tags = PageMeta(route, PAGE_TAGS).merged()
		self.assertEqual(tags["og:image"], get_url("/files/launch.png"))
		self.assertNotIn("og:image:width", tags)
		self.assertEqual(tags["twitter:card"], "summary_large_image")

	def test_tags_print_as_property_or_name(self):
		attributes = {tag["key"]: tag["attribute"] for tag in PageMeta("", PAGE_TAGS).as_list()}
		self.assertEqual((attributes["og:title"], attributes["description"]), ("property", "name"))


class TestRouteMetaOnPages(IntegrationTestCase):
	def setUp(self):
		# CI never runs bench build, so there is no assets.json for bundled_asset to read
		assets_patch = patch("frappe.utils.get_assets_json", return_value={})
		assets_patch.start()
		self.addCleanup(assets_patch.stop)

	def render(self, path: str) -> str:
		set_request(method="GET", path=path)
		return get_response_content(path)

	def test_discover_shares_its_own_image(self):
		frappe.delete_doc_if_exists("Website Route Meta", "discover")
		html = self.render("/discover")
		self.assertIn(f'property="og:image" content="{static_image("discover")}"', html)

	def test_a_record_for_discover_changes_what_it_shares(self):
		frappe.delete_doc_if_exists("Website Route Meta", "discover")
		record("discover", {"og:title": "Find your people"})
		html = self.render("/discover")
		self.assertIn('property="og:title" content="Find your people"', html)
		self.assertEqual(html.count('property="og:title"'), 1)
