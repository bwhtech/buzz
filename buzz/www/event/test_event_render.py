import json
import re
from unittest.mock import patch
from urllib.parse import unquote

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import set_request
from frappe.website.serve import get_response, get_response_content

from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzScheduleFactory,
	BuzzTeamFactory,
	EventVenueFactory,
	UserFactory,
)
from buzz.www.event.index import EventPage
from buzz.www.site_header import DEFAULT_FAVICON


class TestEventPageRender(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		owner = UserFactory.create_once("event-page-owner@example.com").name
		cls.team = BuzzTeamFactory.create_owned_by(owner, team_name="Event Page Team").name
		event = BuzzEventFactory.create(team=cls.team, about="<p><b>Welcome</b></p>")
		cls.event, cls.route = str(event.name), event.route

	def test_links_render_with_a_fallback_icon(self):
		event = frappe.get_doc("Buzz Event", BuzzEventFactory.create(team=self.team).name)
		event.append("external_links", {"icon": "unknown", "label": "Join the chat", "url": "https://t.me/x"})
		event.save()

		html = render(event.route)

		self.assertIn('href="https://t.me/x"', html)
		self.assertIn("Join the chat", html)
		self.assertIn("M10 13a5", html)

	def test_title_is_escaped(self):
		self.set_event({"title": "<script>alert(1)</script>"})
		html = render(self.route)
		self.assertNotIn("<script>alert(1)</script>", html)
		self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)

	def test_about_markup_survives(self):
		self.assertIn("<b>Welcome</b>", render(self.route))

	def test_about_pasted_with_non_breaking_spaces_can_wrap(self):
		self.set_event({"about": "<p>Build,&nbsp;grow&nbsp;and&nbsp;scale</p>"})
		self.assertIn("<p>Build, grow and scale</p>", render(self.route))

	def test_event_theme_overrides_the_default(self):
		self.set_event({"theme": "Paper"})
		html = render(self.route)
		self.assertIn('defaultMode = "light"', html)
		# The theme CSS sits in an autoescaped <style>; a quoted selector would arrive as &#34;
		self.assertIn(":root[data-mode=dark] { color-scheme: dark; }", html)

	def test_title_tag_is_escaped(self):
		self.set_event({"title": "&lt;script&gt;alert(1)&lt;/script&gt;"})
		title = re.search(r"<title>(.*?)</title>", render(self.route), re.DOTALL).group(1)
		self.assertIn("&amp;lt;script&amp;gt;", title)

	def test_schedule_page_lists_the_published_schedule(self):
		event = frappe.get_doc("Buzz Event", BuzzEventFactory.create(team=self.team).name)
		schedule = BuzzScheduleFactory.create(event=str(event.name), is_published=1)
		schedule.append(
			"items",
			{
				"date": event.start_date,
				"type": "Break",
				"title": "Coffee",
				"all_tracks": 1,
				"start_time": "09:00:00",
				"end_time": "09:30:00",
			},
		)
		schedule.save()
		html = render(event.route, "/schedule")
		self.assertIn("Coffee", html)
		self.assertIn("<event-schedule", html)

	def test_schedule_page_is_not_found_without_a_published_schedule(self):
		path = f"/events/{self.route}/schedule"
		set_request(method="GET", path=path)
		with patch("frappe.utils.get_assets_json", return_value={}):
			self.assertEqual(get_response(path).status_code, 404)

	def test_page_skips_frappe_website_assets(self):
		html = render(self.route)
		for asset in ("website.bundle", "frappe-web.bundle", "icons/lucide"):
			self.assertNotIn(asset, html)
		self.assertEqual(html.count('property="og:title"'), 1)

	def test_page_renders_the_footer_the_site_chose(self):
		with self.change_settings("Website Settings", footer_template="Standard Footer"):
			html = render(self.route)
		self.assertNotIn("buzz-footer", html)
		self.assertIn("web-footer", html)
		self.assertIn("website.bundle", html)

	def test_favicon_falls_back_to_buzz(self):
		settings = frappe.get_single("Website Settings")
		self.addCleanup(frappe.clear_document_cache, "Website Settings", "Website Settings")
		self.addCleanup(settings.db_set, "favicon", settings.favicon)
		settings.db_set("favicon", None)
		frappe.clear_document_cache("Website Settings", "Website Settings")
		self.assertIn(DEFAULT_FAVICON, render(self.route))

	def test_structured_data_in_page(self):
		times = {"time_zone": "Asia/Kolkata", "start_time": "09:30:00", "end_time": "17:00:00"}
		self.set_event({"medium": "In Person", **times})
		data = structured_data(render(self.route))
		self.assertEqual(data["@type"], "Event")
		self.assertTrue(data["startDate"].endswith("T09:30:00+05:30"))
		self.assertEqual(data["organizer"]["name"], "Event Page Team")
		self.assertIn("OfflineEventAttendanceMode", data["eventAttendanceMode"])

	def test_structured_data_cannot_close_its_script(self):
		self.set_event({"title": "Talks </script><b>x</b>"})
		html = render(self.route)
		self.assertEqual(structured_data(html)["name"], "Talks </script><b>x</b>")
		self.assertEqual(html.count("</script><b>"), 0)

	def test_online_event_names_the_platform_but_never_shows_the_link(self):
		self.set_event({"medium": "Online", "meeting_link": "https://us02web.zoom.us/j/123?pwd=secret"})

		self.assertEqual(EventPage(self.route).as_context()["online_label"], "Online on Zoom")
		self.assertNotIn("zoom.us", render(self.route))

		self.set_event({"meeting_link": "https://notzoom.us.example/j/1"})
		self.assertEqual(EventPage(self.route).as_context()["online_label"], "Online")

	def test_upcoming_event_renders_a_countdown(self):
		self.set_event(
			{
				"show_countdown": 1,
				"time_zone": "Asia/Kolkata",
				"start_date": "2099-01-05",
				"start_time": "09:30:00",
			}
		)
		html = render(self.route)
		self.assertIn('starts-at="2099-01-05T09:30:00+05:30"', html)

	def test_ended_event_has_no_countdown(self):
		self.set_event({"show_countdown": 1, "start_date": "2020-01-05", "end_date": "2020-01-05"})
		self.assertNotIn("<event-countdown", render(self.route))

	def test_countdown_is_off_unless_enabled(self):
		self.set_event({"show_countdown": 0, "start_date": "2099-01-05"})
		self.assertNotIn("<event-countdown", render(self.route))

	def test_event_without_end_time_counts_to_end_of_last_day(self):
		self.set_event(
			{
				"show_countdown": 1,
				"time_zone": "UTC",
				"start_date": "2099-01-05",
				"end_date": "2099-01-06",
				"end_time": None,
			}
		)
		countdown = EventPage(self.route).as_context()["countdown"]
		self.assertEqual(countdown["ends_at"], "2099-01-06T23:59:59+00:00")

	def test_grouped_venue_shows_first_location_and_count_of_the_rest_in_the_details(self):
		museum = EventVenueFactory.create(team=self.team, venue_name="National Museum").name
		hotel = EventVenueFactory.create(team=self.team, venue_name="Millennium Hotel").name
		group = EventVenueFactory.create(
			team=self.team,
			has_multiple_locations=1,
			locations=[{"venue": museum, "label": "Day 1"}, {"venue": hotel}],
		)
		self.set_event({"medium": "In Person", "venue": group.name})

		page = render(self.route)

		self.assertIn('<span class="fact-primary">National Museum</span>', page)
		self.assertIn("+1 more locations", page)
		self.assertIn('class="event-fact" data-venue-map', page)
		self.assertIn('id="venue-locations"', page)

	def test_contact_email_shows_only_when_the_team_turned_it_on(self):
		self.addCleanup(
			BuzzTeamFactory.set_settings, self.team, {"support_email": None, "show_support_email": 0}
		)
		for email, show in (("ask@example.com", 0), (None, 1)):
			BuzzTeamFactory.set_settings(self.team, {"support_email": email, "show_support_email": show})
			html = render(self.route)
			self.assertNotIn("ask@example.com", html)
			self.assertNotIn("mailto:", html)
			self.assertNotIn("ask@example.com", render(self.route, ".md"))

		BuzzTeamFactory.set_settings(self.team, {"support_email": "ask@example.com", "show_support_email": 1})
		html = render(self.route)
		self.assertIn('href="mailto:ask@example.com?subject=', html)
		self.assertIn('data-email="ask@example.com"', html)
		self.assertNotIn(">ask@example.com<", html)
		self.assertNotIn("ask@example.com", json.dumps(structured_data(html)))

	def test_contact_email_subject_survives_any_title(self):
		self.addCleanup(
			BuzzTeamFactory.set_settings, self.team, {"support_email": None, "show_support_email": 0}
		)
		BuzzTeamFactory.set_settings(self.team, {"support_email": "a+b@example.com", "show_support_email": 1})
		title = 'Q&A? #1 "Live"\nमुंबई'
		frappe.db.set_value("Buzz Event", self.event, "title", title)
		frappe.clear_document_cache("Buzz Event", self.event)

		href = re.search(r'href="(mailto:[^"]*)"', render(self.route)).group(1)

		address, query = href.removeprefix("mailto:").split("?")
		self.assertEqual(unquote(address), "a+b@example.com")
		self.assertNotIn("&", query)
		self.assertNotIn("#", query)
		self.assertEqual(unquote(query.removeprefix("subject=")), 'Question about Q&A? #1 "Live" मुंबई')

	def test_a_public_host_has_a_card(self):
		frappe.db.set_value("Buzz Team", self.team, {"is_published": 1, "route": "community/event-page-team"})
		html = render(self.route)
		self.assertIn("data-host-cards", html)

	def test_an_unpublished_host_is_a_name_and_nothing_more(self):
		values = {"is_published": 0, "route": None, "short_description": "Not public yet"}
		frappe.db.set_value("Buzz Team", self.team, values)
		html = render(self.route)
		self.assertNotIn("Not public yet", html)
		self.assertNotIn("data-host-cards", html)

	def set_event(self, values: dict):
		frappe.db.set_value("Buzz Event", self.event, values)


def render(route: str, suffix: str = "") -> str:
	path = f"/events/{route}{suffix}"
	set_request(method="GET", path=path)
	# CI never runs bench build, so there is no assets.json for bundled_asset to read
	with patch("frappe.utils.get_assets_json", return_value={}):
		return get_response_content(path)


def structured_data(html: str) -> dict:
	match = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.DOTALL)
	return json.loads(match.group(1))
