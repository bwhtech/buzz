"""The city page's map, drawn on the server from OpenFreeMap's vector tiles in the page's greys."""

import math
from functools import cache

import requests
from PIL import Image, ImageDraw

from buzz.events.og_text import font
from buzz.share_images.vector_tile import POLYGON, decode_tile

TILE_JSON = "https://tiles.openfreemap.org/planet"
# MapLibre draws 512px tiles; the page's style reads tiles of this zoom best at the card's zoom
TILE_SIZE, TILE_ZOOM = 512, 13
TIMEOUT = 20
# Positron after the page's grayscale and 70% opacity over white
GREYS = {
	"background": 247,
	"park": 243,
	"water": 229,
	"building": 241,
	"casing": 236,
	"road": 255,
	"rail": 226,
	"label": 160,
}
ROAD_WIDTHS = {
	"motorway": 3.2,
	"trunk": 2.8,
	"primary": 2.6,
	"secondary": 2.2,
	"tertiary": 1.8,
	"minor": 1.2,
	"service": 0.7,
}
PARKS = {"park", "grass", "wood", "cemetery", "pitch", "garden", "recreation_ground"}
LABELLED_PLACES = {"suburb", "quarter", "neighbourhood"}


def mercator(latitude: float, longitude: float) -> tuple[float, float]:
	"""Web Mercator in world units from 0 to 1."""
	sine = math.sin(math.radians(latitude))
	return (longitude + 180) / 360, 0.5 - math.log((1 + sine) / (1 - sine)) / (4 * math.pi)


@cache
def tile_url_template() -> str:
	response = requests.get(TILE_JSON, timeout=TIMEOUT)
	response.raise_for_status()
	return response.json()["tiles"][0]


def fetch_tile(x: int, y: int) -> dict:
	url = tile_url_template().format(z=TILE_ZOOM, x=x, y=y)
	response = requests.get(url, timeout=TIMEOUT)
	response.raise_for_status()
	return decode_tile(response.content)


class CityMap:
	"""A view of the map at a MapLibre zoom, `size` pixels at `scale` pixels per CSS pixel."""

	def __init__(
		self,
		centre: tuple[float, float],
		zoom: float,
		size: tuple[int, int],
		scale: int = 1,
		quiet_radii: tuple[float, float] = (0, 0),
	):
		self.size = size
		# Labels stay out of an ellipse this wide and tall about the middle, where text goes over the map
		self.quiet_radii = quiet_radii
		self.world = TILE_SIZE * 2**zoom * scale
		centre_x, centre_y = mercator(*centre)
		self.left = centre_x * self.world - size[0] / 2
		self.top = centre_y * self.world - size[1] / 2
		self.line_scale = scale

	def tiles(self) -> list[tuple[int, int]]:
		count = 2**TILE_ZOOM
		first_x, last_x = (int((edge / self.world) * count) for edge in (self.left, self.left + self.size[0]))
		first_y, last_y = (int((edge / self.world) * count) for edge in (self.top, self.top + self.size[1]))
		return [(x, y) for x in range(first_x, last_x + 1) for y in range(first_y, last_y + 1)]

	def render(self, fetch=fetch_tile) -> Image.Image:
		image = Image.new("L", self.size, GREYS["background"])
		tiles = [(x, y, fetch(x, y)) for x, y in self.tiles()]
		painter = TilePainter(self, ImageDraw.Draw(image))
		for step in (painter.areas, painter.roads, painter.labels):
			for x, y, layers in tiles:
				step(x, y, layers)
		return image.convert("RGB")


class TilePainter:
	def __init__(self, view: CityMap, draw: ImageDraw.ImageDraw):
		self.view, self.draw, self.greys = view, draw, GREYS
		self.label_boxes: list[tuple[float, float, float, float]] = []

	def project(self, x: int, y: int, extent: int, point: tuple[int, int]) -> tuple[float, float]:
		tile = self.view.world / 2**TILE_ZOOM
		return (
			(x + point[0] / extent) * tile - self.view.left,
			(y + point[1] / extent) * tile - self.view.top,
		)

	def shapes(self, x: int, y: int, layers: dict, name: str, keep=lambda feature: True):
		layer = layers.get(name)
		for feature in layer.features if layer else []:
			if keep(feature):
				yield feature, [[self.project(x, y, layer.extent, p) for p in part] for part in feature.parts]

	def areas(self, x: int, y: int, layers: dict):
		park = lambda feature: feature.tags.get("class") in PARKS  # noqa: E731
		for name, keep, grey in (
			("landcover", park, "park"),
			("landuse", park, "park"),
			("water", lambda feature: feature.kind == POLYGON, "water"),
			("building", lambda feature: True, "building"),
		):
			for _feature, parts in self.shapes(x, y, layers, name, keep):
				for ring in parts:
					if len(ring) > 2:
						self.draw.polygon(ring, fill=self.greys[grey])
		for _feature, parts in self.shapes(x, y, layers, "waterway"):
			for line in parts:
				self.draw.line(line, fill=self.greys["water"], width=round(2 * self.view.line_scale))

	def roads(self, x: int, y: int, layers: dict):
		roads = list(self.shapes(x, y, layers, "transportation"))
		for feature, parts in roads:
			if feature.tags.get("class") in ("rail", "transit"):
				for line in parts:
					self.draw.line(line, fill=self.greys["rail"], width=self.view.line_scale)
		for casing, grey in ((1.6, "casing"), (1.0, "road")):
			for feature, parts in roads:
				width = ROAD_WIDTHS.get(feature.tags.get("class"))
				if width:
					for line in parts:
						pixels = max(1, round(width * casing * self.view.line_scale))
						self.draw.line(line, fill=self.greys[grey], width=pixels, joint="curve")

	def labels(self, x: int, y: int, layers: dict):
		typeface = font("Medium", round(11 * self.view.line_scale))
		labelled = lambda feature: feature.tags.get("class") in LABELLED_PLACES  # noqa: E731
		for feature, parts in self.shapes(x, y, layers, "place", labelled):
			name = feature.tags.get("name:latin") or feature.tags.get("name")
			if name and parts and parts[0]:
				self.place_label(name.upper(), parts[0][0], typeface)

	def is_quiet(self, point: tuple[float, float]) -> bool:
		(rx, ry), (width, height) = self.view.quiet_radii, self.view.size
		if not rx or not ry:
			return False
		return ((point[0] - width / 2) / rx) ** 2 + ((point[1] - height / 2) / ry) ** 2 < 1

	def place_label(self, text: str, point: tuple[float, float], typeface):
		if self.is_quiet(point):
			return
		box = self.draw.textbbox(point, text, font=typeface, anchor="mm")
		margin = 12 * self.view.line_scale
		padded = (box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin)
		inside = (
			padded[0] > 0
			and padded[1] > 0
			and padded[2] < self.view.size[0]
			and padded[3] < self.view.size[1]
		)
		if not inside or any(overlaps(padded, taken) for taken in self.label_boxes):
			return
		self.label_boxes.append(padded)
		self.draw.text(point, text, font=typeface, fill=self.greys["label"], anchor="mm")


def overlaps(a: tuple, b: tuple) -> bool:
	return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
