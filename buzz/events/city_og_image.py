import hashlib
import math
import os

import frappe
from frappe import _
from frappe.utils import get_url
from frappe.website.utils import cleanup_page_name
from PIL import Image, ImageDraw

from buzz.events.banner_pattern import rings_banner
from buzz.events.default_og_image import static_og_image
from buzz.events.og_image import (
	BANNER_HEIGHT,
	COLOURS,
	COLUMN_GAP,
	HEIGHT,
	PADDING,
	WIDTH,
	WORDMARK_SIZE,
	delete_files,
	png_bytes,
	recoloured_wordmark,
	site_host,
	site_language,
)
from buzz.events.og_text import OgText, font, is_drawable, tracking

RENDER_VERSION = 1
CACHE_PREFIX = "buzz:city_og_image:"


def city_slug(city: str) -> str:
	return cleanup_page_name(city)


def cache_key(city: str) -> str:
	return f"{CACHE_PREFIX}{city_slug(city)}"


class CityOgImage:
	"""Share image for a city page, keyed by city name and upcoming event count."""

	def __init__(self, city: str):
		from buzz.events.doctype.event_venue.city_page import CityPage

		self.city = city
		self.slug = city_slug(city)
		self.upcoming_count = len(CityPage(city).upcoming_events)
		self.colours = dict(COLOURS["dark"])
		with site_language():
			self.subtitle = self.build_subtitle()

	def build_subtitle(self) -> str:
		if self.upcoming_count == 1:
			return _("1 upcoming event")
		if self.upcoming_count:
			return _("{0} upcoming events").format(self.upcoming_count)
		return _("Events on Buzz")

	def hash_parts(self) -> list:
		return [self.city, self.upcoming_count]

	def input_hash(self) -> str:
		parts = [RENDER_VERSION, *self.hash_parts(), site_host()]
		return hashlib.sha1(repr(parts).encode()).hexdigest()[:12]

	def file_name(self) -> str:
		return f"og-city-{self.slug}-{self.input_hash()}.png"

	def can_render(self) -> bool:
		return bool(self.city and self.slug and is_drawable(self.city))

	def render(self) -> bytes:
		# Design TBD — clean Buzz dark placeholder until final city OG artwork/layout is chosen.
		image = Image.new("RGB", (WIDTH, HEIGHT), self.colours["page-bg"])
		banner = rings_banner(
			self.city, (WIDTH, BANNER_HEIGHT), self.colours["border"], self.colours["surface"]
		)
		image.paste(banner, (0, 0))
		draw = ImageDraw.Draw(image)
		draw.line([(0, BANNER_HEIGHT), (WIDTH, BANNER_HEIGHT)], fill=self.colours["border"], width=1)
		brand_width = self.draw_brand(image, draw)
		self.draw_text(image, WIDTH - 2 * PADDING - brand_width - COLUMN_GAP)
		return png_bytes(image)

	def draw_text(self, image: Image.Image, max_width: int):
		top = BANNER_HEIGHT + (HEIGHT - BANNER_HEIGHT - (60 + 10 + 34)) // 2
		title = OgText(self.city, font("SemiBold", 52), tracking(52)).fit(max_width)
		title.draw(image, (PADDING, top + 30), self.colours["ink-title"])
		subtitle = OgText(self.subtitle, font("Medium", 26)).fit(max_width)
		subtitle.draw(image, (PADDING, top + 60 + 10 + 17), self.colours["ink-muted"])

	def draw_brand(self, image: Image.Image, draw: ImageDraw.ImageDraw) -> int:
		host_font, host = font("Medium", 20), site_host()
		top = BANNER_HEIGHT + (HEIGHT - BANNER_HEIGHT - (WORDMARK_SIZE[1] + 10 + 24)) // 2
		right = WIDTH - PADDING
		wordmark = recoloured_wordmark(self.colours["ink-title"])
		image.paste(wordmark, (right - WORDMARK_SIZE[0], top), wordmark)
		draw.text(
			(right, top + WORDMARK_SIZE[1] + 10 + 12),
			host,
			font=host_font,
			fill=self.colours["ink-muted"],
			anchor="rm",
		)
		return max(WORDMARK_SIZE[0], math.ceil(host_font.getlength(host)))

	def save(self) -> str:
		content = self.render()
		previous = existing_city_files(self.slug)
		file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": self.file_name(),
				"is_private": 0,
				"content": content,
			}
		).insert(ignore_permissions=True)
		delete_files(previous)
		frappe.cache.set_value(cache_key(self.city), file.file_url)
		return file.file_url


def existing_city_files(slug: str) -> list[str]:
	return frappe.get_all(
		"File",
		filters={
			"file_name": ["like", f"og-city-{slug}-%.png"],
			"attached_to_doctype": ["is", "not set"],
		},
		pluck="name",
	)


def file_exists_on_disk(file_url: str) -> bool:
	if not file_url or not file_url.startswith("/files/"):
		return False
	public_root = os.path.realpath(frappe.get_site_path("public", "files"))
	candidate = os.path.realpath(frappe.get_site_path("public", file_url.lstrip("/")))
	return os.path.commonpath((public_root, candidate)) == public_root and os.path.isfile(candidate)


def get_city_og_url(city: str) -> str | None:
	if not city:
		return None
	key = cache_key(city)
	cached = frappe.cache.get_value(key)
	if cached is not None:
		return cached if cached and file_exists_on_disk(cached) else None

	slug = city_slug(city)
	rows = frappe.get_all(
		"File",
		filters={
			"file_name": ["like", f"og-city-{slug}-%.png"],
			"attached_to_doctype": ["is", "not set"],
			"is_private": 0,
		},
		order_by="creation desc",
		limit=1,
		pluck="file_url",
	)
	file_url = rows[0] if rows and file_exists_on_disk(rows[0]) else ""
	frappe.cache.set_value(key, file_url)
	return file_url or None


def city_og_image_meta(city: str) -> dict:
	if file_url := get_city_og_url(city):
		return {
			"image": get_url(file_url),
			"image_size": (WIDTH, HEIGHT),
			"card": "summary_large_image",
		}
	return static_og_image("city")


def generate(city: str) -> str | None:
	if not city:
		return None
	image = CityOgImage(city)
	if not image.can_render():
		return None
	current = get_city_og_url(city)
	if current and current.endswith(image.file_name()):
		return current
	return image.save()


def enqueue_generate(city: str | None):
	if frappe.in_test or not city or not city_slug(city):
		return
	frappe.enqueue(
		"buzz.events.city_og_image.generate",
		city=city,
		job_id=f"og-image-city-{city_slug(city)}",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def enqueue_for_venue(doc, event=None):
	cities = {doc.city}
	before = doc.get_doc_before_save()
	if before and before.city:
		cities.add(before.city)
	for city in cities:
		enqueue_generate(city)


def enqueue_for_event(doc, event=None):
	venues = {doc.venue}
	before = doc.get_doc_before_save()
	if before and before.venue:
		venues.add(before.venue)
	cities = {frappe.db.get_value("Event Venue", venue, "city") for venue in venues if venue}
	for city in cities:
		enqueue_generate(city)


def enqueue_all_cities():
	from buzz.events.doctype.event_venue.city_page import city_routes

	for city in city_routes().values():
		enqueue_generate(city)
