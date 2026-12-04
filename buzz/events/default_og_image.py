"""Share images shipped with the app, for pages without a generated or uploaded one."""

import os
from functools import lru_cache

import frappe
from frappe.utils import get_url
from PIL import Image

OG_ASSETS_URL_PREFIX = "/assets/buzz/images/og"
STATIC_OG_SLOTS = {
	"discover": "Discover page",
	"events": "All events page",
	"communities": "Community directory",
	"community": "Communities landing page",
	"event": "Event without an image",
	"schedule": "Event schedule without an image",
	"community-page": "Community page without an image",
	"profile": "User profile without an image",
	"topic": "Topic page without its own image",
	"city": "City page without an image",
	"topics/ai": "AI topic",
	"topics/art-and-culture": "Art and Culture topic",
	"topics/community-events": "Community Events topic",
	"topics/design": "Design topic",
	"topics/education": "Education topic",
	"topics/open-source": "Open Source topic",
	"topics/startups": "Startups topic",
	"topics/tech": "Tech topic",
	"buzz": "Default Buzz share image",
}


def static_og_image(*keys: str) -> dict:
	"""Meta for the first key with a PNG on disk, empty when none has one."""
	for key in (clean_key(candidate) for candidate in keys):
		if path := resolve_static_path(key):
			return {
				"image": get_url(f"{OG_ASSETS_URL_PREFIX}/{key}.png"),
				"image_size": read_image_size(path, os.stat(path).st_mtime_ns),
				"card": "summary_large_image",
			}
	return {}


def clean_key(key: str) -> str:
	return key.strip().strip("/")


def og_images_root() -> str:
	return os.path.realpath(frappe.get_app_path("buzz", "public", "images", "og"))


def resolve_static_path(key: str) -> str | None:
	key = clean_key(key)
	if not key or ".." in key:
		return None
	root = og_images_root()
	candidate = os.path.realpath(os.path.join(root, f"{key}.png"))
	inside_root = os.path.commonpath((root, candidate)) == root
	return candidate if inside_root and os.path.isfile(candidate) else None


@lru_cache(maxsize=64)
def read_image_size(path: str, mtime_ns: int) -> tuple[int, int] | None:
	"""`mtime_ns` is part of the cache key, so a replaced file is read again."""
	try:
		with Image.open(path) as image:
			return image.size
	except (OSError, Image.DecompressionBombError):
		return None
