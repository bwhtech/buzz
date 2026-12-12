from urllib.parse import quote

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_url

from buzz.tests.factories import WebsiteRouteMetaFactory
from buzz.www.route_meta import (
	all_route_meta,
	apply_route_meta,
	clear_route_meta_cache,
	default_meta_tags,
	merge_meta_tags,
)


def route_meta_for(route: str) -> list[tuple[str, str]]:
	return all_route_meta().get(route, [])


def meta_tag_rows(**tags: str) -> list[dict]:
	return [{"key": key, "value": value} for key, value in tags.items()]


class TestMergeMetaTags(IntegrationTestCase):
	def test_defaults_keep_order_and_drop_empty_values(self):
		context = frappe._dict(
			title="Page title",
			brand={"name": "Buzz"},
			meta={"url": "https://example.com/discover", "description": ""},
		)

		self.assertEqual(
			merge_meta_tags(default_meta_tags(context), []),
			[
				("og:type", "website"),
				("og:site_name", "Buzz"),
				("og:title", "Page title"),
				("og:url", "https://example.com/discover"),
				("twitter:card", "summary"),
			],
		)

	def test_page_robots_tag_can_be_overridden(self):
		defaults = default_meta_tags({"meta": {"robots": "noindex, follow"}})
		self.assertEqual(dict(merge_meta_tags(defaults, []))["robots"], "noindex, follow")
		self.assertEqual(dict(merge_meta_tags(defaults, [("robots", "index")]))["robots"], "index")

	def test_default_image_carries_size_and_large_card(self):
		meta = {"image": "https://example.com/a.png", "image_size": (1200, 630), "image_alt": "Banner"}

		tags = dict(merge_meta_tags(default_meta_tags({"meta": meta}), []))

		self.assertEqual(tags["og:image:width"], "1200")
		self.assertEqual(tags["og:image:height"], "630")
		self.assertEqual(tags["og:image:alt"], "Banner")
		self.assertEqual(tags["twitter:card"], "summary_large_image")

	def test_override_replaces_tag_in_place(self):
		defaults = {"description": "Old", "og:title": "Old title", "og:url": "https://example.com"}

		tags = merge_meta_tags(defaults, [("og:title", "New title"), ("description", "New")])

		self.assertEqual(
			tags, [("description", "New"), ("og:title", "New title"), ("og:url", "https://example.com")]
		)

	def test_override_appends_extra_tags_in_order(self):
		overrides = [("robots", "noindex"), ("og:locale", "en_IN")]

		tags = merge_meta_tags({"og:title": "Title"}, overrides)

		self.assertEqual(tags, [("og:title", "Title"), *overrides])

	def test_relative_image_becomes_encoded_full_url(self):
		tags = dict(merge_meta_tags({}, [("og:image", "/files/my banner.png")]))

		self.assertEqual(tags["og:image"], get_url(quote("/files/my banner.png")))
		self.assertIn("/files/my%20banner.png", tags["og:image"])

	def test_override_image_promotes_twitter_card(self):
		for key in ("og:image", "twitter:image"):
			tags = dict(merge_meta_tags({"twitter:card": "summary"}, [(key, "/files/a.png")]))
			self.assertEqual(tags["twitter:card"], "summary_large_image")

	def test_explicit_twitter_card_wins(self):
		overrides = [("og:image", "/files/a.png"), ("twitter:card", "summary")]

		tags = dict(merge_meta_tags({"twitter:card": "summary"}, overrides))

		self.assertEqual(tags["twitter:card"], "summary")

	def test_override_image_drops_stale_companions(self):
		defaults = {
			"og:image": "https://example.com/old.png",
			"og:image:width": "1200",
			"og:image:height": "630",
			"og:image:alt": "Old",
		}
		overrides = [("og:image", "https://example.com/new.png"), ("og:image:alt", "New")]

		tags = dict(merge_meta_tags(defaults, overrides))

		self.assertEqual(tags["og:image:alt"], "New")
		self.assertNotIn("og:image:width", tags)
		self.assertNotIn("og:image:height", tags)

	def test_any_image_override_drops_stale_size_and_alt(self):
		defaults = {"og:image:width": "1200", "og:image:height": "630", "og:image:alt": "Old"}

		tags = dict(merge_meta_tags(defaults, [("twitter:image", "/files/a.png")]))

		self.assertNotIn("og:image:width", tags)
		self.assertNotIn("og:image:height", tags)
		self.assertNotIn("og:image:alt", tags)

	def test_newlines_are_replaced_and_empty_overrides_skipped(self):
		overrides = [
			("description", " First\r\nSecond\nThird "),
			("og:title", "  \n "),
			("og:type", None),
			("  ", "No key"),
		]

		tags = merge_meta_tags({"og:title": "Title", "og:type": "website"}, overrides)

		self.assertEqual(
			tags, [("og:title", "Title"), ("og:type", "website"), ("description", "First Second Third")]
		)


class TestRouteMeta(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		# Registered first so it runs after the rollback, which does not touch Redis.
		cls.addClassCleanup(clear_route_meta_cache)
		super().setUpClass()

	def set_request_path(self, path: str | None) -> None:
		self.addCleanup(setattr, frappe.local, "path", getattr(frappe.local, "path", None))
		frappe.local.path = path

	def page_context(self, **values) -> frappe._dict:
		values.setdefault("meta", {"url": get_url("/discover")})
		return frappe._dict(body_class="event-page", **values)

	def test_cache_is_cleared_on_insert_update_rename_and_delete(self):
		route = f"test-route-{frappe.generate_hash(length=8)}"
		self.assertEqual(route_meta_for(route), [])

		record = WebsiteRouteMetaFactory.create(name=route, meta_tags=meta_tag_rows(robots="all"))
		self.assertEqual(route_meta_for(route), [("robots", "all")])

		record.meta_tags[0].value = "noindex"
		record.save()
		self.assertEqual(route_meta_for(route), [("robots", "noindex")])

		renamed = f"{route}-renamed"
		frappe.rename_doc("Website Route Meta", route, renamed)
		self.assertEqual(route_meta_for(route), [])
		self.assertEqual(route_meta_for(renamed), [("robots", "noindex")])

		frappe.delete_doc("Website Route Meta", renamed)
		self.assertEqual(route_meta_for(renamed), [])

	def test_guest_reads_route_meta(self):
		record = WebsiteRouteMetaFactory.create(meta_tags=meta_tag_rows(robots="noindex"))

		with self.set_user("Guest"):
			self.assertEqual(route_meta_for(record.name), [("robots", "noindex")])

	def test_apply_uses_request_path_over_meta_url(self):
		record = WebsiteRouteMetaFactory.create(meta_tags=meta_tag_rows(**{"og:title": "Custom"}))
		self.set_request_path(record.name)
		context = self.page_context(title="Discover")

		apply_route_meta(context)

		self.assertEqual(dict(context.page_meta_tags)["og:title"], "Custom")

	def test_apply_falls_back_to_meta_url(self):
		record = WebsiteRouteMetaFactory.create(meta_tags=meta_tag_rows(robots="noindex"))
		self.set_request_path(None)
		context = self.page_context(meta={"url": get_url(f"/{record.name}")})

		apply_route_meta(context)

		self.assertIn(("robots", "noindex"), context.page_meta_tags)

	def test_apply_resolves_home_page_to_its_route(self):
		frappe.delete_doc_if_exists("Website Route Meta", "discover")
		WebsiteRouteMetaFactory.create(name="discover", meta_tags=meta_tag_rows(robots="noindex"))
		# PathResolver sets this for "/" when the home page is "discover".
		self.set_request_path("discover")
		context = self.page_context(meta={"url": get_url("/")})

		apply_route_meta(context)

		self.assertIn(("robots", "noindex"), context.page_meta_tags)

	def test_apply_skips_other_pages(self):
		for context in (frappe._dict(meta={"url": get_url("/about")}), self.page_context(meta=None)):
			apply_route_meta(context)
			self.assertNotIn("page_meta_tags", context)

	def test_apply_is_registered_as_website_context_hook(self):
		self.assertIn("buzz.www.route_meta.apply_route_meta", frappe.get_hooks("update_website_context"))
