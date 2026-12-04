"""Share tags for Buzz's pages: the page's own, with any Website Route Meta for its public path laid
over them, tag by tag. A page without an image of its own shares the Buzz image."""

import frappe
from frappe.utils import get_url

IMAGE_FOLDER = "/assets/buzz/images/og"
IMAGE_SIZE = (1200, 630)
# Tags that fit the page's own image, and go when another image replaces it
IMAGE_DETAILS = ("og:image", "twitter:image", "twitter:card")


def static_image(name: str) -> str:
	"""A fixed page's share image, from buzz/public/images/og."""
	return get_url(f"{IMAGE_FOLDER}/{name}.png")


def page_meta_tags(tags: dict) -> list[dict]:
	"""Jinja: the tags to print for the page being served."""
	request = getattr(frappe.local, "request", None)
	return PageMeta(request.path if request else "", tags).as_list()


class PageMeta:
	def __init__(self, path: str, tags: dict):
		self.route = path.strip("/")
		self.tags = {key: str(value) for key, value in tags.items() if value}

	def overrides(self) -> dict[str, str]:
		if not self.route or not frappe.db.exists("Website Route Meta", self.route):
			return {}
		record = frappe.get_cached_doc("Website Route Meta", self.route)
		return {row.key: absolute(row.key, row.value) for row in record.meta_tags if row.key and row.value}

	def merged(self) -> dict[str, str]:
		overrides, tags = self.overrides(), self.tags
		if "og:image" in overrides or "og:image" not in tags:
			# The page's image details and card fit an image that the record or the default replaces
			tags = {key: value for key, value in tags.items() if not key.startswith(IMAGE_DETAILS)}
			tags |= {} if "og:image" in overrides else default_image()
			tags["twitter:card"] = "summary_large_image"
		return tags | overrides

	def as_list(self) -> list[dict]:
		return [
			{"attribute": "property" if key.startswith("og:") else "name", "key": key, "content": value}
			for key, value in self.merged().items()
		]


def default_image() -> dict[str, str]:
	return {
		"og:image": static_image("buzz"),
		"og:image:width": str(IMAGE_SIZE[0]),
		"og:image:height": str(IMAGE_SIZE[1]),
	}


def absolute(key: str, value: str) -> str:
	"""An uploaded file's path, as an address a link preview can fetch."""
	return get_url(value) if value.startswith("/") and key.endswith(("image", "url")) else value
