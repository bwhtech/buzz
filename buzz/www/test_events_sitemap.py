import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_url
from frappe.website.serve import get_response

from buzz.events.doctype.buzz_team.buzz_team import create_personal_team_for
from buzz.events.doctype.event_venue.city_page import city_routes
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzScheduleFactory,
	BuzzTeamFactory,
	EventVenueFactory,
	UserFactory,
)


class TestEventsSitemap(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.published = BuzzEventFactory.create().route
		cls.unpublished = BuzzEventFactory.create("unpublished").route
		cls.create_cities()
		cls.create_schedules()
		cls.create_profiles()

	@classmethod
	def create_cities(cls):
		team = BuzzTeamFactory.create_owned_by().name
		suffix = frappe.generate_hash(length=6)
		cls.listed_city, cls.empty_city = f"Sitemapur {suffix}", f"Emptypur {suffix}"
		venue = EventVenueFactory.create(team=team, city=cls.listed_city).name
		BuzzEventFactory.create("in_person", team=team, venue=venue)
		empty = EventVenueFactory.create(team=team, city=cls.empty_city).name
		BuzzEventFactory.create("in_person", "unpublished", team=team, venue=empty)
		city_routes.clear_cache()

	@classmethod
	def create_schedules(cls):
		cls.scheduled = BuzzEventFactory.create()
		schedule = BuzzScheduleFactory.create(event=str(cls.scheduled.name), is_published=1)
		slot = {
			"type": "Break",
			"title": "Coffee",
			"all_tracks": 1,
			"start_time": "09:00:00",
			"end_time": "09:30:00",
		}
		schedule.append("items", slot | {"date": cls.scheduled.start_date})
		schedule.save()
		cls.empty_schedule = BuzzEventFactory.create()
		BuzzScheduleFactory.create(event=str(cls.empty_schedule.name), is_published=1)

	@classmethod
	def create_profiles(cls):
		cls.host = UserFactory.create_once("sitemap-host@example.com")
		BuzzEventFactory.create(team=create_personal_team_for(cls.host.name).name)
		cls.writer = UserFactory.create_once("sitemap-writer@example.com")
		cls.writer.db_set("bio", "Writes about events.")
		create_personal_team_for(cls.writer.name)
		cls.quiet = UserFactory.create_once("sitemap-quiet@example.com")
		cls.quiet.db_set("bio", "")
		create_personal_team_for(cls.quiet.name)

	def setUp(self):
		self.enterContext(self.change_settings("Buzz Settings", enable_personal_teams=1))
		frappe.set_user("Guest")

	def tearDown(self):
		frappe.set_user("Administrator")

	def body(self) -> str:
		return get_response("events-sitemap.xml").get_data(as_text=True)

	def loc(self, path: str) -> str:
		return f"<loc>{get_url(path)}</loc>"

	def username(self, user) -> str:
		return frappe.db.get_value("User", user.name, "username")

	def test_lists_only_published_events(self):
		body = self.body()
		self.assertIn(self.loc(f"/events/{self.published}"), body)
		self.assertNotIn(f"/events/{self.unpublished}<", body)

	def test_lists_schedules_with_sessions(self):
		body = self.body()
		self.assertIn(self.loc(f"/events/{self.scheduled.route}/schedule"), body)
		self.assertNotIn(f"/events/{self.empty_schedule.route}/schedule", body)

	def test_lists_only_cities_with_published_events(self):
		body = self.body()
		routes = {city: route for route, city in city_routes().items()}
		self.assertIn(self.loc(f"/{routes[self.listed_city]}"), body)
		self.assertNotIn(f"/{routes[self.empty_city]}<", body)

	def test_lists_profiles_of_hosts_and_bio_writers(self):
		body = self.body()
		self.assertIn(self.loc(f"/@{self.username(self.host)}"), body)
		self.assertIn(self.loc(f"/@{self.username(self.writer)}"), body)
		self.assertNotIn(f"/@{self.username(self.quiet)}<", body)

	def test_skips_profiles_while_personal_teams_are_off(self):
		with self.change_settings("Buzz Settings", enable_personal_teams=0):
			self.assertNotIn("/@", self.body())

	def test_serves_xml(self):
		response = get_response("events-sitemap.xml")
		self.assertEqual(response.status_code, 200)
		self.assertIn("xml", response.headers["Content-Type"])

	def test_site_sitemap_lists_the_listing_pages(self):
		body = get_response("sitemap.xml").get_data(as_text=True)
		for path in ("/discover", "/events", "/communities"):
			self.assertIn(self.loc(path), body)

	def test_community_landing_listed_only_when_communities_enabled(self):
		with self.change_settings("Buzz Settings", enable_communities=1):
			self.assertIn(self.loc("/community"), self.body())
		with self.change_settings("Buzz Settings", enable_communities=0):
			self.assertNotIn(self.loc("/community"), self.body())
