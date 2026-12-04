from typing import Any

import frappe
from frappe.website.doctype.website_route_meta.website_route_meta import WebsiteRouteMeta
from frappe_factory_bot.frappe_factory_bot.base_factory import BaseFactory


class WebsiteRouteMetaFactory(BaseFactory[WebsiteRouteMeta]):
	doctype = "Website Route Meta"

	@property
	def default_attributes(self) -> dict[str, Any]:
		# Named after the route it covers, and rows outlive a run, so a hash keeps each one unique.
		return {"name": f"test-route-{frappe.generate_hash(length=8)}"}
