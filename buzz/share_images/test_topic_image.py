import io
from unittest import TestCase
from unittest.mock import patch

from frappe.tests import IntegrationTestCase
from PIL import Image

from buzz.share_images.svg_icon import SvgIcon
from buzz.share_images.topic_image import TopicShareImage, generate
from buzz.tests.factories import EventTopicFactory

SPARKLES = (
	'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
	'stroke-width="2"><path d="M20 2v4"/><path d="M22 4h-4"/><circle cx="4" cy="20" r="2"/>'
	'<path d="M3 3a9 9 0 0 1 9 9"/></svg>'
)


def ink_box(image: Image.Image) -> tuple[int, int, int, int] | None:
	return image.getchannel("A").getbbox()


class TestSvgIcon(TestCase):
	def test_draws_lines_circles_and_arcs_inside_the_view_box(self):
		icon = SvgIcon(SPARKLES).render(240, "#111111")
		left, top, right, bottom = ink_box(icon)
		# The arc starts at (3, 3) and the circle reaches (6, 22) on the 24 unit grid
		self.assertLess(left, 30)
		self.assertLess(top, 40)
		self.assertGreater(bottom, 210)
		self.assertLessEqual(right, 240)

	def test_an_empty_icon_draws_nothing(self):
		icon = SvgIcon('<svg viewBox="0 0 24 24"></svg>').render(48, "#111111")
		self.assertIsNone(ink_box(icon))


class TestTopicShareImage(IntegrationTestCase):
	def test_draws_a_share_sized_image(self):
		topic = EventTopicFactory.build(icon_svg=SPARKLES)
		image = Image.open(io.BytesIO(TopicShareImage(topic).render()))
		self.assertEqual(image.size, (1200, 630))

	def test_a_broken_icon_still_draws_the_name(self):
		topic = EventTopicFactory.build(icon_svg="<svg><path d=")
		self.assertIsNone(TopicShareImage(topic).icon())
		self.assertTrue(TopicShareImage(topic).render())

	def test_a_new_icon_draws_a_new_image(self):
		topic = EventTopicFactory.build(icon_svg=SPARKLES)
		before = TopicShareImage(topic).file_name()
		topic.icon_svg = SPARKLES.replace("M20 2v4", "M18 2v4")
		self.assertNotEqual(TopicShareImage(topic).file_name(), before)

	@patch("buzz.share_images.topic_image.enqueue_generate")
	def test_publishing_queues_the_image(self, enqueue):
		topic = EventTopicFactory.create(icon_svg=SPARKLES, is_published=1)
		enqueue.assert_called_with(topic.name)

	@patch("buzz.share_images.topic_image.enqueue_generate")
	def test_the_job_saves_the_image_and_unpublishing_clears_it(self, _enqueue):
		topic = EventTopicFactory.create(icon_svg=SPARKLES, is_published=1)
		generate(topic.name)
		topic.reload()
		self.assertTrue(topic.og_image.endswith(TopicShareImage(topic).file_name()))
		topic.is_published = 0
		topic.save()
		generate(topic.name)
		topic.reload()
		self.assertFalse(topic.og_image)
