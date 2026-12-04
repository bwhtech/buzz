"""The share image of a topic page: its icon repeated across the card, fading in behind the name."""

import random
from xml.etree.ElementTree import ParseError

import frappe
from frappe import _
from PIL import Image

from buzz.events.og_image import OgImage, clear, render_if_stale, site_language
from buzz.events.og_text import OgText, font, is_drawable, tracking
from buzz.share_images.canvas import LIGHT, PADDING, SCALE, blank, finish, wordmark
from buzz.share_images.svg_icon import SvgIcon

# Bump when the drawing changes, so every topic renders again on its next save
RENDER_VERSION = 1
ICON_SIZE, STEP = 46 * SCALE, 92 * SCALE
# Share of icons drawn in full ink; the rest are faint
STRONG_SHARE, FAINT_ALPHA = 0.08, 0.22
FADE_START, FADE_END = 600 * SCALE, 820 * SCALE
TITLE_SIZE, TITLE_MIDDLE, LINE_SIZE = 80, 318, 30


def generate(topic_name: str):
	if not frappe.db.exists("Event Topic", topic_name):
		return
	topic = frappe.get_doc("Event Topic", topic_name)
	if topic.is_published:
		render_if_stale(TopicShareImage(topic))
	elif topic.og_image:
		clear(topic)


def enqueue_generate(topic_name: str):
	frappe.enqueue(
		"buzz.share_images.topic_image.generate",
		topic_name=topic_name,
		job_id=f"og-image-topic-{topic_name}",
		deduplicate=True,
		enqueue_after_commit=True,
	)


class TopicShareImage(OgImage):
	render_version = RENDER_VERSION

	def __init__(self, topic):
		self.doc = topic
		with site_language():
			self.lines = [_("Meetups, talks and workshops,"), _("from communities on Buzz.")]

	def hash_parts(self) -> list:
		return [self.doc.name, self.doc.icon_svg, self.lines]

	def can_render(self) -> bool:
		return is_drawable(self.doc.name)

	def render(self) -> bytes:
		image = blank()
		icon = self.icon()
		if icon:
			self.draw_pattern(image, icon)
			self.fade_behind_copy(image)
		self.draw_copy(image)
		return finish(image)

	def icon(self) -> Image.Image | None:
		try:
			return (
				SvgIcon(self.doc.icon_svg).render(ICON_SIZE, LIGHT["ink-title"])
				if self.doc.icon_svg
				else None
			)
		except (ParseError, ValueError, IndexError, ZeroDivisionError):
			return None

	def draw_pattern(self, image: Image.Image, icon: Image.Image):
		faint = icon.copy()
		faint.putalpha(icon.getchannel("A").point(lambda alpha: round(alpha * FAINT_ALPHA)))
		draw = random.Random(self.doc.name)
		for row in range(-1, 8):
			for column in range(14):
				glyph = icon if draw.random() < STRONG_SHARE else faint
				position = (column * STEP + (row % 2) * STEP // 2, row * STEP + 20 * SCALE)
				image.paste(glyph, position, glyph)

	def fade_behind_copy(self, image: Image.Image):
		"""Page colour on the left, giving way to the pattern on the right."""
		mask = Image.new("L", (FADE_END, 1), 255)
		for x in range(FADE_START, FADE_END):
			mask.putpixel((x, 0), round(255 * (1 - (x - FADE_START) / (FADE_END - FADE_START)) ** 1.6))
		mask = mask.resize((FADE_END, image.height))
		image.paste(LIGHT["page-bg"], (0, 0, FADE_END, image.height), mask)

	def draw_copy(self, image: Image.Image):
		mark = wordmark(LIGHT["ink-title"], 42 * SCALE)
		image.paste(mark, (PADDING, PADDING), mark)
		size = TITLE_SIZE * SCALE
		title = OgText(self.doc.name, font("SemiBold", size), tracking(size)).fit(FADE_START - PADDING)
		title.draw(image, (PADDING, TITLE_MIDDLE * SCALE), LIGHT["ink-title"])
		for index, line in enumerate(self.lines):
			middle = (TITLE_MIDDLE + 74 + index * 42) * SCALE
			OgText(line, font("Medium", LINE_SIZE * SCALE)).draw(image, (PADDING, middle), LIGHT["ink-muted"])
