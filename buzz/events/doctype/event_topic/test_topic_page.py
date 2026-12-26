import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from buzz.events.doctype.event_topic.topic_page import TopicPage
from buzz.tests.factories import BuzzEventFactory, BuzzTeamFactory, EventTopicFactory


def event_titles(days: list[dict]) -> list[str]:
	return [event["title"] for day in days for event in day["events"]]


class TestTopicPage(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.topic = EventTopicFactory.create(is_published=1)
		team = BuzzTeamFactory.create_owned_by(team_name="Topic Hosts")
		for title, offset in (("Upcoming Topic Meetup", 7), ("Past Topic Meetup", -30)):
			day = add_days(today(), offset)
			BuzzEventFactory.create(
				title=title, team=team.name, start_date=day, end_date=day, topics=[{"topic": cls.topic.name}]
			)
		BuzzEventFactory.create(title="Untagged Meetup", team=team.name, start_date=add_days(today(), 7))

	def context(self) -> dict:
		return TopicPage(frappe.get_doc("Event Topic", self.topic.name)).as_context()

	def test_upcoming_lists_only_the_topics_events(self):
		self.assertEqual(event_titles(self.context()["upcoming_days"]), ["Upcoming Topic Meetup"])

	def test_topic_with_events_is_indexed_and_an_empty_one_is_not(self):
		self.assertNotIn("robots", self.context()["meta"])
		empty = EventTopicFactory.create(is_published=1)
		meta = TopicPage(frappe.get_doc("Event Topic", empty.name)).as_context()["meta"]
		self.assertEqual(meta["robots"], "noindex, follow")

	def test_structured_data_lists_upcoming_events(self):
		page, trail = self.context()["structured_data"]
		self.assertEqual(page["@type"], "CollectionPage")
		self.assertEqual(
			[item["name"] for item in page["mainEntity"]["itemListElement"]], ["Upcoming Topic Meetup"]
		)
		self.assertEqual(trail["itemListElement"][-1]["name"], f"{self.topic.name} Events")

	def test_past_lists_only_the_topics_events(self):
		self.assertEqual(event_titles(self.context()["past_days"]), ["Past Topic Meetup"])

	def test_stats_do_not_count_a_missing_team_as_a_host(self):
		topic = EventTopicFactory.create(is_published=1)
		for _ in range(2):
			event = BuzzEventFactory.create(start_date=add_days(today(), 7), topics=[{"topic": topic.name}])
		event.db_set("team", None)

		stats = TopicPage(topic).stats()

		self.assertEqual([stat["value"] for stat in stats if stat["label"] in ("host", "hosts")], [1])
