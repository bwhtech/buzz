from unittest.mock import patch

import frappe

from buzz.api.maps.exceptions import CannotAddVenues, PlaceSearchFailed
from buzz.api.maps.schemas import PlacePrediction
from buzz.tests.factories import BuzzTeamMembershipFactory, EventVenueFactory, UserFactory
from buzz.tests.mcp_test_case import McpToolTestCase


class TestVenueTools(McpToolTestCase):
	def test_find_venues_lists_saved_and_searches_google_places_when_enabled(self):
		saved = EventVenueFactory.create(
			team=self.team_a, venue_name="Coffee Mill Roastery", address="Byculla, Mumbai"
		)
		prediction = PlacePrediction(
			place_id="ChIJsubko123", name="Ajji's House Subko", address="Bandra West, Mumbai"
		)
		with (
			patch("buzz.api.maps.venues.place_search_enabled", return_value=True),
			patch("buzz.api.maps.services.place_search_enabled", return_value=True),
			patch("buzz.api.maps.services.GooglePlaces.search", return_value=[prediction]),
		):
			result = self.call(self.alice, "find_venues", team=self.team_a, query="Coffee Mill")

		self.assertEqual([venue["name"] for venue in result["saved_venues"]], [saved.name])
		self.assertTrue(result["google_places_enabled"])
		self.assertEqual(result["google_places"][0]["place_id"], "ChIJsubko123")
		self.assertTrue(result["session_token"])
		self.assertIn("place_id", result["next_step"])

	def test_find_venues_guides_to_map_link_when_google_disabled(self):
		with patch("buzz.api.maps.venues.place_search_enabled", return_value=False):
			result = self.call(self.alice, "find_venues", team=self.team_a, query="Ajji's House")

		self.assertFalse(result["google_places_enabled"])
		self.assertEqual(result["google_places"], [])
		self.assertIsNone(result["session_token"])
		self.assertIn("Google Maps or OpenStreetMap", result["next_step"])

	def test_find_venues_falls_back_gracefully_when_google_fails(self):
		saved = EventVenueFactory.create(team=self.team_a, venue_name="Backup Hall", address="Pune")
		with (
			patch("buzz.api.maps.venues.place_search_enabled", return_value=True),
			patch("buzz.api.maps.services.place_search_enabled", return_value=True),
			patch("buzz.api.maps.services.GooglePlaces.search", side_effect=PlaceSearchFailed),
		):
			result = self.call(self.alice, "find_venues", team=self.team_a, query="Backup")

		self.assertEqual([venue["name"] for venue in result["saved_venues"]], [saved.name])
		self.assertEqual(result["google_places"], [])
		self.assertIsNone(result["session_token"])
		self.assertIn("Google Maps or OpenStreetMap", result["next_step"])

	def test_create_venue_via_google_place_id_and_assign_to_event(self):
		with (
			patch("buzz.api.maps.services.place_search_enabled", return_value=True),
			patch("buzz.api.maps.services.GooglePlaces.address_of", return_value="Bandra West, Mumbai"),
			patch("buzz.api.maps.services.VenueGeocoder.locate"),
		):
			venue = self.call(
				self.alice,
				"create_venue",
				team=self.team_a,
				venue_name="Ajji's House Subko",
				place_id="ChIJsubko456",
				session_token="tok-1",
			)
			duplicate = self.call(
				self.alice,
				"create_venue",
				team=self.team_a,
				venue_name="Ajji's House Subko",
				place_id="ChIJsubko456",
			)

		self.assertEqual(venue["google_place_id"], "ChIJsubko456")
		self.assertEqual(venue["address"], "Bandra West, Mumbai")
		self.assertEqual(duplicate["name"], venue["name"])

		updated = self.call(self.alice, "update_event", event=str(self.event_a), venue=venue["name"])[
			"result"
		]
		self.assertEqual(updated["venue"]["name"], venue["name"])

	def test_create_venue_via_google_maps_coordinate_link(self):
		link = (
			"https://www.google.com/maps/place/Ajji's+House+Subko/@19.0600,72.8300,17z/"
			"data=!3m1!4b1!4m6!3m5!1s0x0:0x0!8m2!3d19.0612!4d72.8315"
		)
		venue = self.call(self.alice, "create_venue", team=self.team_a, map_link=link)
		self.assertEqual(venue["venue_name"], "Ajji's House Subko")
		self.assertAlmostEqual(venue["latitude"], 19.0612, places=4)
		self.assertAlmostEqual(venue["longitude"], 72.8315, places=4)

	def test_create_venue_via_openstreetmap_link(self):
		link = "https://www.openstreetmap.org/#map=17/12.9716/77.5946"
		venue = self.call(
			self.alice, "create_venue", team=self.team_a, venue_name="Cubbon Park", map_link=link
		)
		self.assertEqual(venue["venue_name"], "Cubbon Park")
		self.assertAlmostEqual(venue["latitude"], 12.9716, places=4)
		self.assertAlmostEqual(venue["longitude"], 77.5946, places=4)

	def test_create_venue_via_address_only(self):
		venue = self.call(
			self.alice, "create_venue", team=self.team_a, venue_name="Studio", address="42 MG Road, Bengaluru"
		)
		self.assertEqual(venue["venue_name"], "Studio")
		self.assertEqual(venue["address"], "42 MG Road, Bengaluru")

	def test_create_venue_without_location_guides_agent(self):
		with (
			patch("buzz.api.maps.venues.place_search_enabled", return_value=False),
			self.assertRaisesRegex(frappe.ValidationError, "Google Maps or OpenStreetMap"),
		):
			self.call(self.alice, "create_venue", team=self.team_a, venue_name="Unknown Place")

	def test_viewer_can_find_saved_venues_but_cannot_create(self):
		viewer = UserFactory.create_once("mcp-venue-viewer@example.com").name
		BuzzTeamMembershipFactory.create(team=self.team_a, user=viewer, team_role="Viewer")
		EventVenueFactory.create(team=self.team_a, venue_name="Viewer Visible Hall", address="Delhi")
		with patch("buzz.api.maps.venues.place_search_enabled", return_value=False):
			result = self.call(viewer, "find_venues", team=self.team_a, query="Viewer")
		self.assertEqual(len(result["saved_venues"]), 1)
		with self.assertRaises(CannotAddVenues):
			self.call(viewer, "create_venue", team=self.team_a, venue_name="Blocked", address="Delhi")
