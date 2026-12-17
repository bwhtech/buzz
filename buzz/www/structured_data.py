from frappe import _
from frappe.utils import get_url

SCHEMA = "https://schema.org"


def compact(data: dict) -> dict:
	"""Drops empty values, which search engines flag as invalid."""
	return {key: value for key, value in data.items() if value}


def public_url(path: str | None) -> str | None:
	# Crawlers get a 403 on private files
	return get_url(path) if path and not path.startswith("/private/") else None


def breadcrumbs(*crumbs: tuple[str, str]) -> dict:
	items = [
		{"@type": "ListItem", "position": position, "name": name, "item": get_url(url)}
		for position, (name, url) in enumerate(crumbs, 1)
	]
	return {"@context": SCHEMA, "@type": "BreadcrumbList", "itemListElement": items}


def discover_crumb() -> tuple[str, str]:
	return _("Discover"), "/discover"


def item_list(cards: list[dict]) -> dict | None:
	items = [
		{"@type": "ListItem", "position": position, "name": card["title"], "url": get_url(card["url"])}
		for position, card in enumerate((c for c in cards if not c.get("is_external")), 1)
	]
	return {"@type": "ItemList", "itemListElement": items} if items else None


def collection_page(name: str, meta: dict, cards: list[dict]) -> list[dict]:
	"""A listing page of events, with its trail back to Discover."""
	page = compact(
		{
			"@context": SCHEMA,
			"@type": "CollectionPage",
			"name": name,
			"url": meta["url"],
			"description": meta["description"],
			"mainEntity": item_list(cards),
		}
	)
	return [page, breadcrumbs(discover_crumb(), (name, meta["url"]))]


def organization(name: str, url: str, logo: str | None, **extra) -> dict:
	return compact(
		{"@context": SCHEMA, "@type": "Organization", "name": name, "url": url, "logo": logo} | extra
	)


def website(brand: dict) -> list[dict]:
	return [
		{"@context": SCHEMA, "@type": "WebSite", "name": brand["name"], "url": get_url()},
		organization(brand["name"], get_url(), public_url(brand["logo"])),
	]


def faq_page(questions: list[tuple[str, str]]) -> dict:
	items = [
		{"@type": "Question", "name": question, "acceptedAnswer": {"@type": "Answer", "text": answer}}
		for question, answer in questions
	]
	return {"@context": SCHEMA, "@type": "FAQPage", "mainEntity": items}
