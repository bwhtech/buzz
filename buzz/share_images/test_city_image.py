import io
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from PIL import Image

from buzz.events.doctype.event_venue.city_page import CityPage
from buzz.share_images.city_image import CityShareImage
from buzz.tests.factories import BuzzTeamFactory, EventVenueFactory

CENTRE = [77.594, 12.972]


def blank_png() -> bytes:
	output = io.BytesIO()
	Image.new("L", (1200, 630), 255).save(output, "PNG")
	return output.getvalue()


class TestCityShareImage(IntegrationTestCase):
	def setUp(self):
		self.city = f"Imagepur {frappe.generate_hash(length=6)}"

	def test_draws_a_share_sized_image_from_the_tiles(self):
		image = Image.open(io.BytesIO(CityShareImage(self.city, CENTRE).render(fetch=lambda x, y: {})))
		self.assertEqual(image.size, (1200, 630))

	def test_a_nearby_centre_keeps_the_image_a_new_one_draws_another(self):
		image = CityShareImage(self.city, CENTRE)
		self.assertEqual(image.file_name(), CityShareImage(self.city, [77.5941, 12.9721]).file_name())
		self.assertNotEqual(image.file_name(), CityShareImage(self.city, [77.7, 12.9]).file_name())

	@patch.object(CityShareImage, "render", lambda self: blank_png())
	def test_saving_replaces_the_citys_earlier_image(self):
		first = CityShareImage(self.city, CENTRE)
		first.save()
		moved = CityShareImage(self.city, [77.7, 12.9])
		url = moved.save()
		self.assertEqual(moved.saved_url(), url)
		self.assertIsNone(first.saved_url())


class TestCityPageShareImage(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.city = f"Sharepur {frappe.generate_hash(length=6)}"
		team = BuzzTeamFactory.create_owned_by().name
		EventVenueFactory.create(team=team, city=cls.city, latitude=CENTRE[1], longitude=CENTRE[0])

	@patch("buzz.share_images.city_image.enqueue_generate")
	def test_queues_the_image_until_it_is_drawn(self, enqueue):
		self.assertIsNone(CityPage(self.city).share_image())
		enqueue.assert_called_once_with(self.city)

	@patch.object(CityShareImage, "render", lambda self: blank_png())
	def test_shares_the_drawn_image(self):
		url = CityShareImage(self.city, CENTRE).save()
		self.assertTrue(CityPage(self.city).share_image().endswith(url))

	def test_a_city_without_coordinates_has_no_image(self):
		self.assertIsNone(CityPage(f"Nowhere {frappe.generate_hash(length=6)}").share_image())
