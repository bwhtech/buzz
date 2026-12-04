from unittest import TestCase

from buzz.share_images.vector_tile import decode_geometry, decode_tile


def varint(value: int) -> bytes:
	output = bytearray()
	while value >= 0x80:
		output.append(value & 0x7F | 0x80)
		value >>= 7
	output.append(value)
	return bytes(output)


def field(number: int, payload: bytes | int) -> bytes:
	if isinstance(payload, int):
		return varint(number << 3) + varint(payload)
	return varint(number << 3 | 2) + varint(len(payload)) + payload


def packed(values: list[int]) -> bytes:
	return b"".join(varint(value) for value in values)


class TestVectorTile(TestCase):
	# The examples from the Mapbox Vector Tile specification, section 4.3.5
	def test_reads_a_line(self):
		self.assertEqual(decode_geometry([9, 4, 4, 18, 0, 16, 16, 0]), [[(2, 2), (2, 10), (10, 10)]])

	def test_reads_a_closed_ring(self):
		ring = decode_geometry([9, 6, 12, 18, 10, 12, 24, 44, 15])
		self.assertEqual(ring, [[(3, 6), (8, 12), (20, 34), (3, 6)]])

	def test_reads_layers_with_their_features_and_tags(self):
		value = field(1, b"river")
		feature = field(2, packed([0, 0])) + field(3, 2) + field(4, packed([9, 4, 4, 10, 0, 16]))
		layer = (
			field(1, b"waterway") + field(2, feature) + field(3, b"class") + field(4, value) + field(5, 4096)
		)
		tile = decode_tile(field(3, layer))
		waterway = tile["waterway"]
		self.assertEqual(waterway.extent, 4096)
		self.assertEqual(waterway.features[0].tags, {"class": "river"})
		self.assertEqual(waterway.features[0].parts, [[(2, 2), (2, 10)]])
