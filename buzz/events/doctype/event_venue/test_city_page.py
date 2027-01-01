import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today
from frappe.website.utils import cleanup_page_name

from buzz.events.doctype.event_venue.city_page import CityPage, city_for_route, city_routes
from buzz.tests.factories import BuzzEventFactory, BuzzTeamFactory, EventTopicFactory, EventVenueFactory


def event_titles(days: list[dict]) -> list[str]:
	return [event["title"] for day in days for event in day["events"]]


class TestCityPage(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.city = f"Testpur {frappe.generate_hash(length=6)}"
		cls.team = BuzzTeamFactory.create_owned_by(team_name="City Hosts").name
		near = EventVenueFactory.create(team=cls.team, city=cls.city, latitude=12.97, longitude=77.59)
		middle = EventVenueFactory.create(team=cls.team, city=cls.city, latitude=12.98, longitude=77.60)
		far = EventVenueFactory.create(team=cls.team, city=cls.city, latitude=13.37, longitude=77.68)
		elsewhere = EventVenueFactory.create(team=cls.team, city="Elsewhere", latitude=19.07, longitude=72.87)
		for title, venue, offset in (
			("Upcoming City Meetup", near, 7),
			("Hills Ride", far, 9),
			("Past City Meetup", middle, -30),
			("Other City Meetup", elsewhere, 7),
		):
			day = add_days(today(), offset)
			BuzzEventFactory.create(
				"in_person", title=title, team=cls.team, venue=venue.name, start_date=day, end_date=day
			)
		city_routes.clear_cache()

	def context(self) -> dict:
		return CityPage(self.city).as_context()

	def test_lists_upcoming_events_at_the_citys_venues_only(self):
		self.assertEqual(
			event_titles(self.context()["upcoming_days"]), ["Upcoming City Meetup", "Hills Ride"]
		)

	def test_lists_past_events_too(self):
		self.assertEqual(event_titles(self.context()["past_days"]), ["Past City Meetup"])

	def test_time_zone_is_the_one_most_events_use(self):
		titles = ["Upcoming City Meetup", "Past City Meetup"]
		frappe.db.set_value("Buzz Event", {"title": ["in", titles]}, "time_zone", "Europe/Berlin")
		self.assertEqual(self.context()["time_zone"], "Europe/Berlin")

	def test_structured_data_is_a_collection_of_upcoming_events(self):
		page, _trail = self.context()["structured_data"]
		self.assertEqual(page["@type"], "CollectionPage")
		self.assertEqual(len(page["mainEntity"]["itemListElement"]), 2)

	def test_cards_carry_the_end_for_the_pin_card(self):
		card = self.context()["upcoming_days"][0]["events"][0]
		self.assertEqual(card["end_date"], card["date"])
		self.assertEqual(card["end_time"], "18:00")
		embedded = self.context()["page_data"]["upcoming"][0]
		self.assertEqual(embedded["end_time"], "18:00")
		self.assertEqual(embedded["end_date"], embedded["date"])

	def test_centre_is_the_median_venue_so_one_far_venue_does_not_pull_it(self):
		self.assertEqual(self.context()["center"], [77.60, 12.98])

	def test_a_city_with_no_venues_lists_nothing(self):
		self.assertEqual(CityPage("Nowhere At All").as_context()["upcoming_days"], [])

	def test_a_city_with_events_is_indexed_and_an_empty_one_is_not(self):
		self.assertNotIn("robots", self.context()["meta"])
		self.assertEqual(CityPage("Nowhere").as_context()["meta"]["robots"], "noindex, follow")

	def test_route_resolves_to_the_city(self):
		self.assertEqual(city_for_route(cleanup_page_name(self.city)), self.city)

	def test_unknown_and_nested_routes_are_not_cities(self):
		self.assertIsNone(city_for_route("no-such-city-anywhere"))
		self.assertIsNone(city_for_route(f"{cleanup_page_name(self.city)}/schedule"))

	def test_a_topic_on_the_same_route_keeps_it(self):
		topic = EventTopicFactory.create(is_published=1)
		venue = EventVenueFactory.create(team=self.team, city=topic.name)
		city_routes.clear_cache()
		self.assertEqual(venue.city, topic.name)
		self.assertIsNone(city_for_route(topic.route))
