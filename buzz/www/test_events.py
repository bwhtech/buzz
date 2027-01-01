from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_url, today

from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	CommunityEventRequestFactory,
	EventCategoryFactory,
	EventTicketFactory,
	EventTopicFactory,
	EventVenueFactory,
	UserFactory,
)
from buzz.www.all_events import PAGE_LENGTH, AllEvents
from buzz.www.communities import CommunityDirectory
from buzz.www.discover import POPULAR_LIMIT, DiscoverPage, community_events
from buzz.www.events import CategoryListing, TopicListing, event_card, hosting_banner_visible, icon_url


class TestCategoryListing(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = UserFactory.create_once("listing-owner@example.com").name
		cls.team = BuzzTeamFactory.create_owned_by(cls.owner).name
		cls.slug = f"listing-{frappe.generate_hash(length=8)}"
		category = EventCategoryFactory.create(slug=cls.slug).name
		cls.topic = EventTopicFactory.create().name
		cls.listed = cls.create_event_route(category=category, topics=[{"topic": cls.topic}])
		cls.unlisted = cls.create_event_route("unpublished")
		cls.past = cls.create_event_route(start_date=add_days(today(), -10), end_date=add_days(today(), -9))
		cls.ended_today = cls.create_event_route(
			category=category,
			topics=[{"topic": cls.topic}],
			start_date=today(),
			end_date=today(),
			start_time="00:00:00",
			end_time="00:00:01",
		)
		cls.live = cls.create_event_route(start_date=add_days(today(), -1), end_date=add_days(today(), 1))
		cls.quiet = cls.create_event_route()
		cls.featured = cls.create_event_route(is_featured=1)
		popular = BuzzEventFactory.create(team=cls.team)
		EventTicketFactory.create_list(2, "submitted", event=popular.name)
		cls.popular = popular.route

	def test_popular_lists_only_published_upcoming_events(self):
		routes = self.popular_routes()
		self.assertIn(self.listed, routes)
		self.assertNotIn(self.unlisted, routes)
		self.assertNotIn(self.past, routes)

	def test_popular_skips_events_that_ended_earlier_today(self):
		self.assertNotIn(self.ended_today, self.popular_routes())

	def test_only_running_events_are_live(self):
		events = {event.route: event for event in DiscoverPage().popular_events(limit=1000)}
		self.assertTrue(event_card(events[self.live])["is_live"])
		self.assertFalse(event_card(events[self.quiet])["is_live"])

	def test_popular_shows_latest_start_date_first(self):
		start_dates = [event.start_date for event in DiscoverPage().popular_events(limit=1000)]
		self.assertEqual(start_dates, sorted(start_dates, reverse=True))

	def test_popular_orders_by_ticket_count(self):
		routes = self.popular_routes()
		self.assertLess(routes.index(self.popular), routes.index(self.quiet))

	def test_featured_lists_only_flagged_events(self):
		routes = [event.route for event in DiscoverPage().featured_events()]
		self.assertIn(self.featured, routes)
		self.assertNotIn(self.listed, routes)

	def test_popular_skips_featured_events(self):
		self.assertNotIn(self.featured, self.popular_routes())

	def test_team_manager_cannot_feature_events(self):
		self.assertIn("Event Manager", frappe.get_roles(self.owner))
		writable = frappe.get_meta("Buzz Event").get_permlevel_access("write", user=self.owner)
		self.assertNotIn(1, writable)

	def test_topic_counts_only_published_upcoming_events(self):
		topics = {topic["name"]: topic for topic in DiscoverPage().topics()}
		self.assertEqual(topics[self.topic]["event_count"], 1)

	def test_icon_url_is_never_markup(self):
		url = icon_url("<svg><script>alert(1)</script></svg>")
		self.assertTrue(url.startswith("data:image/svg+xml,"))
		self.assertNotIn("<", url)
		self.assertEqual(icon_url(None), "")

	def test_category_filter(self):
		routes = {card["url"] for card in CategoryListing(self.slug).as_context()["events"]}
		self.assertEqual(routes, {f"/events/{self.listed}"})

	def test_category_page_points_at_itself(self):
		url = CategoryListing(self.slug).as_context()["meta"]["url"]
		self.assertTrue(url.endswith(f"/events?category={self.slug}"))

	def test_unknown_category_is_not_found(self):
		with self.assertRaises(frappe.PageDoesNotExistError):
			CategoryListing("no-such-category")

	def test_topic_filter(self):
		routes = {card["url"] for card in TopicListing(self.topic).as_context()["events"]}
		self.assertEqual(routes, {f"/events/{self.listed}"})

	def test_published_topic_redirects_to_its_page(self):
		topic = EventTopicFactory.create(is_published=1)
		with self.assertRaises(frappe.Redirect):
			TopicListing(topic.name)
		self.assertEqual(frappe.local.flags.redirect_location, f"/{topic.route}")

	def test_unknown_topic_is_not_found(self):
		with self.assertRaises(frappe.PageDoesNotExistError):
			TopicListing("no-such-topic")

	def test_hosting_banner_only_for_guests_with_setting_on(self):
		with self.change_settings("Buzz Settings", show_hosting_banner=1):
			self.assertTrue(hosting_banner_visible(is_guest=True))
			self.assertFalse(hosting_banner_visible(is_guest=False))
		with self.change_settings("Buzz Settings", show_hosting_banner=0):
			self.assertFalse(hosting_banner_visible(is_guest=True))

	@classmethod
	def create_event_route(cls, *traits: str, **overrides) -> str:
		return BuzzEventFactory.create(*traits, team=cls.team, **overrides).route

	def popular_routes(self) -> list[str]:
		return [event.route for event in DiscoverPage().popular_events(limit=1000)]


class TestCommunityEvents(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		community = BuzzTeamFactory.create_owned_by(None, "community").name
		cls.approved = cls.create_request(community, "approved")
		cls.pending = cls.create_request(community)
		yesterday = add_days(today(), -1)
		cls.ended = cls.create_request(
			community, "approved", start_datetime=f"{yesterday} 10:00", end_datetime=f"{yesterday} 11:00"
		)
		closed = BuzzTeamFactory.create_owned_by(None, "community").name
		cls.closed = cls.create_request(closed, "approved")
		frappe.db.set_value("Buzz Team", closed, "accept_community_submissions", 0)

	@classmethod
	def create_request(cls, community: str, *traits: str, **overrides) -> str:
		return CommunityEventRequestFactory.create(*traits, community=community, **overrides).name

	def test_lists_only_approved_upcoming_events_of_open_communities(self):
		names = [event.name for event in community_events(limit=1000)]
		self.assertIn(self.approved, names)
		self.assertNotIn(self.pending, names)
		self.assertNotIn(self.ended, names)
		self.assertNotIn(self.closed, names)

	def test_external_events_fill_spots_popular_events_leave(self):
		with patch.object(DiscoverPage, "popular_events", return_value=[]):
			cards = DiscoverPage().popular_cards()
		self.assertTrue(cards)
		self.assertTrue(all(card["is_external"] and card["url"].startswith("https://") for card in cards))

	def test_full_popular_events_leave_no_spot_for_external_events(self):
		events = [
			frappe._dict(
				name="hosted",
				title="Hosted",
				route="hosted",
				host_name="Host",
				start_date=today(),
				start_time="10:00:00",
				end_time="11:00:00",
			)
		] * POPULAR_LIMIT
		with patch.object(DiscoverPage, "popular_events", return_value=events):
			cards = DiscoverPage().popular_cards()
		self.assertFalse(any(card.get("is_external") for card in cards))


class TestDiscoverSections(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		owner = UserFactory.create_once("discover-owner@example.com").name
		cls.featured = BuzzTeamFactory.create_owned_by(owner, "community", is_featured=1)
		cls.unfeatured = BuzzTeamFactory.create_owned_by(owner, "community")
		cls.city = f"Discover City {frappe.generate_hash(length=6)}"
		venue = EventVenueFactory.create(team=cls.featured.name, city=cls.city).name
		# Started yesterday, so it sorts ahead of the dev site's own upcoming events
		cls.event = BuzzEventFactory.create(
			"in_person",
			team=cls.featured.name,
			venue=venue,
			start_date=add_days(today(), -1),
			end_date=add_days(today(), 1),
		).route
		cls.owner = owner

	def test_lists_only_featured_communities(self):
		names = {community["name"] for community in DiscoverPage().communities()}
		self.assertIn(self.featured.team_name, names)
		self.assertNotIn(self.unfeatured.team_name, names)

	def test_community_counts_its_upcoming_events(self):
		communities = {community["name"]: community for community in DiscoverPage().communities()}
		self.assertEqual(communities[self.featured.team_name]["event_count"], 1)

	def test_city_links_to_its_page(self):
		cities = {city["name"]: city for city in DiscoverPage().cities()}
		self.assertEqual(cities[self.city]["event_count"], 1)
		self.assertTrue(cities[self.city]["url"].startswith("/discover-city-"))

	def test_team_manager_cannot_feature_teams(self):
		writable = frappe.get_meta("Buzz Team").get_permlevel_access("write", user=self.owner)
		self.assertNotIn(1, writable)

	def test_all_events_lists_running_events_as_live(self):
		routes = {card["route"] for card in AllEvents().as_context()["live_events"]}
		self.assertIn(self.event, routes)

	def test_all_events_searches_titles_on_the_server(self):
		title = frappe.db.get_value("Buzz Event", {"route": self.event}, "title")
		context = AllEvents(query=title).as_context()
		cards = context["live_events"] + [card for day in context["upcoming_days"] for card in day["events"]]
		self.assertIn(self.event, {card["route"] for card in cards})
		self.assertTrue(all(title.lower() in card["title"].lower() for card in cards))

	def test_all_events_lists_an_event_without_a_team(self):
		title = f"Hostless {frappe.generate_hash(length=8)}"
		event = BuzzEventFactory.create(title=title, start_date=add_days(today(), 7))
		# Team is mandatory now, so only events from before that can lack one.
		event.db_set("team", None)

		context = AllEvents(query=title).as_context()
		cards = [card for day in context["upcoming_days"] for card in day["events"]]
		html = frappe.render_template(
			"{% from 'buzz/templates/event_page/timeline.html' import event_card %}{{ event_card(event) }}",
			{"event": cards[0]},
		)

		self.assertEqual([(card["title"], card["host_names"]) for card in cards], [(title, "")])
		self.assertNotIn("buzz-event-card-host", html)

	def test_all_events_pages_link_to_each_other(self):
		with patch.object(AllEvents, "rows", [frappe._dict()] * (PAGE_LENGTH + 1)):
			self.assertTrue(AllEvents(query="x", page=2).has_next)
		self.assertEqual(AllEvents(query="x", page=2).paging.url(3), "/events?q=x&page=3")
		self.assertEqual(AllEvents(page=2).paging.url(1), "/events")

	def test_search_results_point_at_the_listing_and_stay_out_of_the_index(self):
		for listing, path in ((AllEvents, "/events"), (CommunityDirectory, "/communities")):
			meta = listing(query="x").as_context()["meta"]
			self.assertEqual((meta["url"], meta["robots"]), (get_url(path), "noindex, follow"))
			self.assertNotIn("robots", listing().as_context()["meta"])

	def test_directory_searches_team_names(self):
		names = {
			card["name"]
			for card in CommunityDirectory(query=self.unfeatured.team_name).as_context()["communities"]
		}
		self.assertEqual(names, {self.unfeatured.team_name})

	def test_directory_lists_featured_teams_first(self):
		cards = CommunityDirectory().as_context()["communities"]
		featured = frappe.get_all(
			"Buzz Team", filters={"is_featured": 1, "is_published": 1}, pluck="team_name"
		)
		leading = [card["name"] for card in cards[: len(featured)]]
		self.assertIn(self.featured.team_name, leading)

	def test_directory_skips_unpublished_teams(self):
		hidden = BuzzTeamFactory.create_owned_by(self.owner)
		names = {
			card["name"] for card in CommunityDirectory(query=hidden.team_name).as_context()["communities"]
		}
		self.assertNotIn(hidden.team_name, names)
