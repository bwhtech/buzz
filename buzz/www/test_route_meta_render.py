import json
import re
from html import unescape
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_url, set_request
from frappe.website.serve import get_response_content

from buzz.events.doctype.buzz_team.buzz_team import create_personal_team_for
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzScheduleFactory,
	BuzzTeamFactory,
	EventTalkFactory,
	UserFactory,
	WebsiteRouteMetaFactory,
)
from buzz.www.route_meta import clear_route_meta_cache

META_TAG = re.compile(r'<meta (?:property|name)="([^"]*)" content="([^"]*)">')
CANONICAL = re.compile(r'<link rel="canonical" href="([^"]*)">')
LD_JSON = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.DOTALL)


def json_ld_types(html: str) -> list[str]:
	return [json.loads(block)["@type"] for block in LD_JSON.findall(html)]


def head_tags(html: str) -> list[tuple[str, str]]:
	canonical = [("canonical", url) for url in CANONICAL.findall(html)]
	return [(key, unescape(value)) for key, value in META_TAG.findall(html) + canonical]


class RouteMetaRenderTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		# Registered first so it runs after the rollback, which does not touch Redis.
		cls.addClassCleanup(clear_route_meta_cache)
		super().setUpClass()

	def setUp(self):
		# CI never runs bench build, so there is no assets.json for bundled_asset to read
		assets_patch = patch("frappe.utils.get_assets_json", return_value={})
		assets_patch.start()
		self.addCleanup(assets_patch.stop)

	def render(self, path: str) -> str:
		with self.set_user("Guest"):
			set_request(method="GET", path=path)
			return get_response_content(path)

	def add_route_meta(self, route: str, tags: dict[str, str]):
		frappe.delete_doc_if_exists("Website Route Meta", route)
		rows = [{"key": key, "value": value} for key, value in tags.items()]
		return WebsiteRouteMetaFactory.create(name=route, meta_tags=rows)

	def assert_single_tags(self, html: str, expected: dict[str, str]):
		tags = head_tags(html)
		for key, value in expected.items():
			self.assertEqual([found for name, found in tags if name == key], [value], key)

	def assert_without_tags(self, html: str, *keys: str):
		present = dict(head_tags(html))
		for key in keys:
			self.assertNotIn(key, present)


class TestEventRouteMetaRender(RouteMetaRenderTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		owner = UserFactory.create_once("route-meta-owner@example.com").name
		team = BuzzTeamFactory.create_owned_by(owner).name
		cls.event = BuzzEventFactory.create(team=team, banner_image="/files/event-banner.png")
		cls.path = f"/events/{cls.event.route}"

	def test_override_image_replaces_the_default_and_keeps_the_rest(self):
		before = dict(head_tags(self.render(self.path)))
		self.add_route_meta(self.path.strip("/"), {"og:image": "/files/custom-og.png"})

		html = self.render(self.path)

		tags = dict(head_tags(html))
		self.assertTrue(before["og:image"].endswith("/files/event-banner.png"))
		self.assertTrue(tags["og:image"].endswith("/files/custom-og.png"))
		self.assert_single_tags(html, {"og:url": before["og:url"], "canonical": before["canonical"]})
		self.assert_without_tags(html, "og:image:alt")
		self.assertIn("application/ld+json", html)

	def test_override_values_are_escaped_not_stripped(self):
		record = self.add_route_meta(self.path.strip("/"), {"og:title": "Placeholder"})
		payload = '"><script>alert(1)</script>'
		# Written past the save sanitizer, so only the template's escaping is under test.
		frappe.db.set_value("Website Meta Tag", record.meta_tags[0].name, "value", payload)
		clear_route_meta_cache()

		html = self.render(self.path)

		self.assertNotIn(payload, html)
		self.assertIn('content="&#34;&gt;&lt;script&gt;alert(1)&lt;/script&gt;"', html)
		self.assert_single_tags(html, {"og:title": payload})

	def test_open_graph_namespaces_render_as_property_attributes(self):
		self.add_route_meta(self.path.strip("/"), {"article:author": "Buzz", "robots": "noindex"})

		html = self.render(self.path)

		self.assertIn('<meta property="article:author" content="Buzz">', html)
		self.assertIn('<meta name="robots" content="noindex">', html)

	def test_deleting_the_record_restores_the_page(self):
		before = head_tags(self.render(self.path))
		record = self.add_route_meta(self.path.strip("/"), {"og:title": "Temporary", "robots": "noindex"})
		self.assertNotEqual(head_tags(self.render(self.path)), before)

		record.delete()

		self.assertEqual(head_tags(self.render(self.path)), before)

	def test_schedule_page_has_its_own_canonical_and_route_meta(self):
		self.publish_schedule()
		path = f"{self.path}/schedule"
		self.add_route_meta(path.strip("/"), {"og:description": "Custom schedule"})

		tags = dict(head_tags(self.render(path)))

		self.assertTrue(tags["canonical"].endswith(path))
		self.assertEqual(tags["og:url"], tags["canonical"])
		self.assertEqual(tags["og:title"], f"Schedule · {self.event.title}")
		self.assertEqual(tags["description"], f"Schedule of {self.event.title}")
		self.assertEqual(tags["og:description"], "Custom schedule")
		self.assertTrue(tags["og:image"].endswith("/files/event-banner.png"))

	def test_event_page_has_one_event_json_ld(self):
		self.assertEqual(json_ld_types(self.render(self.path)), ["Event"])

	def test_schedule_json_ld_lists_sessions_and_breadcrumbs(self):
		self.publish_schedule()
		html = self.render(f"{self.path}/schedule")

		self.assertEqual(json_ld_types(html), ["Event", "BreadcrumbList"])
		event, trail = (json.loads(block) for block in LD_JSON.findall(html))
		self.assertEqual([s["name"] for s in event["subEvent"]], ["Opening Talk"])
		self.assertIn("T10:00:00", event["subEvent"][0]["startDate"])
		self.assertEqual([crumb["position"] for crumb in trail["itemListElement"]], [1, 2, 3])

	def publish_schedule(self):
		if frappe.db.exists("Buzz Schedule", {"event": self.event.name}):
			return
		schedule = BuzzScheduleFactory.create(event=str(self.event.name), is_published=1)
		slot = {"type": "Break", "title": "Coffee", "all_tracks": 1}
		times = {"date": self.event.start_date, "start_time": "09:00:00", "end_time": "09:30:00"}
		schedule.append("items", slot | times)
		talk_doc = EventTalkFactory.create(
			event=str(self.event.name), title="Opening Talk", description="<p>Welcome</p>"
		)
		talk = {
			"type": "Talk",
			"title": "Opening Talk",
			"reference_doctype": "Event Talk",
			"reference_document": talk_doc.name,
			"all_tracks": 1,
			"date": self.event.start_date,
			"start_time": "10:00:00",
			"end_time": "10:45:00",
		}
		schedule.append("items", talk)
		schedule.save()


class TestPageRouteMetaRender(RouteMetaRenderTestCase):
	def test_discover_takes_route_meta_for_guests(self):
		self.add_route_meta("discover", {"og:image": "/files/discover-og.png", "og:title": "Custom Discover"})

		html = self.render("/discover")

		tags = dict(head_tags(html))
		self.assertTrue(tags["og:image"].startswith("http"))
		self.assertTrue(tags["og:image"].endswith("/files/discover-og.png"))
		self.assert_single_tags(html, {"og:title": "Custom Discover", "twitter:card": "summary_large_image"})
		self.assert_single_tags(html, {"og:type": "website", "canonical": tags["og:url"]})
		self.assertEqual(json_ld_types(html), ["WebSite", "Organization"])

	def test_team_page_without_an_image_renders_the_shipped_buzz_image(self):
		team = BuzzTeamFactory.create_owned_by(None, "community")

		html = self.render(f"/{team.route}")

		self.assertEqual(json_ld_types(html), ["Organization", "BreadcrumbList"])
		expected = {"og:image": get_url("/assets/buzz/images/og/buzz.png")}
		expected |= {"og:image:width": "1200", "og:image:height": "630"}
		self.assert_single_tags(html, expected | {"twitter:card": "summary_large_image"})

	def test_team_page_override_image_drops_stale_size(self):
		team = BuzzTeamFactory.create_owned_by(None, "community")
		frappe.db.set_value("Buzz Team", team.name, "og_image", "/files/og-stale.png")
		path = f"/{team.route}"
		self.assertIn("og:image:width", dict(head_tags(self.render(path))))
		self.add_route_meta(team.route, {"og:image": "/files/team-og.png"})

		html = self.render(path)

		self.assertTrue(dict(head_tags(html))["og:image"].endswith("/files/team-og.png"))
		self.assert_without_tags(html, "og:image:width", "og:image:height", "twitter:image")

	def test_profile_route_meta_applies_to_that_profile_only(self):
		self.enterContext(self.change_settings("Buzz Settings", enable_personal_teams=1))
		customised = self.create_profile("route-meta-profile@example.com")
		untouched = self.create_profile("route-meta-other@example.com")
		self.add_route_meta(f"@{customised.username}", {"og:description": "Custom bio"})

		html = self.render(f"/@{customised.username}")
		other = self.render(f"/@{untouched.username}")

		self.assert_single_tags(html, {"og:type": "profile", "og:description": "Custom bio"})
		self.assert_single_tags(html, {"og:title": customised.full_name})
		self.assertEqual(json_ld_types(html), ["Person"])
		self.assertNotEqual(dict(head_tags(other))["og:description"], "Custom bio")

	def create_profile(self, email: str):
		user = UserFactory.create_once(email)
		create_personal_team_for(user.name)
		return frappe.get_doc("User", user.name)
