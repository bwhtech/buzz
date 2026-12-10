import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from buzz.api import discovery
from buzz.api.discovery.services import MAX_LIMIT
from buzz.events.doctype.event_venue.city_page import city_routes
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	EventTopicFactory,
	EventVenueFactory,
	UserFactory,
)

ENDPOINTS = ("search_events", "get_event", "list_cities", "list_communities")


class TestDiscoveryAPI(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		owner = UserFactory.create_once("discovery-owner@example.com").name
		cls.team = BuzzTeamFactory.create_owned_by(owner, "community").name
		cls.slug = frappe.db.get_value("Buzz Team", cls.team, "slug")
		cls.city = f"Discoveria {frappe.generate_hash(length=6)}"
		venue = EventVenueFactory.create(team=cls.team, city=cls.city, venue_country="India").name
		cls.topic = EventTopicFactory.create().name
		cls.in_city = BuzzEventFactory.create(
			"in_person",
			team=cls.team,
			venue=venue,
			topics=[{"topic": cls.topic}],
			meeting_link="https://meet.example.com/secret-room",
			about="<p><b>Bring</b> a laptop</p>",
		)
		cls.online = BuzzEventFactory.create(
			team=cls.team, free_event=1, start_date=add_days(today(), 60), end_date=add_days(today(), 60)
		)
		cls.hidden = BuzzEventFactory.create("unpublished", team=cls.team, title=f"Hidden {cls.city}")
		cls.private = BuzzTeamFactory.create_owned_by(team_name=f"Private {frappe.generate_hash(length=6)}")
		city_routes.clear_cache()
		frappe.set_user("Guest")

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		super().tearDownClass()

	def routes(self, **filters) -> list[str]:
		return [event["route"] for event in discovery.search_events(limit=MAX_LIMIT, **filters)["events"]]

	def test_endpoints_are_guest_get_only(self):
		for name in ENDPOINTS:
			method = getattr(discovery, name)
			self.assertIn(method, frappe.guest_methods)
			self.assertNotIn("POST", frappe.allowed_http_methods_for_whitelisted_func[method])

	def test_city_filter_accepts_the_name_or_route(self):
		route = frappe.website.utils.cleanup_page_name(self.city)
		self.assertEqual(self.routes(city=self.city), [self.in_city.route])
		self.assertEqual(self.routes(city=route), [self.in_city.route])

	def test_unknown_city_matches_nothing_even_with_a_topic(self):
		self.assertEqual(self.routes(city="Nowhere At All", topic=self.topic), [])

	def test_topic_and_community_filters(self):
		self.assertEqual(self.routes(topic=self.topic), [self.in_city.route])
		self.assertEqual(set(self.routes(community=self.slug)), {self.in_city.route, self.online.route})
		self.assertEqual(self.routes(community="no-such-community"), [])

	def test_unpublished_events_never_appear(self):
		self.assertNotIn(self.hidden.route, self.routes(query="Hidden"))
		self.assertNotIn(self.hidden.route, self.routes(community=self.slug))

	def test_free_medium_and_date_filters(self):
		self.assertEqual(self.routes(community=self.slug, free_only=1), [self.online.route])
		self.assertEqual(self.routes(community=self.slug, medium="In Person"), [self.in_city.route])
		self.assertEqual(
			self.routes(community=self.slug, date_from=add_days(today(), 45)), [self.online.route]
		)
		self.assertEqual(
			self.routes(community=self.slug, date_to=add_days(today(), 45)), [self.in_city.route]
		)

	def test_paging_is_capped(self):
		page = discovery.search_events(community=self.slug, limit=1000, offset=1)
		self.assertEqual((page["limit"], page["offset"], page["total"]), (MAX_LIMIT, 1, 2))
		self.assertEqual(len(page["events"]), 1)

	def test_summary_names_place_hosts_and_topics(self):
		event = discovery.search_events(city=self.city)["events"][0]
		self.assertEqual((event["city"], event["country"]), (self.city, "India"))
		self.assertEqual(event["topics"], [self.topic])
		self.assertTrue(event["hosts"])
		self.assertTrue(event["markdown_url"].endswith(f"/events/{self.in_city.route}.md"))

	def test_get_event_leaves_out_the_join_link(self):
		event = discovery.get_event(self.in_city.route)
		self.assertNotIn("about_markdown", event)
		self.assertEqual(event["about"], "Bring a laptop")
		self.assertNotIn("<p>", event["about"])
		self.assertNotIn("secret-room", frappe.as_json(event))

	def test_get_event_hides_unpublished_and_missing_events(self):
		for route in (self.hidden.route, "no-such-event", ""):
			with self.assertRaises(frappe.PageDoesNotExistError):
				discovery.get_event(route)

	def test_list_cities_counts_upcoming_events(self):
		cities = {city["city"]: city for city in discovery.list_cities()}
		self.assertEqual(cities[self.city]["upcoming_events"], 1)

	def test_list_communities_shows_only_public_teams(self):
		name = frappe.db.get_value("Buzz Team", self.team, "team_name")
		communities = discovery.list_communities(query=name)
		self.assertIn(name, [community["name"] for community in communities])
		self.assertEqual(discovery.list_communities(query=self.private.team_name), [])
