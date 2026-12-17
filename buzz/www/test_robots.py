from frappe.tests import IntegrationTestCase
from frappe.utils import get_url
from frappe.website.serve import get_response


class TestRobots(IntegrationTestCase):
	def body(self) -> str:
		return get_response("robots.txt").get_data(as_text=True)

	def test_default_blocks_private_paths_and_names_sitemaps(self):
		with self.change_settings("Website Settings", robots_txt=""):
			body = self.body()
		self.assertIn("User-agent: *\n", body)
		for path in ("/b/manage/", "/b/login", "/b/booking-success/", "/api/"):
			self.assertIn(f"Disallow: {path}\n", body)
		self.assertNotIn("/*?q=", body)
		self.assertIn(f"Sitemap: {get_url('/sitemap.xml')}", body)
		self.assertIn(f"Sitemap: {get_url('/events-sitemap.xml')}", body)

	def test_website_settings_wins(self):
		with self.change_settings("Website Settings", robots_txt="User-agent: *\nDisallow: /"):
			self.assertEqual(self.body().strip(), "User-agent: *\nDisallow: /")
