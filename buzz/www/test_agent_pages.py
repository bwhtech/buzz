from unittest.mock import patch
from xml.etree.ElementTree import fromstring

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import set_request
from frappe.website.serve import get_response

from buzz.events.doctype.event_venue.city_page import city_routes
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzScheduleFactory,
	BuzzTeamFactory,
	EventVenueFactory,
	UserFactory,
)
from buzz.www.feeds import fold


def fetch(path: str, **query):
	set_request(method="GET", path=f"/{path}")
	frappe.form_dict.update(query)
	# CI never runs bench build, so there is no assets.json for bundled_asset to read
	with patch("frappe.utils.get_assets_json", return_value={}):
		return get_response(path)


def text(response) -> str:
	return response.data.decode()


class TestAgentPages(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		owner = UserFactory.create_once("agent-pages-owner@example.com").name
		cls.team = BuzzTeamFactory.create_owned_by(owner, "community", about="<p>We meet monthly</p>")
		cls.city = f"Agentville {frappe.generate_hash(length=6)}"
		venue = EventVenueFactory.create(team=cls.team.name, city=cls.city).name
		cls.event = BuzzEventFactory.create(
			"in_person",
			team=cls.team.name,
			venue=venue,
			title="Agents, Feeds & Friends",
			about="<h2>Agenda</h2><p>Talks; then <i>dinner</i></p>",
			meeting_link="https://meet.example.com/secret-room",
		)
		cls.hidden = BuzzEventFactory.create("unpublished", team=cls.team.name)
		schedule = BuzzScheduleFactory.create(event=str(cls.event.name), is_published=1)
		schedule.append(
			"items",
			{
				"date": cls.event.start_date,
				"type": "Break",
				"title": "Coffee",
				"all_tracks": 1,
				"start_time": "09:00:00",
				"end_time": "09:30:00",
			},
		)
		schedule.save()
		city_routes.clear_cache()
		frappe.set_user("Guest")

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		super().tearDownClass()

	def test_llms_txt_is_plain_text_with_sections(self):
		response = fetch("llms.txt")
		self.assertEqual(response.status_code, 200)
		self.assertTrue(response.headers["Content-Type"].startswith("text/plain"))
		body = text(response)
		self.assertTrue(body.startswith("# "))
		for heading in ("## Public Pages", "## Markdown Views", "## Feeds", "## Public Discovery API"):
			self.assertIn(heading, body)
		self.assertIn(f"[{self.city}]", body)
		self.assertNotIn("<html", body)

	def test_llms_txt_names_the_mcp_server_only_when_enabled(self):
		previous = frappe.db.get_single_value("System Settings", "enable_mcp")
		self.addCleanup(self.set_enable_mcp, previous)
		self.set_enable_mcp(0)
		self.assertNotIn("## MCP Server", text(fetch("llms.txt")))
		self.set_enable_mcp(1)
		self.assertIn("buzz.mcp.endpoint.handle", text(fetch("llms.txt")))

	def set_enable_mcp(self, value):
		frappe.db.set_single_value("System Settings", "enable_mcp", value)
		frappe.clear_document_cache("System Settings", "System Settings")
		frappe.local.system_settings = None

	def test_event_markdown_has_frontmatter_and_body(self):
		response = fetch(f"events/{self.event.route}.md")
		self.assertEqual(response.headers["Content-Type"], "text/markdown; charset=utf-8")
		body = text(response)
		self.assertTrue(body.startswith('---\ntitle: "Agents, Feeds & Friends"\n'))
		self.assertIn(f'city: "{self.city}"', body)
		self.assertIn("## Agenda", body)
		self.assertIn("*dinner*", body)
		self.assertIn(f"/events/{self.event.route}/schedule.md", body)
		self.assertNotIn("secret-room", body)

	def test_schedule_markdown_lists_sessions_by_day(self):
		body = text(fetch(f"events/{self.event.route}/schedule.md"))
		self.assertRegex(body, r"\n## .+\n\n- \*\*.+\*\* Coffee")

	def test_community_markdown_lists_upcoming_events(self):
		body = text(fetch(f"{self.team.route}.md"))
		self.assertIn("We meet monthly", body)
		self.assertIn("[Agents, Feeds & Friends](http", body)

	def test_unpublished_or_missing_pages_are_not_found(self):
		for path in (f"events/{self.hidden.route}.md", "events/no-such-event.md", "community/nobody.md"):
			self.assertEqual(fetch(path).status_code, 404, path)

	def test_rss_is_valid_and_filtered(self):
		response = fetch("events.xml", city=self.city)
		self.assertEqual(response.headers["Content-Type"], "application/rss+xml; charset=utf-8")
		channel = fromstring(response.data).find("channel")
		items = channel.findall("item")
		self.assertEqual([item.findtext("title") for item in items], [self.event.title])
		self.assertTrue(items[0].findtext("pubDate").endswith("+0000"))

	def test_rss_skips_unpublished_events(self):
		titles = [item.findtext("title") for item in fromstring(fetch("events.xml").data).iter("item")]
		self.assertNotIn(self.hidden.title, titles)

	def test_ics_is_a_published_calendar(self):
		response = fetch("events.ics", community=self.team.slug)
		self.assertEqual(response.headers["Content-Type"], "text/calendar; charset=utf-8")
		body = text(response)
		self.assertTrue(body.startswith("BEGIN:VCALENDAR\r\n"))
		self.assertTrue(body.endswith("END:VCALENDAR\r\n"))
		self.assertIn("METHOD:PUBLISH\r\n", body)
		self.assertIn("SUMMARY:Agents\\, Feeds & Friends\r\n", body)
		self.assertEqual(body.count("BEGIN:VEVENT"), 1)
		self.assertNotIn("secret-room", body)
		self.assertTrue(all(len(line.encode()) <= 75 for line in body.split("\r\n")))

	def test_fold_keeps_multibyte_characters_whole(self):
		line = "SUMMARY:" + "é" * 100
		folded = fold(line)
		self.assertTrue(all(len(part.encode()) <= 75 for part in folded.split("\r\n")))
		self.assertEqual(folded.replace("\r\n ", ""), line)

	def test_event_page_links_its_markdown_and_the_feed(self):
		body = text(fetch(f"events/{self.event.route}"))
		self.assertIn(
			f'<link rel="alternate" type="text/markdown" href="/events/{self.event.route}.md">', body
		)
		self.assertIn('type="application/rss+xml"', body)
