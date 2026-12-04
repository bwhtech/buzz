import glob
import os
import re
import tempfile
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_url, set_request
from frappe.website.serve import get_response_content
from PIL import Image

from buzz.events.default_og_image import (
	STATIC_OG_SIZE,
	STATIC_OG_SLOTS,
	og_images_root,
	static_og_image,
)
from buzz.events.doctype.buzz_team.buzz_team import create_personal_team_for
from buzz.events.doctype.buzz_team.team_page import TeamPage
from buzz.events.doctype.event_topic.topic_page import TopicPage
from buzz.tests.factories import BuzzTeamFactory, EventTopicFactory, UserFactory, WebsiteRouteMetaFactory
from buzz.www.route_meta import clear_route_meta_cache
from buzz.www.user_profile import ProfilePage, get_profile_team, get_user_by_username

META_TAG = re.compile(r'<meta (?:property|name)="([^"]*)" content="([^"]*)">')


SHIPPED_SLOTS = ["discover", "events", "communities", "community", "buzz"]
SHIPPED_SLOTS += [key for key in STATIC_OG_SLOTS if key.startswith("topics/")]


class StaticImageAssertions(IntegrationTestCase):
	def assert_static_image(self, meta: dict, key: str):
		self.assertEqual(meta["image"], get_url(f"/assets/buzz/images/og/{key}.png"))
		self.assertEqual(meta["image_size"], (1200, 630))
		self.assertEqual(meta["card"], "summary_large_image")


class TestShippedOgImages(StaticImageAssertions):
	def test_shipped_slots_resolve_to_share_sized_images(self):
		self.assertEqual(len(SHIPPED_SLOTS), 13)
		for key in SHIPPED_SLOTS:
			with self.subTest(key):
				self.assert_static_image(static_og_image(key), key)

	def test_every_shipped_image_is_share_sized(self):
		paths = glob.glob(os.path.join(og_images_root(), "**", "*.png"), recursive=True)
		self.assertGreaterEqual(len(paths), len(SHIPPED_SLOTS))
		for path in paths:
			with self.subTest(path), Image.open(path) as image:
				self.assertEqual(image.size, STATIC_OG_SIZE)

	def test_pages_without_their_own_artwork_get_the_buzz_image(self):
		topic = EventTopicFactory.build(route="unlisted-topic")
		team = BuzzTeamFactory.create_owned_by(None, "community")

		self.assert_static_image(TopicPage(topic).meta(), "buzz")
		self.assert_static_image(TeamPage(team).meta(), "buzz")
		self.assert_static_image(TeamPage(team).meta(fallback_key="profile"), "buzz")


class OgImageTestCase(StaticImageAssertions):
	def setUp(self):
		directory = tempfile.TemporaryDirectory()
		self.addCleanup(directory.cleanup)
		self.directory = os.path.realpath(directory.name)
		self.root = os.path.join(self.directory, "og")
		self.enterContext(patch("buzz.events.default_og_image.og_images_root", return_value=self.root))

	def add_image(self, key: str):
		path = os.path.join(self.root, f"{key}.png")
		os.makedirs(os.path.dirname(path), exist_ok=True)
		Image.new("RGB", (1200, 630)).save(path)


class TestStaticOgImage(OgImageTestCase):
	def test_missing_file_gives_no_meta(self):
		self.assertEqual(static_og_image("discover"), {})

	def test_existing_file_gives_url_size_and_large_card(self):
		self.add_image("discover")

		self.assert_static_image(static_og_image("discover"), "discover")

	def test_alt_text_is_added_only_when_an_image_is_found(self):
		self.assertEqual(static_og_image("discover", alt="Alt"), {})

		self.add_image("discover")

		self.assertEqual(static_og_image("discover", alt="Alt")["image_alt"], "Alt")
		self.assertNotIn("image_alt", static_og_image("discover"))

	def test_first_existing_key_wins(self):
		self.add_image("topic")
		self.assert_static_image(static_og_image("topics/ai", "topic"), "topic")

		self.add_image("topics/ai")

		self.assert_static_image(static_og_image("topics/ai", "topic"), "topics/ai")

	def test_buzz_image_is_the_last_fallback_of_a_topic_page(self):
		topic = EventTopicFactory.build(route="ai")
		self.assertNotIn("image", TopicPage(topic).meta())
		self.add_image("buzz")
		self.assert_static_image(TopicPage(topic).meta(), "buzz")

		self.add_image("topic")

		self.assert_static_image(TopicPage(topic).meta(), "topic")

	def test_path_traversal_is_rejected(self):
		self.add_image("topic")
		Image.new("RGB", (1, 1)).save(os.path.join(self.directory, "evil.png"))

		for key in ("../evil", "/etc/passwd", "topics/../../evil", "", "/"):
			self.assertEqual(static_og_image(key), {}, key)

	def test_topic_page_prefers_its_own_image(self):
		topic = EventTopicFactory.build(route="ai")
		self.add_image("topic")
		self.assert_static_image(TopicPage(topic).meta(), "topic")

		self.add_image("topics/ai")

		self.assert_static_image(TopicPage(topic).meta(), "topics/ai")


class TestPageFallbackImages(OgImageTestCase):
	def setUp(self):
		super().setUp()
		self.add_image("community-page")
		self.add_image("profile")

	def test_team_page_falls_back_only_without_an_image(self):
		team = BuzzTeamFactory.create_owned_by(None, "community")
		self.assert_static_image(TeamPage(team).meta(), "community-page")

		team.og_image = "/files/og-team.png"

		self.assertTrue(TeamPage(team).meta()["image"].endswith("/files/og-team.png"))

	def test_profile_falls_back_only_without_an_image(self):
		self.enterContext(self.change_settings("Buzz Settings", enable_personal_teams=1))
		user = UserFactory.create_once("default-og-profile@example.com")
		create_personal_team_for(user.name)
		self.assert_static_image(self.profile_meta(user.name), "profile")

		frappe.db.set_value("User", user.name, "user_image", "/files/avatar.png")

		self.assertTrue(self.profile_meta(user.name)["image"].endswith("/files/avatar.png"))

	def profile_meta(self, email: str) -> dict:
		user = get_user_by_username(frappe.db.get_value("User", email, "username"))
		return ProfilePage(user, get_profile_team(user)).as_context()["meta"]


class TestDiscoverDefaultImage(OgImageTestCase):
	@classmethod
	def setUpClass(cls):
		# Registered first so it runs after the rollback, which does not touch Redis.
		cls.addClassCleanup(clear_route_meta_cache)
		super().setUpClass()

	def setUp(self):
		super().setUp()
		# CI never runs bench build, so there is no assets.json for bundled_asset to read
		self.enterContext(patch("frappe.utils.get_assets_json", return_value={}))
		self.add_image("discover")
		frappe.delete_doc_if_exists("Website Route Meta", "discover")
		clear_route_meta_cache()

	def test_route_meta_overrides_the_static_default(self):
		tags = self.discover_tags()
		self.assertTrue(tags["og:image"].endswith("/assets/buzz/images/og/discover.png"))
		self.assertEqual((tags["og:image:width"], tags["og:image:height"]), ("1200", "630"))
		self.assertEqual(tags["twitter:card"], "summary_large_image")

		rows = [{"key": "og:image", "value": "/files/custom-og.png"}]
		WebsiteRouteMetaFactory.create(name="discover", meta_tags=rows)

		tags = self.discover_tags()
		self.assertTrue(tags["og:image"].endswith("/files/custom-og.png"))
		self.assertNotIn("og:image:width", tags)

	def discover_tags(self) -> dict[str, str]:
		with self.set_user("Guest"):
			set_request(method="GET", path="/discover")
			return dict(META_TAG.findall(get_response_content("/discover")))


class TestPersonalTeamImageJob(IntegrationTestCase):
	def test_personal_team_enqueues_once_its_owner_exists(self):
		self.assertEqual(self.owners_seen_by_enqueue(is_personal=1), [True])

	def test_regular_team_enqueues_on_update_only(self):
		self.assertEqual(self.owners_seen_by_enqueue(is_personal=0), [True])

	def owners_seen_by_enqueue(self, is_personal: int) -> list[bool]:
		owner = UserFactory.create_once("default-og-owner@example.com").name
		seen = []

		def record(team: str):
			filters = {"team": team, "team_role": "Owner"}
			seen.append(bool(frappe.db.exists("Buzz Team Membership", filters)))

		with patch("buzz.events.community_og_image.enqueue_generate_for", side_effect=record):
			BuzzTeamFactory.create_owned_by(owner, is_personal=is_personal)
		return seen
