"""Draws a stroked SVG icon, as Lucide makes them, with Pillow. Shapes become polylines; fills,
transforms and styles are not read."""

import math
import re
import xml.etree.ElementTree as ElementTree
from itertools import pairwise

from PIL import Image, ImageDraw

NUMBER = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
PATH_TOKEN = re.compile(rf"[MmLlHhVvCcSsQqTtAaZz]|{NUMBER.pattern}")
CURVE_STEPS = 16
# Drawn this many times larger, then scaled down, for smooth edges
OVERSAMPLE = 4

Point = tuple[float, float]


def numbers(text: str | None) -> list[float]:
	return [float(value) for value in NUMBER.findall(text or "")]


def ellipse_points(cx: float, cy: float, rx: float, ry: float) -> list[Point]:
	steps = max(24, round(max(rx, ry) * 8))
	return [
		(cx + rx * math.cos(a), cy + ry * math.sin(a))
		for a in (math.tau * i / steps for i in range(steps + 1))
	]


def rounded_rect(x: float, y: float, width: float, height: float, radius: float) -> list[Point]:
	radius = min(radius, width / 2, height / 2)
	corners = [(x + width - radius, y + radius, -90), (x + width - radius, y + height - radius, 0)]
	corners += [(x + radius, y + height - radius, 90), (x + radius, y + radius, 180)]
	points = []
	for cx, cy, start in corners:
		for step in range(7):
			angle = math.radians(start + step * 15)
			points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
	return [*points, points[0]]


class SvgIcon:
	def __init__(self, svg: str):
		self.root = ElementTree.fromstring(svg)
		self.view_box = numbers(self.root.get("viewBox")) or [0, 0, 24, 24]
		self.stroke_width = float(self.root.get("stroke-width") or 2)

	def lines(self) -> list[list[Point]]:
		lines = []
		for element in self.root.iter():
			lines += shape_lines(element.tag.rsplit("}", 1)[-1], element.attrib)
		return [line for line in lines if len(line) > 1]

	def render(self, size: int, colour: str) -> Image.Image:
		large = size * OVERSAMPLE
		image = Image.new("RGBA", (large, large), (0, 0, 0, 0))
		draw = ImageDraw.Draw(image)
		left, top, width, _height = self.view_box
		scale = large / width
		stroke = max(1, round(self.stroke_width * scale))
		for line in self.lines():
			points = [((x - left) * scale, (y - top) * scale) for x, y in line]
			draw.line(points, fill=colour, width=stroke, joint="curve")
			for x, y in (points[0], points[-1]):
				draw.ellipse((x - stroke / 2, y - stroke / 2, x + stroke / 2, y + stroke / 2), fill=colour)
		return image.resize((size, size), Image.LANCZOS)


def shape_lines(tag: str, attributes: dict) -> list[list[Point]]:
	read = lambda name: float(attributes.get(name) or 0)  # noqa: E731
	if tag == "path":
		return PathReader(attributes.get("d", "")).lines()
	if tag == "circle":
		return [ellipse_points(read("cx"), read("cy"), read("r"), read("r"))]
	if tag == "ellipse":
		return [ellipse_points(read("cx"), read("cy"), read("rx"), read("ry"))]
	if tag == "line":
		return [[(read("x1"), read("y1")), (read("x2"), read("y2"))]]
	if tag in ("polyline", "polygon"):
		values = numbers(attributes.get("points"))
		points = list(zip(values[::2], values[1::2], strict=False))
		return [points + points[:1] if tag == "polygon" else points]
	if tag == "rect":
		radius = read("rx") or read("ry")
		return [rounded_rect(read("x"), read("y"), read("width"), read("height"), radius)]
	return []


class PathReader:
	"""Turns a path's `d` into polylines: curves and arcs are sampled into short segments."""

	def __init__(self, d: str):
		self.tokens = PATH_TOKEN.findall(d)
		self.index = 0
		self.lines_out: list[list[Point]] = []
		self.current = self.start = self.control = (0.0, 0.0)

	def lines(self) -> list[list[Point]]:
		command = "M"
		while self.index < len(self.tokens):
			if self.tokens[self.index].isalpha():
				command = self.tokens[self.index]
				self.index += 1
			command = self.step(command)
		return self.lines_out

	def take(self, count: int) -> list[float]:
		values = [float(token) for token in self.tokens[self.index : self.index + count]]
		self.index += count
		return values

	def step(self, command: str) -> str:
		"""Draws one segment and returns the command an implicit repeat would use."""
		relative, kind = command.islower(), command.upper()
		ox, oy = self.current if relative else (0.0, 0.0)
		if kind == "Z":
			self.line_to(self.start)
			self.current = self.start
			return command
		if kind == "M":
			x, y = self.take(2)
			self.current = self.start = (ox + x, oy + y)
			self.lines_out.append([self.current])
			return "l" if relative else "L"
		if kind == "L":
			x, y = self.take(2)
			self.line_to((ox + x, oy + y))
		elif kind == "H":
			self.line_to((ox + self.take(1)[0], self.current[1]))
		elif kind == "V":
			self.line_to((self.current[0], oy + self.take(1)[0]))
		elif kind in "CSQT":
			self.curve(kind, ox, oy)
		elif kind == "A":
			self.arc(*self.take(7), ox, oy)
		if kind not in "CSQT":
			self.control = self.current
		return command

	def line_to(self, point: Point):
		if not self.lines_out:
			self.lines_out.append([self.current])
		self.lines_out[-1].append(point)
		self.current = point

	def curve(self, kind: str, ox: float, oy: float):
		reflected = (2 * self.current[0] - self.control[0], 2 * self.current[1] - self.control[1])
		count = {"C": 6, "S": 4, "Q": 4, "T": 2}[kind]
		values = self.take(count)
		points = [(ox + values[i], oy + values[i + 1]) for i in range(0, count, 2)]
		if kind in "ST":
			points.insert(0, reflected)
		start, *controls, end = [self.current, *points]
		for step in range(1, CURVE_STEPS + 1):
			self.line_to(bezier([start, *controls, end], step / CURVE_STEPS))
		self.control = controls[-1]
		self.current = end

	def arc(self, rx, ry, rotation, large, sweep, x, y, ox, oy):
		end = (ox + x, oy + y)
		for point in arc_points(self.current, end, abs(rx), abs(ry), rotation, bool(large), bool(sweep)):
			self.line_to(point)


def bezier(points: list[Point], t: float) -> Point:
	while len(points) > 1:
		points = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1]) for a, b in pairwise(points)]
	return points[0]


def arc_points(start: Point, end: Point, rx: float, ry: float, rotation: float, large: bool, sweep: bool):
	"""SVG's endpoint arc, through its centre form (SVG 1.1, appendix F.6.5)."""
	if not rx or not ry or start == end:
		return [end]
	phi = math.radians(rotation)
	cos, sin = math.cos(phi), math.sin(phi)
	dx, dy = (start[0] - end[0]) / 2, (start[1] - end[1]) / 2
	x1, y1 = cos * dx + sin * dy, -sin * dx + cos * dy
	grow = x1**2 / rx**2 + y1**2 / ry**2
	if grow > 1:
		rx, ry = rx * math.sqrt(grow), ry * math.sqrt(grow)
	numerator = max(0.0, rx**2 * ry**2 - rx**2 * y1**2 - ry**2 * x1**2)
	factor = math.sqrt(numerator / (rx**2 * y1**2 + ry**2 * x1**2)) * (-1 if large == sweep else 1)
	cx1, cy1 = factor * rx * y1 / ry, -factor * ry * x1 / rx
	cx = cos * cx1 - sin * cy1 + (start[0] + end[0]) / 2
	cy = sin * cx1 + cos * cy1 + (start[1] + end[1]) / 2
	first = math.atan2((y1 - cy1) / ry, (x1 - cx1) / rx)
	delta = math.atan2((-y1 - cy1) / ry, (-x1 - cx1) / rx) - first
	if sweep and delta < 0:
		delta += math.tau
	elif not sweep and delta > 0:
		delta -= math.tau
	steps = max(4, round(abs(delta) / math.tau * 48))
	points = []
	for step in range(1, steps + 1):
		angle = first + delta * step / steps
		px, py = rx * math.cos(angle), ry * math.sin(angle)
		points.append((cos * px - sin * py + cx, sin * px + cos * py + cy))
	return points
