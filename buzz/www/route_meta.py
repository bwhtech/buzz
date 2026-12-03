"""Applies `Website Route Meta` records on top of the default meta tags of Buzz public pages."""

from urllib.parse import quote, urlparse

import frappe
from frappe.utils import get_url

CACHE_KEY = "buzz:website_route_meta"
IMAGE_META_KEYS = frozenset({"og:image", "og:image:url", "og:image:secure_url", "twitter:image"})
IMAGE_COMPANION_KEYS = ("og:image:width", "og:image:height", "og:image:alt")
URL_SAFE_CHARACTERS = ":/?#[]@!$&'()*+,;=%~"


def apply_route_meta(context) -> None:
	if context.get("body_class") != "event-page" or not context.get("meta"):
		return

	route = current_route(context)
	overrides = route_meta_for(route) if route else []
	context.page_meta_tags = merge_meta_tags(default_meta_tags(context), overrides)
	context.route_meta_override_keys = {key for key, _value in clean_meta_tags(overrides)}


def current_route(context: dict) -> str:
	path = (getattr(frappe.local, "path", None) or "").strip("/")
	url = (context.get("meta") or {}).get("url") or ""
	return path or urlparse(url).path.strip("/")


def route_meta_for(route: str) -> list[tuple[str, str]]:
	return all_route_meta().get(route.strip("/"), [])


def all_route_meta() -> dict[str, list[tuple[str, str]]]:
	cached = frappe.cache.get_value(CACHE_KEY)
	if cached is not None:
		return cached

	grouped = {}
	for row in query_meta_tag_rows():
		grouped.setdefault(row.parent.strip("/"), []).append((row.key, row.value))
	frappe.cache.set_value(CACHE_KEY, grouped)
	return grouped


def query_meta_tag_rows() -> list:
	return frappe.get_all(
		"Website Meta Tag",
		filters={"parenttype": "Website Route Meta"},
		fields=["parent", "key", "value"],
		order_by="parent asc, idx asc",
	)


def clear_route_meta_cache(*_args, **_kwargs) -> None:
	frappe.cache.delete_value(CACHE_KEY)
	frappe.db.after_commit.add(lambda: frappe.cache.delete_value(CACHE_KEY))


def default_meta_tags(context: dict) -> dict[str, str | None]:
	meta = context.get("meta") or {}
	return {
		"description": meta.get("description"),
		"og:type": meta.get("type") or "website",
		"og:site_name": (context.get("brand") or {}).get("name"),
		"og:title": meta.get("title") or context.get("title"),
		"og:description": meta.get("description"),
		"og:url": meta.get("url"),
		**default_image_tags(meta),
	}


def default_image_tags(meta: dict) -> dict[str, str | None]:
	image = meta.get("image")
	size = meta.get("image_size") if image else None
	return {
		"og:image": image,
		"og:image:width": str(size[0]) if size else None,
		"og:image:height": str(size[1]) if size else None,
		"og:image:alt": meta.get("image_alt") if image else None,
		"twitter:card": meta.get("card") or ("summary_large_image" if image else "summary"),
	}


def merge_meta_tags(
	defaults: dict[str, str | None], overrides: list[tuple[str, str]]
) -> list[tuple[str, str]]:
	merged = dict(clean_meta_tags(defaults.items()))
	tags = clean_meta_tags(overrides)
	override_keys = {key for key, _value in tags}
	if "og:image" in override_keys:
		drop_image_companions(merged)
	merged.update(tags)
	if override_keys & {"og:image", "twitter:image"} and "twitter:card" not in override_keys:
		merged["twitter:card"] = "summary_large_image"
	return list(merged.items())


def drop_image_companions(tags: dict[str, str]) -> None:
	for key in IMAGE_COMPANION_KEYS:
		tags.pop(key, None)


def clean_meta_tags(tags) -> list[tuple[str, str]]:
	"""Strip keys, clean values and drop tags left without either."""
	stripped = [((key or "").strip(), value) for key, value in tags]
	cleaned = [(key, clean_meta_value(key, value)) for key, value in stripped]
	return [(key, value) for key, value in cleaned if key and value]


def clean_meta_value(key: str, value) -> str:
	if value is None:
		return ""
	cleaned = " ".join(str(value).splitlines()).strip()
	if key in IMAGE_META_KEYS and cleaned.startswith("/"):
		return get_url(quote(cleaned, safe=URL_SAFE_CHARACTERS))
	return cleaned
