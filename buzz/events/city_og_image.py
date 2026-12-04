import io
import math
import os
import re
from concurrent.futures import ThreadPoolExecutor
from functools import cache

import frappe
import requests
from frappe import _
from frappe.utils import get_url
from frappe.website.utils import cleanup_page_name
from PIL import Image, ImageDraw, ImageFont

from buzz.events.banner_pattern import rings_banner
from buzz.events.default_og_image import static_og_image
from buzz.events.og_image import (
	HEIGHT,
	WIDTH,
	WORDMARK_SIZE,
	OgImage,
	delete_files,
	png_bytes,
	recoloured_wordmark,
	site_language,
)
from buzz.events.og_text import OgText, font

RENDER_VERSION = 2
CACHE_PREFIX = "buzz:city_og_image:"
MISS_CACHE_SECONDS = 300

MAP_ZOOM = 13
TILE_SIZE = 256
MAP_TILE_URL = "https://tile.openstreetmap.org/{zoom}/{tile_x}/{tile_y}.png"
MAP_USER_AGENT = "Buzz/1.0 (+https://buzz.events)"
MAP_REQUEST_TIMEOUT = 3.0
MAP_WORKERS = 2
MAX_TILE_BYTES = 2 * 1024 * 1024
MAP_TONE_WEIGHT = 0.26
MAX_MERCATOR_LATITUDE = 85.05112878

VIGNETTE_RADIUS_X = 550
VIGNETTE_RADIUS_Y = 285
VIGNETTE_MAX_ALPHA = 248

CITY_FONT_MAX_SIZE = 112
CITY_FONT_MIN_SIZE = 56
CITY_FONT_STEP = 4
CITY_TEXT_MARGIN = 160
LABEL_FONT_SIZE = 21
LABEL_LETTER_SPACING = 4.5
ATTRIBUTION_FONT_SIZE = 14
MISSING_GLYPH = "\uffff"

INK_TITLE = "#111111"
INK_MUTED = "#666666"
FALLBACK_BACKGROUND = "#f7f7f7"
FALLBACK_RING = "#ebebeb"


def city_slug(city: str) -> str:
	return cleanup_page_name(city)


def cache_key(city: str) -> str:
	return f"{CACHE_PREFIX}{city_slug(city)}"


@cache
def joan_font(size: int) -> ImageFont.FreeTypeFont:
	path = frappe.get_app_path("buzz", "public", "fonts", "Joan-Regular.ttf")
	return ImageFont.truetype(path, size)


@cache
def joan_missing_glyph() -> bytes:
	return bytes(joan_font(CITY_FONT_MAX_SIZE).getmask(MISSING_GLYPH))


def is_drawable_in_joan(text: str) -> bool:
	typeface = joan_font(CITY_FONT_MAX_SIZE)
	missing = joan_missing_glyph()
	return all(bytes(typeface.getmask(character)) != missing for character in text if not character.isspace())


def fitted_city_font(city: str) -> ImageFont.FreeTypeFont:
	base = joan_font(CITY_FONT_MAX_SIZE)
	max_width = WIDTH - CITY_TEXT_MARGIN
	size = CITY_FONT_MAX_SIZE
	typeface = base
	while size > CITY_FONT_MIN_SIZE and typeface.getlength(city) > max_width:
		size -= CITY_FONT_STEP
		typeface = base.font_variant(size=size)
	return typeface


def project_to_tile_pixels(longitude: float, latitude: float, zoom: int) -> tuple[float, float, int]:
	clamped_latitude = max(-MAX_MERCATOR_LATITUDE, min(MAX_MERCATOR_LATITUDE, latitude))
	tile_count = 2**zoom
	tile_x = (longitude + 180.0) / 360.0 * tile_count
	radians_latitude = math.radians(clamped_latitude)
	tile_y = (1.0 - math.asinh(math.tan(radians_latitude)) / math.pi) / 2.0 * tile_count
	return tile_x * TILE_SIZE, tile_y * TILE_SIZE, tile_count


def fetch_tile(
	session: requests.Session, zoom: int, tile_x: int, tile_y: int, tile_count: int
) -> Image.Image | None:
	url = MAP_TILE_URL.format(zoom=zoom, tile_x=tile_x % tile_count, tile_y=tile_y)
	try:
		response = session.get(url, timeout=MAP_REQUEST_TIMEOUT)
		response.raise_for_status()
		if len(response.content) > MAX_TILE_BYTES:
			return None
		return Image.open(io.BytesIO(response.content)).convert("RGB")
	except (requests.RequestException, OSError, Image.DecompressionBombError):
		return None


def fetch_map_backdrop(center: list[float] | None) -> Image.Image | None:
	if not center or frappe.in_test:
		return None
	center_x, center_y, tile_count = project_to_tile_pixels(center[0], center[1], MAP_ZOOM)
	x_start = math.floor((center_x - WIDTH / 2) / TILE_SIZE)
	x_end = math.floor((center_x + WIDTH / 2 - 1) / TILE_SIZE)
	y_start = max(0, math.floor((center_y - HEIGHT / 2) / TILE_SIZE))
	y_end = min(tile_count - 1, math.floor((center_y + HEIGHT / 2 - 1) / TILE_SIZE))
	coordinates = [
		(tile_x, tile_y) for tile_y in range(y_start, y_end + 1) for tile_x in range(x_start, x_end + 1)
	]
	if not coordinates:
		return None

	canvas = Image.new(
		"RGB", ((x_end - x_start + 1) * TILE_SIZE, (y_end - y_start + 1) * TILE_SIZE), FALLBACK_BACKGROUND
	)
	fetched = paste_tiles(canvas, coordinates, x_start, y_start, tile_count)
	if fetched * 2 < len(coordinates):
		return None

	crop_left = round(center_x - WIDTH / 2) - x_start * TILE_SIZE
	crop_top = round(center_y - HEIGHT / 2) - y_start * TILE_SIZE
	cropped = canvas.crop((crop_left, crop_top, crop_left + WIDTH, crop_top + HEIGHT)).convert("L")
	toned = Image.blend(Image.new("L", cropped.size, 255), cropped, MAP_TONE_WEIGHT)
	return toned.convert("RGB")


def paste_tiles(
	canvas: Image.Image, coordinates: list[tuple[int, int]], x_start: int, y_start: int, tile_count: int
) -> int:
	session = requests.Session()
	session.headers.update({"User-Agent": MAP_USER_AGENT})
	fetched = 0

	def load(coordinate: tuple[int, int]):
		tile_x, tile_y = coordinate
		return coordinate, fetch_tile(session, MAP_ZOOM, tile_x, tile_y, tile_count)

	with session, ThreadPoolExecutor(max_workers=MAP_WORKERS) as executor:
		for (tile_x, tile_y), tile_image in executor.map(load, coordinates):
			if tile_image is not None:
				canvas.paste(tile_image, ((tile_x - x_start) * TILE_SIZE, (tile_y - y_start) * TILE_SIZE))
				fetched += 1
	return fetched


def vignette_alpha(distance: float) -> int:
	falloff = max(0.0, 1.0 - distance)
	return round(VIGNETTE_MAX_ALPHA * falloff * falloff * (3.0 - 2.0 * falloff))


def apply_center_vignette(image: Image.Image) -> Image.Image:
	size = (2 * VIGNETTE_RADIUS_X, 2 * VIGNETTE_RADIUS_Y)
	gradient = Image.radial_gradient("L").resize(size, Image.BILINEAR)
	alpha = gradient.point([vignette_alpha(level / 255) for level in range(256)])
	mask = Image.new("L", (WIDTH, HEIGHT))
	mask.paste(alpha, ((WIDTH - size[0]) // 2, (HEIGHT - size[1]) // 2))
	return Image.composite(Image.new("RGB", (WIDTH, HEIGHT), "#ffffff"), image.convert("RGB"), mask)


class CityOgImage(OgImage):
	"""Share image for a city page, keyed by city name and rounded venue median coordinates."""

	render_version = RENDER_VERSION

	def __init__(self, city: str):
		from buzz.events.doctype.event_venue.city_page import CityPage

		self.city = city
		self.slug = city_slug(city)
		self.center = CityPage(city).center()
		with site_language():
			self.label = _("EVENTS IN").upper()
			self.attribution = "© OpenStreetMap"

	def hash_parts(self) -> list:
		rounded_center = [round(self.center[0], 3), round(self.center[1], 3)] if self.center else None
		return [self.city, rounded_center]

	def file_name(self, map_missing: bool = False) -> str:
		suffix = "-nomap" if map_missing else ""
		return f"og-city-{self.slug}-{self.input_hash()}{suffix}.png"

	def can_render(self) -> bool:
		return bool(self.city and self.slug and is_drawable_in_joan(self.city))

	def render(self) -> bytes:
		return self.render_with_status()[0]

	def render_with_status(self) -> tuple[bytes, bool]:
		backdrop = fetch_map_backdrop(self.center)
		has_map = backdrop is not None
		canvas = (
			backdrop
			if has_map
			else rings_banner(self.city, (WIDTH, HEIGHT), FALLBACK_RING, FALLBACK_BACKGROUND)
		)
		image = apply_center_vignette(canvas)
		self.draw_overlay(image, has_map)
		return png_bytes(image), has_map

	def draw_overlay(self, image: Image.Image, has_map: bool):
		draw = ImageDraw.Draw(image)
		label = OgText(self.label, font("SemiBold", LABEL_FONT_SIZE), LABEL_LETTER_SPACING)
		label.draw(image, ((WIDTH - label.width()) / 2, 228), INK_MUTED)
		draw.text((WIDTH // 2, 330), self.city, font=fitted_city_font(self.city), fill=INK_TITLE, anchor="mm")
		wordmark = recoloured_wordmark(INK_TITLE)
		image.paste(wordmark, (WIDTH // 2 - WORDMARK_SIZE[0] // 2, 435), wordmark)
		if has_map:
			draw.text(
				(WIDTH - 24, HEIGHT - 20),
				self.attribution,
				font=font("Medium", ATTRIBUTION_FONT_SIZE),
				fill=INK_MUTED,
				anchor="rb",
			)

	def save(self) -> str:
		content, has_map = self.render_with_status()
		previous = existing_city_files(self.slug)
		file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": self.file_name(map_missing=bool(self.center) and not has_map),
				"is_private": 0,
				"content": content,
			}
		).insert(ignore_permissions=True)
		delete_files(previous)
		frappe.cache.set_value(cache_key(self.city), file.file_url)
		return file.file_url


def city_files(slug: str, **filters) -> list[dict]:
	exact_name = re.compile(rf"^og-city-{re.escape(slug)}-[0-9a-f]{{12}}(?:-nomap)?\.png$")
	rows = frappe.get_all(
		"File",
		filters={
			"file_name": ["like", f"og-city-{slug}-%.png"],
			"attached_to_doctype": ["is", "not set"],
			**filters,
		},
		fields=["name", "file_name", "file_url"],
		order_by="creation desc",
	)
	return [row for row in rows if exact_name.match(row.file_name)]


def existing_city_files(slug: str) -> list[str]:
	return [row.name for row in city_files(slug)]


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

	rows = city_files(city_slug(city), is_private=0)
	file_url = rows[0].file_url if rows and file_exists_on_disk(rows[0].file_url) else ""
	frappe.cache.set_value(key, file_url, expires_in_sec=None if file_url else MISS_CACHE_SECONDS)
	return file_url or None


def city_og_image_meta(city: str) -> dict:
	if file_url := get_city_og_url(city):
		return {
			"image": get_url(file_url),
			"image_size": (WIDTH, HEIGHT),
			"card": "summary_large_image",
		}
	return static_og_image("city", "buzz")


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
