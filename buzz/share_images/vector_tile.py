"""Reads Mapbox Vector Tiles (protobuf), enough to draw OpenFreeMap's layers with Pillow."""

from dataclasses import dataclass, field

MOVE_TO, LINE_TO, CLOSE_PATH = 1, 2, 7
VARINT, FIXED64, LENGTH, FIXED32 = 0, 1, 2, 5
POLYGON = 3


@dataclass
class Feature:
	kind: int
	tags: dict
	# Each part is a ring or a line, in tile units from 0 to the layer's extent
	parts: list[list[tuple[int, int]]] = field(default_factory=list)


@dataclass
class Layer:
	name: str
	extent: int
	features: list[Feature]


class Reader:
	"""Walks protobuf fields as (number, wire type, value) triples."""

	def __init__(self, data: bytes):
		self.data, self.position = data, 0

	def varint(self) -> int:
		result = shift = 0
		while True:
			byte = self.data[self.position]
			self.position += 1
			result |= (byte & 0x7F) << shift
			if byte < 0x80:
				return result
			shift += 7

	def fields(self):
		while self.position < len(self.data):
			key = self.varint()
			number, wire = key >> 3, key & 7
			yield number, wire, self.value(wire)

	def value(self, wire: int):
		if wire == VARINT:
			return self.varint()
		size = {FIXED64: 8, FIXED32: 4}.get(wire) or self.varint()
		start = self.position
		self.position += size
		return self.data[start : self.position]


def packed(data: bytes) -> list[int]:
	reader, values = Reader(data), []
	while reader.position < len(data):
		values.append(reader.varint())
	return values


def zigzag(value: int) -> int:
	return (value >> 1) ^ -(value & 1)


def decode_value(data: bytes):
	for number, _wire, value in Reader(data).fields():
		return value.decode() if number == 1 else value
	return None


def decode_geometry(commands: list[int]) -> list[list[tuple[int, int]]]:
	parts, x, y, index = [], 0, 0, 0
	while index < len(commands):
		command, count = commands[index] & 7, commands[index] >> 3
		index += 1
		if command == CLOSE_PATH:
			parts[-1].append(parts[-1][0])
			continue
		for _ in range(count):
			x += zigzag(commands[index])
			y += zigzag(commands[index + 1])
			index += 2
			if command == MOVE_TO:
				parts.append([])
			parts[-1].append((x, y))
	return parts


def decode_layer(data: bytes) -> Layer:
	name, extent, keys, values, raw_features = "", 4096, [], [], []
	for number, _wire, value in Reader(data).fields():
		if number == 1:
			name = value.decode()
		elif number == 2:
			raw_features.append(value)
		elif number == 3:
			keys.append(value.decode())
		elif number == 4:
			values.append(decode_value(value))
		elif number == 5:
			extent = value
	return Layer(name, extent, [decode_feature(raw, keys, values) for raw in raw_features])


def decode_feature(data: bytes, keys: list[str], values: list) -> Feature:
	feature = Feature(kind=0, tags={})
	for number, _wire, value in Reader(data).fields():
		if number == 2:
			pairs = packed(value)
			feature.tags = {keys[pairs[i]]: values[pairs[i + 1]] for i in range(0, len(pairs), 2)}
		elif number == 3:
			feature.kind = value
		elif number == 4:
			feature.parts = decode_geometry(packed(value))
	return feature


def decode_tile(data: bytes) -> dict[str, Layer]:
	layers = [decode_layer(value) for number, _wire, value in Reader(data).fields() if number == 3]
	return {layer.name: layer for layer in layers}
