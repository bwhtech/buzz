import frappe
from frappe.utils import get_url

from buzz.api.discovery.services import public_cities
from buzz.playground import listing_filters
from buzz.www.events import enabled_topics
from buzz.www.site_header import SiteHeader

base_template_path = "www/llms.txt"
no_cache = 1
CITIES_CACHE_KEY = "buzz:llms:cities"


def cached_cities() -> list[dict]:
	if frappe.in_test or listing_filters():
		return public_cities()
	cities = frappe.cache.get_value(CITIES_CACHE_KEY)
	if cities is None:
		cities = public_cities()
		frappe.cache.set_value(CITIES_CACHE_KEY, cities, expires_in_sec=120)
	return cities


def get_context(context):
	context.update(
		brand_name=SiteHeader().brand()["name"],
		site_url=get_url(),
		cities=cached_cities(),
		topics=[topic for topic in enabled_topics() if topic.is_published and topic.route],
		mcp_enabled=bool(frappe.get_system_settings("enable_mcp")),
	)
