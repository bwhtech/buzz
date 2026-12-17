import io
import os
import tempfile
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_url, today
from PIL import Image

from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzFormFactory,
	BuzzTeamFactory,
	EventSponsorFactory,
	EventTicketTypeFactory,
	EventTopicFactory,
	EventVenueFactory,
	FileFactory,
	SpeakerProfileFactory,
	UserFactory,
)
from buzz.www.event.index import EventPage
from buzz.www.event.registration import RegistrationCard


class TestEventMeta(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.team = BuzzTeamFactory.create_owned_by(team_name="Meta Builders").name

	def create_event(self, *traits, **overrides):
		return frappe.get_doc(
			"Buzz Event", BuzzEventFactory.create(*traits, team=self.team, **overrides).name
		)

	def test_synthesizes_fallback_description_for_in_person_event(self):
		venue = EventVenueFactory.create(team=self.team, venue_name="Town Hall")
		event = self.create_event("in_person", venue=venue.name, short_description="", about="")
		context = EventPage(event.route).as_context()

		description = context["meta"]["description"]
		self.assertIn(context["event_date"]["full_date"], description)
		self.assertIn("Town Hall", description)
		self.assertIn("Hosted by Meta Builders", description)

	def test_synthesizes_fallback_description_for_online_multi_day_event(self):
		start = add_days(today(), 10)
		end = add_days(today(), 12)
		event = self.create_event(
			medium="Online", start_date=start, end_date=end, short_description="", about=""
		)
		context = EventPage(event.route).as_context()

		description = context["meta"]["description"]
		self.assertIn(context["date_range"]["date_range_with_weekdays"], description)
		self.assertIn("Online", description)
		self.assertIn("Hosted by Meta Builders", description)

	def test_undated_fallback_description_skips_tba(self):
		event = self.create_event(start_date=None, end_date=None, short_description="", about="")
		description = EventPage(event.route).as_context()["meta"]["description"]

		self.assertNotIn("Date to be announced", description)
		self.assertEqual(description, "Online · Hosted by Meta Builders")

	def test_short_description_is_preserved(self):
		event = self.create_event(short_description="Hand-written summary", about="<p>Ignored</p>")
		self.assertEqual(EventPage(event.route).as_context()["meta"]["description"], "Hand-written summary")

	def test_generated_og_image_reports_standard_dimensions(self):
		event = self.create_event(meta_image="", banner_image="", card_image="")
		frappe.db.set_value("Buzz Event", event.name, "og_image", "/files/og-event.png")

		meta = EventPage(event.route).as_context()["meta"]
		self.assertTrue(meta["image"].endswith("/files/og-event.png"))
		self.assertEqual(meta["image_size"], (1200, 630))
		self.assertEqual(meta["card"], "summary_large_image")

	def test_uploaded_banner_reports_no_dimensions_without_reading_the_file(self):
		buffer = io.BytesIO()
		Image.new("RGB", (800, 400)).save(buffer, "PNG")
		file = FileFactory.create(file_name="event-banner-test.png", content=buffer.getvalue())
		event = self.create_event(meta_image="", banner_image=file.file_url)
		self.addCleanup(frappe.delete_doc, "File", file.name, ignore_permissions=True)
		self.addCleanup(frappe.db.set_value, "Buzz Event", event.name, "banner_image", "")

		with patch("buzz.events.og_image.uploaded_image") as read_image:
			meta = EventPage(event.route).as_context()["meta"]
		self.assertIsNone(meta["image_size"])
		read_image.assert_not_called()

	def test_event_without_an_image_gets_the_shipped_buzz_image(self):
		event = self.create_event(meta_image="", banner_image="", card_image="")
		meta = EventPage(event.route).as_context()["meta"]

		self.assertEqual(meta["image"], get_url("/assets/buzz/images/og/buzz.png"))
		self.assertEqual((meta["card"], meta["image_size"]), ("summary_large_image", (1200, 630)))

	def test_static_event_fallback_does_not_pollute_structured_data(self):
		event = self.create_event(meta_image="", banner_image="", card_image="")
		with tempfile.TemporaryDirectory() as directory:
			root = os.path.join(os.path.realpath(directory), "og")
			with patch("buzz.events.default_og_image.og_images_root", return_value=root):
				without_static = EventPage(event.route).as_context()
				self.assertEqual(without_static["meta"]["image"], "")
				self.assertIsNone(without_static["meta"]["image_size"])
				self.assertEqual(without_static["meta"]["card"], "summary")

				os.makedirs(root, exist_ok=True)
				Image.new("RGB", (1200, 630)).save(os.path.join(root, "event.png"))
				with_static = EventPage(event.route).as_context()

		self.assertEqual(with_static["meta"]["image"], get_url("/assets/buzz/images/og/event.png"))
		self.assertEqual(with_static["meta"]["image_size"], (1200, 630))
		self.assertEqual(with_static["meta"]["card"], "summary_large_image")
		self.assertEqual(with_static["meta"]["image_alt"], event.title)
		self.assertNotIn("image", without_static["structured_data"])
		self.assertNotIn("image", with_static["structured_data"])

	def structured_data(self, event) -> dict:
		return EventPage(event.route).as_context()["structured_data"]

	def test_in_person_location_has_postal_address_and_coordinates(self):
		venue = EventVenueFactory.create(
			team=self.team,
			venue_name="Hall",
			address="1 Main Road",
			city="Testpur",
			venue_country="India",
			latitude=12.97,
			longitude=77.59,
		)
		location = self.structured_data(self.create_event("in_person", venue=venue.name))["location"]
		self.assertEqual(
			location["address"],
			{
				"@type": "PostalAddress",
				"streetAddress": "1 Main Road",
				"addressLocality": "Testpur",
				"addressCountry": "India",
			},
		)
		self.assertEqual(location["geo"], {"@type": "GeoCoordinates", "latitude": 12.97, "longitude": 77.59})

	def test_offers_each_ticket_type_with_its_price(self):
		event = self.create_event()
		BuzzFormFactory.set_registration_cutoff(event.name, None)
		EventTicketTypeFactory.create("paid", event=event.name, title="Supporter")
		offers = {offer["name"]: offer for offer in self.structured_data(event)["offers"]}

		self.assertEqual((offers["Supporter"]["price"], offers["Supporter"]["priceCurrency"]), (500, "INR"))
		free = next(offer for name, offer in offers.items() if name != "Supporter")
		self.assertEqual(free["price"], 0)
		self.assertTrue(free["priceCurrency"])
		self.assertEqual(free["availability"], "https://schema.org/InStock")

	def test_sold_out_event_offers_nothing_in_stock(self):
		event = self.create_event()
		BuzzFormFactory.set_registration_cutoff(event.name, None)
		with patch.object(RegistrationCard, "state_card", return_value={"state": "sold-out"}):
			offer = self.structured_data(event)["offers"]
		self.assertEqual(offer["availability"], "https://schema.org/SoldOut")
		self.assertNotIn("price", offer)

	def test_organizer_links_the_hosts_public_page(self):
		team = BuzzTeamFactory.create_owned_by(team_name="Public Hosts")
		frappe.db.set_value("Buzz Team", team.name, {"is_published": 1, "route": f"hosts-{team.name}"})
		event = frappe.get_doc("Buzz Event", BuzzEventFactory.create(team=team.name).name)
		organizer = self.structured_data(event)["organizer"]
		self.assertEqual(organizer["url"], get_url(f"/hosts-{team.name}"))

	def test_names_status_speakers_sponsors_and_keywords(self):
		topic = EventTopicFactory.create().name
		event = self.create_event(topics=[{"topic": topic}])
		speaker = SpeakerProfileFactory.create(
			user=UserFactory.create_once("meta-speaker@example.com").name,
			designation="Engineer",
		)
		event.append("featured_speakers", {"speaker": speaker.name})
		event.save()
		EventSponsorFactory.create(event=event.name, company_name="Acme", website="https://acme.test")
		data = self.structured_data(event)

		self.assertEqual(data["eventStatus"], "https://schema.org/EventScheduled")
		self.assertEqual(
			data["performer"], [{"@type": "Person", "name": speaker.display_name, "jobTitle": "Engineer"}]
		)
		self.assertIn({"@type": "Organization", "name": "Acme", "url": "https://acme.test"}, data["sponsor"])
		self.assertEqual(data["keywords"], f"{topic}, {event.category}")
