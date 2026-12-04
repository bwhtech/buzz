"""Share images shipped with the app, for pages without a generated or uploaded one."""

import os

import frappe
from frappe.utils import get_url

OG_ASSETS_URL_PREFIX = "/assets/buzz/images/og"
STATIC_OG_SIZE = (1200, 630)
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


def static_og_image(*keys: str, alt: str | None = None) -> dict:
	"""Meta for the first key with a PNG on disk, empty when none has one."""
	for key in (clean_key(candidate) for candidate in keys):
		if resolve_static_path(key):
			meta = {
				"image": get_url(f"{OG_ASSETS_URL_PREFIX}/{key}.png"),
				"image_size": STATIC_OG_SIZE,
				"card": "summary_large_image",
			}
			return meta | {"image_alt": alt} if alt else meta
	return {}


def clean_key(key: str) -> str:
	return key.strip().strip("/")


def og_images_root() -> str:
	return os.path.realpath(frappe.get_app_path("buzz", "public", "images", "og"))


def resolve_static_path(key: str) -> str | None:
	if not key or ".." in key:
		return None
	root = og_images_root()
	candidate = os.path.realpath(os.path.join(root, f"{key}.png"))
	inside_root = os.path.commonpath((root, candidate)) == root
	return candidate if inside_root and os.path.isfile(candidate) else None
