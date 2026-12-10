from frappe.utils import get_url
from frappe.www.robots import get_context as configured_robots_txt

base_template_path = "www/robots.txt"
DISALLOWED_PATHS = ("/b/manage/", "/b/login", "/b/booking-success/", "/api/")


def get_context(context):
	"""The site's own robots.txt when Website Settings or site config sets one, else Buzz's default."""
	return {"robots_txt": configured_robots_txt(context)["robots_txt"] or default_robots_txt()}


def default_robots_txt() -> str:
	lines = [
		"User-agent: *",
		*(f"Disallow: {path}" for path in DISALLOWED_PATHS),
		"",
		f"Sitemap: {get_url('/sitemap.xml')}",
		f"Sitemap: {get_url('/events-sitemap.xml')}",
	]
	return "\n".join(lines) + "\n"
