from typing import Any

import frappe
from frappe.website.doctype.website_route_meta.website_route_meta import WebsiteRouteMeta
from frappe_factory_bot.frappe_factory_bot.base_factory import BaseFactory


class WebsiteRouteMetaFactory(BaseFactory[WebsiteRouteMeta]):
	doctype = "Website Route Meta"

	@property
	def default_attributes(self) -> dict[str, Any]:
		# Prompt-autonamed by route, so the name must be unique per call.
		return {
			"name": f"test-route-{frappe.generate_hash(length=8)}",
			"meta_tags": [{"key": "description", "value": "Default test description"}],
		}
