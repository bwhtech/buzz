"""Drawing pieces shared by the topic and city share images. Each is drawn at twice the size and
scaled down, so lines, text and icons stay crisp."""

from functools import cache

import frappe
from PIL import Image, ImageFont

from buzz.events.og_image import HEIGHT, WIDTH, png_bytes
from buzz.events.og_text import OgText

SCALE = 2
LARGE_WIDTH, LARGE_HEIGHT, PADDING = WIDTH * SCALE, HEIGHT * SCALE, 64 * SCALE
LIGHT = {"page-bg": "#ffffff", "ink-title": "#111111", "ink-muted": "#6b6b6b"}
WORDMARK = frappe.get_app_path("buzz", "public", "images", "buzz-wordmark-large.png")


@cache
def joan(size: int) -> ImageFont.FreeTypeFont:
	return ImageFont.truetype(frappe.get_app_path("buzz", "public", "fonts", "Joan-Regular.ttf"), size)


def wordmark(colour: str, height: int) -> Image.Image:
	"""The Buzz wordmark in one colour, from a large copy of buzz-logo-no-bg.svg."""
	source = Image.open(WORDMARK)
	size = (round(source.width * height / source.height), height)
	mark = Image.new("RGBA", size, colour)
	mark.putalpha(source.getchannel("A").resize(size, Image.LANCZOS))
	return mark


def blank() -> Image.Image:
	return Image.new("RGB", (LARGE_WIDTH, LARGE_HEIGHT), LIGHT["page-bg"])


def paste_centre(image: Image.Image, overlay: Image.Image, centre: tuple[float, float]):
	position = (round(centre[0] - overlay.width / 2), round(centre[1] - overlay.height / 2))
	image.paste(overlay, position, overlay)


def centred_text(image: Image.Image, line: OgText, middle_y: float, fill: str):
	line.draw(image, (image.width / 2 - line.width() / 2, middle_y), fill)


def finish(image: Image.Image) -> bytes:
	return png_bytes(image.resize((WIDTH, HEIGHT), Image.LANCZOS))
