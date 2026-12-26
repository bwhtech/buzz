import frappe

from buzz.www.site_header import apply_site_context

no_cache = 1
sitemap = 0


def get_context(context):
	"""Shown only by buzz.mcp.connect.authorize, which sets everything the page needs."""
	screen = frappe.local.response.get("context") or {}
	if "allow_url" not in screen:
		raise frappe.PageDoesNotExistError
	apply_site_context(context)
	# The address holds the sign-in request, so the site's analytics and custom scripts stay off this page.
	context.update(
		web_include_js=[], head_html="", head_include="", body_include="", needs_frappe_website_assets=False
	)
	context.update(screen)
