"""The share image of a city page: its map, the name set in a clearing, the Buzz wordmark beneath.

A city is not a document, so its image is a public File found by name, and is drawn in a job: the
map needs about fifteen vector tiles from OpenFreeMap."""

import hashlib

import frappe
from frappe import _
from frappe.website.utils import cleanup_page_name
from PIL import Image, ImageDraw, ImageFilter

from buzz.events.og_text import OgText, font
from buzz.share_images.canvas import (
	LARGE_HEIGHT,
	LARGE_WIDTH,
	LIGHT,
	PADDING,
	SCALE,
	centred_text,
	finish,
	joan,
	paste_centre,
	wordmark,
)
from buzz.share_images.city_map import CityMap, fetch_tile

# Bump when the drawing changes, so every city renders again on its next visit
RENDER_VERSION = 1
ZOOM = 12.5
# The clearing is an ellipse this far either side of the middle, softened by the blur
CLEARING_RADII, CLEARING_BLUR = (430 * SCALE, 190 * SCALE), 90 * SCALE


def generate(city: str):
	from buzz.events.doctype.event_venue.city_page import CityPage

	centre = CityPage(city).center()
	if centre:
		image = CityShareImage(city, centre)
		if not image.saved_url():
			image.save()


def enqueue_generate(city: str):
	frappe.enqueue(
		"buzz.share_images.city_image.generate",
		city=city,
		job_id=f"og-image-city-{cleanup_page_name(city)}",
		deduplicate=True,
	)


class CityShareImage:
	def __init__(self, city: str, centre: list[float]):
		self.city = city
		# MapLibre's order, as CityPage.center gives it; rounded so a new venue nearby keeps the image
		self.longitude, self.latitude = (round(value, 3) for value in centre)

	def prefix(self) -> str:
		return f"og-city-{cleanup_page_name(self.city)}-"

	def file_name(self) -> str:
		parts = repr([RENDER_VERSION, self.city, self.latitude, self.longitude])
		return f"{self.prefix()}{hashlib.sha1(parts.encode()).hexdigest()[:12]}.png"

	def saved_url(self) -> str | None:
		return frappe.db.get_value("File", {"file_name": self.file_name(), "is_private": 0}, "file_url")

	def save(self) -> str:
		content = self.render()
		for name in frappe.get_all(
			"File", filters={"file_name": ["like", f"{self.prefix()}%"]}, pluck="name"
		):
			frappe.delete_doc("File", name, ignore_permissions=True)
		file = {"doctype": "File", "file_name": self.file_name(), "is_private": 0, "content": content}
		return frappe.get_doc(file).insert(ignore_permissions=True).file_url

	def render(self, fetch=fetch_tile) -> bytes:
		quiet = (CLEARING_RADII[0] * 1.15, CLEARING_RADII[1] * 1.3)
		view = CityMap((self.latitude, self.longitude), ZOOM, (LARGE_WIDTH, LARGE_HEIGHT), SCALE, quiet)
		image = view.render(fetch)
		self.clear_middle(image)
		eyebrow = OgText(_("Events in").upper(), font("SemiBold", 22 * SCALE), 4 * SCALE)
		centred_text(image, eyebrow, 228 * SCALE, LIGHT["ink-muted"])
		name = OgText(self.city, joan(110 * SCALE)).fit(LARGE_WIDTH - 4 * PADDING)
		centred_text(image, name, 318 * SCALE, LIGHT["ink-title"])
		paste_centre(image, wordmark(LIGHT["ink-title"], 42 * SCALE), (LARGE_WIDTH / 2, 456 * SCALE))
		self.credit(image)
		# Every colour here is a grey, and a one-channel PNG is a third of the size
		return finish(image.convert("L"))

	def clear_middle(self, image: Image.Image):
		mask = Image.new("L", image.size, 0)
		(x, y), (rx, ry) = (LARGE_WIDTH / 2, LARGE_HEIGHT / 2), CLEARING_RADII
		ImageDraw.Draw(mask).ellipse((x - rx, y - ry, x + rx, y + ry), fill=235)
		image.paste(
			LIGHT["page-bg"], (0, 0, *image.size), mask.filter(ImageFilter.GaussianBlur(CLEARING_BLUR))
		)

	def credit(self, image: Image.Image):
		# OpenStreetMap's licence asks for its credit wherever the map is shown
		position = (LARGE_WIDTH - 24 * SCALE, LARGE_HEIGHT - 20 * SCALE)
		ImageDraw.Draw(image).text(
			position, "© OpenStreetMap", font=font("Medium", 13 * SCALE), fill=LIGHT["ink-muted"], anchor="rs"
		)
