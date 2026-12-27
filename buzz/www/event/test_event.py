from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today
from frappe.website.utils import cleanup_page_name

from buzz.events.doctype.buzz_team.buzz_team import create_personal_team_for
from buzz.events.doctype.buzz_team.team_page import TeamPage
from buzz.events.doctype.event_venue.city_page import city_routes
from buzz.tests.factories import (
	AdditionalEventPageFactory,
	BuzzEventFactory,
	BuzzFormFactory,
	BuzzScheduleFactory,
	BuzzScheduleTrackFactory,
	BuzzTeamFactory,
	CommunityEventRequestFactory,
	CommunityFollowerFactory,
	EventHostFactory,
	EventTalkFactory,
	EventTopicFactory,
	EventVenueFactory,
	SpeakerProfileFactory,
	UserFactory,
)
from buzz.www.event.date_range import format_day, join_parts
from buzz.www.event.host_cards import BIO_LENGTH, HostCards
from buzz.www.event.index import EventPage
from buzz.www.event.registration import RegistrationCard


class TestEventPage(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		owner = UserFactory.create_once("event-page-owner@example.com").name
		cls.team = BuzzTeamFactory.create_owned_by(owner, team_name="Event Page Team").name
		event = BuzzEventFactory.create(team=cls.team, about="<p><b>Welcome</b></p>")
		cls.event, cls.route = str(event.name), event.route

	def test_published_event_context(self):
		context = self.context()
		self.assertEqual(str(context["event"].name), self.event)
		self.assertEqual([host.label for host in context["hosts"]], ["Event Page Team"])
		self.assertTrue(context["timezone_label"])

	def test_unpublished_event_is_not_found(self):
		route = self.create_event(is_published=0).route
		with self.assertRaises(frappe.PageDoesNotExistError):
			EventPage(route)

	def test_unknown_route_is_not_found(self):
		with self.assertRaises(frappe.PageDoesNotExistError):
			EventPage("no-such-event-route")

	def test_guest_sees_same_context(self):
		expected = self.context()
		with self.set_user("Guest"):
			context = self.context()
		self.assertEqual(context["hosts"], expected["hosts"])
		self.assertEqual(context["event_date"], expected["event_date"])

	def test_schedule_time_before_ten(self):
		event = self.create_event(start_time="08:00:00")
		save_schedule(
			event, {"type": "Break", "title": "Coffee", "start_time": "09:00:00", "end_time": "09:30:00"}
		)
		row = EventPage(event.route).schedule[0]["rows"][0]
		self.assertEqual(row["time"], "09:00 \u2013 09:30")
		self.assertEqual(row["title"], "Coffee")

	def test_schedule_talk_shows_title_and_speakers(self):
		event = self.create_event()
		speaker_user = UserFactory.create(first_name="Asha", last_name="Rao").name
		speaker = SpeakerProfileFactory.create(user=speaker_user).name
		talk = EventTalkFactory.create(
			event=event.name, title="Scaling apps", speakers=[{"speaker": speaker}]
		)
		event.append("featured_speakers", {"speaker": speaker})
		event.save()
		row = {"type": "Talk", "reference_doctype": "Event Talk", "reference_document": talk.name}
		save_schedule(event, {**row, "start_time": "10:00:00", "end_time": "10:30:00"})
		page = EventPage(event.route)
		context = page.as_context()
		row = page.schedule[0]["rows"][0]
		self.assertEqual((row["title"], row["speakers"]), ("Scaling apps", "Asha Rao"))
		self.assertEqual(context["speakers"][0]["name"], "Asha Rao")

	def test_unpublished_schedule_is_hidden(self):
		event = self.create_event()
		save_schedule(
			event, {"type": "Break", "start_time": "09:00:00", "end_time": "09:30:00"}, is_published=0
		)
		self.assertEqual(EventPage(event.route).schedule, [])

	def test_schedule_days_follow_their_order_and_labels(self):
		event = self.create_event()
		next_day = add_days(event.start_date, 1)
		days = [{"date": next_day, "label": "Workshops"}, {"date": event.start_date, "label": ""}]
		save_schedule(event, {"type": "Break", "start_time": "09:00:00", "end_time": "09:30:00"}, days=days)
		save_schedule(
			event, {"date": next_day, "type": "Workshop", "start_time": "09:00:00", "end_time": "10:00:00"}
		)
		labels = [day["day"] for day in EventPage(event.route).schedule]
		self.assertEqual(labels, ["Workshops", format_day(event.start_date)])

	def test_join_parts_strips_spaces_around_each_part(self):
		self.assertEqual(join_parts(["Engineer ", " Frappe"], ", "), "Engineer, Frappe")
		self.assertEqual(join_parts(["  ", "Frappe"], ", "), "Frappe")

	def test_time_zone_falls_back_to_system(self):
		self.set_event({"time_zone": "", "time_zone_label": ""})
		self.assertTrue(EventPage(self.route).timezone_label)

	def test_team_hosts_first_then_co_hosts(self):
		event = self.create_event()
		for name in ("Acme Page Host", "Beta Page Host"):
			event.append("co_hosts", {"host": EventHostFactory.create(team=self.team, host_name=name).name})
		event.save()
		hosts = EventPage(event.route).as_context()["hosts"]
		self.assertEqual(
			[host.label for host in hosts], ["Event Page Team", "Acme Page Host", "Beta Page Host"]
		)

	def test_personal_team_is_hosted_by_its_owner(self):
		user = UserFactory.create(first_name="Mira", last_name="Host", user_image="/files/mira.png").name
		team = create_personal_team_for(user).name
		event = BuzzEventFactory.create(team=team)

		with self.change_settings("Buzz Settings", enable_personal_teams=1):
			host = EventPage(event.route).as_context()["hosts"][0]

		username = frappe.db.get_value("User", user, "username")
		self.assertEqual((host.label, host.logo, host.url), ("Mira Host", "/files/mira.png", f"/@{username}"))

	def test_disabled_owner_of_a_personal_team_is_not_linked(self):
		user = UserFactory.create().name
		event = BuzzEventFactory.create(team=create_personal_team_for(user).name)
		frappe.db.set_value("User", user, "enabled", 0)

		with self.change_settings("Buzz Settings", enable_personal_teams=1):
			host = EventPage(event.route).as_context()["hosts"][0]

		self.assertIsNone(host.url)

	def test_personal_team_whose_owner_was_deleted_keeps_its_own_name(self):
		user = UserFactory.create().name
		team = create_personal_team_for(user)
		event = BuzzEventFactory.create(team=team.name)
		frappe.db.delete("User", {"name": user})

		host = EventPage(event.route).as_context()["hosts"][0]

		self.assertEqual((host.label, host.url), (team.team_name, None))

	def test_personal_host_is_not_linked_while_personal_teams_are_off(self):
		team = create_personal_team_for(UserFactory.create().name).name
		event = BuzzEventFactory.create(team=team)

		with self.change_settings("Buzz Settings", enable_personal_teams=0):
			host = EventPage(event.route).as_context()["hosts"][0]

		self.assertIsNone(host.url)

	def test_links_keep_table_order_and_drop_unsafe_urls(self):
		event = self.create_event()
		event.append(
			"external_links", {"icon": "map-pin", "label": "Venue map", "url": "https://maps.example.com"}
		)
		event.append("external_links", {"label": "Slides", "url": "https://slides.example.com"})
		event.save()
		frappe.db.set_value("Event External Link", event.external_links[1].name, "url", "javascript:alert(1)")

		links = EventPage(event.route).as_context()["links"]

		self.assertEqual([link["label"] for link in links], ["Venue map"])
		self.assertIn("M20 10c0", links[0]["icon_svg"])

	def test_additional_page_is_listed_with_its_content(self):
		# A fresh event: the class shares one event and rolls back per class, so pages
		# another test created would otherwise sit in this list too.
		event = self.create_event()
		page = AdditionalEventPageFactory.create(
			event=event.name, title="Travel", content="<p>Trains</p>", is_published=1
		)
		pages = EventPage(event.route).as_context()["pages"]
		self.assertEqual([(row["key"], row["label"]) for row in pages], [(page.name, "Travel")])
		self.assertIn("Trains", pages[0]["content"])

	def test_unpublished_additional_page_is_hidden(self):
		event = self.create_event()
		AdditionalEventPageFactory.create(event=event.name, title="Draft")
		self.assertEqual(EventPage(event.route).as_context()["pages"], [])

	def test_additional_pages_are_tabbed_in_display_order(self):
		event = self.create_event()
		AdditionalEventPageFactory.create(event=event.name, title="Travel", is_published=1, display_order=2)
		AdditionalEventPageFactory.create(
			event=event.name, title="Code of conduct", is_published=1, display_order=1
		)
		pages = EventPage(event.route).as_context()["pages"]
		self.assertEqual([row["label"] for row in pages], ["Code of conduct", "Travel"])

	def test_tabs_list_only_sections_with_content(self):
		self.assertEqual([tab["key"] for tab in self.context()["tabs"]], ["about"])

	def test_schedule_tab_links_to_the_schedule_page(self):
		event = self.create_event()
		save_schedule(event, {"type": "Break", "start_time": "09:00:00", "end_time": "09:30:00"})
		tabs = {tab["key"]: tab for tab in EventPage(event.route).as_context()["tabs"]}
		self.assertEqual(tabs["schedule"]["url"], f"/events/{event.route}/schedule")
		self.assertNotIn("url", tabs["about"])

	def test_schedule_groups_parallel_sessions_and_keeps_all_track_rows_alone(self):
		event = self.create_event()
		schedule = BuzzScheduleFactory.create(event=str(event.name), is_published=1)
		tracks = [BuzzScheduleTrackFactory.create(schedule=schedule.name).name for _ in range(2)]
		schedule.reload()
		times = {"start_time": "10:00:00", "end_time": "11:00:00", "date": event.start_date}
		for track in tracks:
			schedule.append("items", {**times, "type": "Talk", "title": "Parallel", "track": track})
		schedule.append("items", {**times, "type": "Break", "title": "Coffee", "all_tracks": 1})
		schedule.save()
		day = EventPage(event.route).schedule[0]
		self.assertEqual([len(slot["rows"]) for slot in day["slots"]], [1, 2])
		self.assertEqual(day["slots"][0]["rows"][0]["track_key"], "")
		self.assertTrue(all(row["track"] for row in day["slots"][1]["rows"]))

	def test_description_falls_back_to_about(self):
		self.set_event({"short_description": "", "about": "<p>Tom &amp; Jerry " + "word " * 60})
		description = self.context()["meta"]["description"]
		self.assertTrue(description.startswith("Tom & Jerry word"))
		self.assertLessEqual(len(description), 160)

	def test_private_image_is_skipped(self):
		self.set_event(
			{"meta_image": "/private/files/meta.png", "banner_image": "/files/banner.png", "card_image": ""}
		)
		meta = self.context()["meta"]
		self.assertTrue(meta["image"].endswith("/files/banner.png"))
		self.assertEqual(meta["card"], "summary_large_image")

	def test_no_image_uses_buzz_fallback_and_summary_when_missing(self):
		self.set_event({"meta_image": "", "og_image": "", "banner_image": "", "card_image": ""})
		meta = self.context()["meta"]
		self.assertTrue(meta["image"].endswith("/assets/buzz/images/og/buzz.png"))
		self.assertEqual(meta["card"], "summary_large_image")

		with patch("buzz.events.default_og_image.resolve_static_path", return_value=None):
			meta = self.context()["meta"]
		self.assertEqual((meta["image"], meta["card"]), ("", "summary"))

	def test_online_event_links_the_page_not_the_join_link(self):
		self.set_event({"medium": "Online"})
		data = self.context()["structured_data"]
		self.assertEqual(data["location"], {"@type": "VirtualLocation", "url": data["url"]})

	def test_no_offer_when_registrations_are_closed(self):
		BuzzFormFactory.set_registration_cutoff(self.event, f"{add_days(today(), -30)} 00:00:00")
		self.assertNotIn("offers", self.context()["structured_data"])

	def test_links_its_topics_and_city(self):
		topic = EventTopicFactory.create(is_published=1)
		venue = EventVenueFactory.create(team=self.team, city=f"Linkpur {frappe.generate_hash(length=6)}")
		city_routes.clear_cache()
		event = self.create_event(medium="In Person", venue=venue.name, topics=[{"topic": topic.name}])

		context = EventPage(event.route).as_context()

		self.assertEqual(context["event_topics"], [{"name": topic.name, "url": f"/{topic.route}"}])
		self.assertEqual(
			context["city_link"], {"name": venue.city, "url": f"/{cleanup_page_name(venue.city)}"}
		)

	def set_event(self, values: dict):
		frappe.db.set_value("Buzz Event", self.event, values)

	def context(self) -> dict:
		return EventPage(self.route).as_context()

	def create_event(self, **overrides):
		"""Read back, so the tests edit a plain document rather than the factory's subclass."""
		return frappe.get_doc("Buzz Event", BuzzEventFactory.create(team=self.team, **overrides).name)


def save_schedule(event, row: dict, **schedule_values):
	"""Add `row` to the event's schedule, creating a published one on first use."""
	name = frappe.db.get_value("Buzz Schedule", {"event": event.name})
	schedule = frappe.get_doc("Buzz Schedule", name) if name else None
	if not schedule:
		schedule = BuzzScheduleFactory.create(event=str(event.name), **{"is_published": 1, **schedule_values})
	schedule.append("items", {"date": event.start_date, "all_tracks": 1, **row})
	schedule.save()


class TestHostCards(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = UserFactory.create_once("host-cards-owner@example.com").name

	def setUp(self):
		# A new team per test, as each counts the team's events
		self.team = self.create_team(short_description="Meetups  for\neveryone")

	def test_counts_and_cities_come_from_published_events_only(self):
		for city in ("Pune", "Pune", "Delhi"):
			self.create_event_in(city)
		self.create_event_in("Secret City", is_published=0)
		self.create_event_in("Online City", medium="Online")

		card = self.cards(self.create_event_in("Pune"))["hosts"][0]

		self.assertEqual(card["bio"], "Meetups for everyone")
		self.assertEqual(card["events"], "5 events")
		self.assertEqual(card["cities"], "Pune and Delhi")

	def test_event_count_matches_the_community_page(self):
		event = self.create_event_in("Pune")
		CommunityEventRequestFactory.create("approved", community=self.team)
		CommunityEventRequestFactory.create(community=self.team)

		page = TeamPage(frappe.get_doc("Buzz Team", self.team))

		self.assertEqual(page.hosted_count, 2)
		self.assertEqual(self.cards(event)["hosts"][0]["events"], "2 events")

	def test_names_three_cities_and_counts_the_rest(self):
		for city in ("Agra", "Bhopal", "Cochin"):
			event = self.create_event_in(city)
		self.assertEqual(self.cards(event)["hosts"][0]["cities"], "Agra, Bhopal, and Cochin")

		event = self.create_event_in("Delhi")
		self.assertEqual(self.cards(event)["hosts"][0]["cities"], "Agra, Bhopal, and 2 more")

	def test_a_long_bio_is_trimmed_on_the_server(self):
		# No spaces to break at, as in Chinese or Japanese
		self.set_team({"short_description": "語" * 400})
		bio = self.cards(self.create_event_in("Pune"))["hosts"][0]["bio"]
		self.assertEqual((len(bio), bio[-1]), (BIO_LENGTH, "…"))

	def test_an_unpublished_team_has_no_card(self):
		self.set_team({"is_published": 0})
		self.assertIsNone(self.cards(self.create_event_in("Pune")))

	def test_a_typed_in_host_shows_its_by_line_and_no_card(self):
		event = self.create_event_in("Pune")
		host = EventHostFactory.create(team=self.team, host_name="Workbench", by_line="Venue partner")
		event = frappe.get_doc("Buzz Event", event.name)
		event.append("co_hosts", {"host": host.name})
		event.save()

		self.assertEqual(EventPage(event.route).hosts()[1].by_line, "Venue partner")
		self.assertIsNone(self.cards(event)["hosts"][1])

	def test_a_personal_team_shows_its_owners_bio_and_cannot_be_followed(self):
		self.enterContext(self.change_settings("Buzz Settings", enable_personal_teams=1))
		user = UserFactory.create(bio="Runs design").name
		event = BuzzEventFactory.create(team=create_personal_team_for(user).name)

		self.assertEqual(
			self.cards(event)["hosts"][0], {"bio": "Runs design", "events": "1 event", "cities": ""}
		)

		frappe.db.set_value("User", user, "enabled", 0)
		self.assertIsNone(self.cards(event))

	def test_a_followed_team_is_marked_for_its_follower_only(self):
		follower = CommunityFollowerFactory.create(team=self.team).user
		event = self.create_event_in("Pune")

		with self.set_user(follower):
			self.assertEqual(self.follow_state(event), (False, 1, True))
		with self.set_user("Guest"):
			self.assertEqual(self.follow_state(event), (True, 1, False))

	def test_query_count_does_not_grow_with_the_hosts(self):
		self.enterContext(self.change_settings("Buzz Settings", enable_personal_teams=1))
		small, large = (self.create_event_with_co_hosts(pairs) for pairs in (1, 2))

		self.assertEqual(self.count_queries(small), self.count_queries(large))

	def create_event_with_co_hosts(self, pairs: int):
		"""A community and a person per pair, so each kind of lookup runs at every size."""
		event = frappe.get_doc("Buzz Event", self.create_event_in("Pune").name)
		for _ in range(pairs):
			for team in (self.create_team(), create_personal_team_for(UserFactory.create().name).name):
				event.append("co_hosts", {"team": team, "status": "Accepted"})
		event.save()
		return event

	def count_queries(self, event) -> int:
		self.cards(event)  # the first read also fills the document cache
		with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
			cards = self.cards(event)
		self.assertTrue(all(cards["hosts"]))
		return sql.call_count

	def cards(self, event) -> dict | None:
		return HostCards(EventPage(event.route).hosts()).as_context()

	def follow_state(self, event) -> tuple:
		cards = self.cards(event)
		host = cards["hosts"][0]
		self.assertEqual(host["team"], self.team)
		return cards["is_guest"], host["followers"], host["following"]

	def create_team(self, **values) -> str:
		return BuzzTeamFactory.create_owned_by(self.owner, "community", **values).name

	def set_team(self, values: dict):
		frappe.db.set_value("Buzz Team", self.team, values)

	def create_event_in(self, city: str, **values):
		venue = EventVenueFactory.create(team=self.team, city=city).name
		return BuzzEventFactory.create(team=self.team, **{"medium": "In Person", "venue": venue, **values})


class TestBookedTicketsLink(IntegrationTestCase):
	def test_links_to_the_event_in_the_dashboard(self):
		event = frappe._dict(name="EVT-0001")
		card = RegistrationCard(event)
		card.booked_ticket_count = 2

		self.assertEqual(
			card.booked_tickets(), {"label": "2 tickets", "url": "/b/manage/events?event=EVT-0001"}
		)
