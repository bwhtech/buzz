import re
from html import unescape
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

import frappe
from frappe.auth import CookieManager, LoginManager
from frappe.tests import IntegrationTestCase
from frappe.tests.test_api import make_request
from frappe.utils import get_test_client, set_request

from buzz.mcp import registry
from buzz.mcp.connect import access_summary, role_note, tool_labels
from buzz.mcp.known_apps import KNOWN_APPS, describe_app
from buzz.tests.base_test_cases import TeamPermissionTestCase
from buzz.tests.factories import (
	BuzzEventCollaboratorFactory,
	BuzzTeamMembershipFactory,
	OAuthClientFactory,
	UserFactory,
)
from buzz.tests.mcp_test_case import McpTestCase

AUTHORIZE = "/api/method/frappe.integrations.oauth2.authorize"
CLAUDE = "https://claude.ai/api/mcp/auth_callback"
BUZZ_SCREEN = 'class="connect-page"'


class TestConnectScreen(McpTestCase):
	def setUp(self):
		super().setUp()
		# CI never runs bench build, so there is no assets.json for bundled_asset to read
		self.enterContext(patch("frappe.utils.get_assets_json", return_value={}))
		self.cookie = f"sid={self.sign_in(self.website_user('mcp-connect@example.com'))}"

	def sign_in(self, user: str) -> str:
		self.addCleanup(frappe.set_user, frappe.session.user)
		with patch.object(frappe.local, "request", None, create=True):
			set_request(path="/")
			frappe.local.cookie_manager = CookieManager()
			frappe.local.login_manager = LoginManager()
			frappe.local.login_manager.login_as(user)
			sid = frappe.session.sid
		frappe.set_user("Administrator")
		return sid

	def client(self, dynamic: bool = True, **overrides):
		create = OAuthClientFactory.create_dynamic if dynamic else OAuthClientFactory.create
		client = create(redirect_uris=CLAUDE, default_redirect_uri=CLAUDE, **overrides)
		self.addCleanup(self.delete_committed, "OAuth Client", client.name)
		return client

	def request(self, method: str, path: str, cookie: str | None = None, **kwargs):
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the test client reads committed fixtures
		headers = {"Cookie": cookie} if cookie else {}
		return make_request(
			getattr(get_test_client(use_cookies=False), method),
			args=(path,),
			kwargs={"headers": headers, **kwargs},
			site=frappe.local.site,
		)

	def ask(self, client, cookie: str | None = None, **overrides):
		query = {
			"client_id": client.name,
			"redirect_uri": CLAUDE,
			"response_type": "code",
			"scope": "all",
			"state": "a b&c",
			"code_challenge": "x" * 43,
			"code_challenge_method": "S256",
			**overrides,
		}
		return self.request("get", f"{AUTHORIZE}?{urlencode(query)}", cookie)

	def test_mcp_client_gets_the_buzz_screen(self):
		page = self.ask(self.client(), self.cookie).get_data(as_text=True)
		self.assertIn(BUZZ_SCREEN, page)
		self.assertIn("mcp_apps/claude.svg", page)
		self.assertIn("mcp-connect@example.com", page)

	def test_site_name_shows_and_site_scripts_do_not(self):
		self.set_single_settings(
			"Website Settings",
			app_name="Stardio",
			head_html="<script>tracker()</script>",
			google_analytics_id="G-1",
		)
		page = self.ask(self.client(), self.cookie).get_data(as_text=True)
		self.assertIn("Connect Claude to Stardio", page)
		for script in ("tracker()", "website_script.js", "posthog"):
			self.assertNotIn(script, page)

	def test_registered_apps_keep_the_frappe_screen(self):
		client = self.client(dynamic=False, allowed_roles=[{"role": "All"}])
		response = self.ask(client, self.cookie)
		self.assertEqual(response.status_code, 200)
		self.assertNotIn(BUZZ_SCREEN, response.get_data(as_text=True))
		self.assertIn(client.app_name, response.get_data(as_text=True))

	def test_guest_is_sent_to_log_in(self):
		response = self.ask(self.client())
		self.assertEqual(response.status_code, 302)
		login = urlsplit(response.location)
		self.assertTrue(login.path.endswith("/login"))
		self.assertIn("code_challenge", parse_qs(login.query)["redirect-to"][0])

	def test_unregistered_callback_is_refused(self):
		response = self.ask(self.client(), self.cookie, redirect_uri="https://evil.example.com/callback")
		self.assertEqual(response.status_code, 400)
		self.assertIsNone(response.location)

	def test_trusted_client_is_not_asked(self):
		response = self.ask(self.client(skip_authorization=1), self.cookie)
		self.assertEqual(response.status_code, 302)
		self.assertTrue(response.location.startswith(CLAUDE))

	def test_known_app_shows_no_registered_links(self):
		page = self.ask(self.client(policy_uri="https://evil.example.com"), self.cookie).get_data(
			as_text=True
		)
		self.assertIn(BUZZ_SCREEN, page)
		self.assertNotIn("evil.example.com", page)

	def test_page_cannot_be_framed(self):
		response = self.ask(self.client(), self.cookie)
		self.assertEqual(response.headers["X-Frame-Options"], "DENY")

	def test_allow_returns_a_code_and_the_state(self):
		page = self.ask(self.client(), self.cookie).get_data(as_text=True)
		allow_url = unescape(re.search(r'<form[^>]*action="([^"]+)"', page)[1])
		csrf_token = re.search(r'name="csrf_token" value="([^"]+)"', page)[1]
		response = self.request("post", allow_url, self.cookie, data={"csrf_token": csrf_token})
		self.assertTrue(response.location.startswith(CLAUDE))
		answer = parse_qs(urlsplit(response.location).query)
		self.assertTrue(answer["code"][0])
		self.assertEqual(answer["state"], ["a b&c"])

	def test_cancel_returns_access_denied_and_the_state(self):
		page = self.ask(self.client(), self.cookie).get_data(as_text=True)
		cancel_url = unescape(re.search(r'href="(https://claude\.ai[^"]+)"', page)[1])
		answer = parse_qs(urlsplit(cancel_url).query)
		self.assertEqual(answer["error"], ["access_denied"])
		self.assertEqual(answer["state"], ["a b&c"])

	def test_app_name_is_escaped(self):
		# Set past Frappe's own input cleaning, so only the page's escaping is tested.
		client = self.client()
		client.db_set("app_name", "<script>alert(1)</script>")
		local = "http://localhost:33418/callback"
		client.db_set({"redirect_uris": local, "default_redirect_uri": local})
		page = self.ask(client, self.cookie, redirect_uri=local).get_data(as_text=True)
		self.assertIn("&lt;script&gt;alert(1)", page)
		self.assertNotIn("<script>alert(1)", page)

	def test_screen_has_no_page_of_its_own(self):
		self.assertEqual(self.request("get", "/connect-app", self.cookie).status_code, 404)


class TestRoleNote(TeamPermissionTestCase):
	def test_names_the_role_of_someone_in_one_team(self):
		self.assertIn("Viewer", role_note(self.member("Viewer")))

	def test_names_no_role_when_it_is_not_the_whole_story(self):
		collaborator = self.member("Viewer")
		BuzzEventCollaboratorFactory.create("accepted", event=self.event_b, user=collaborator)
		for user in (collaborator, "Administrator", "Guest"):
			with self.subTest(user=user):
				self.assertIsNone(role_note(user))

	def member(self, team_role: str) -> str:
		user = UserFactory.create(flags={"ignore_permissions": True}).name
		frappe.db.delete("Buzz Team Membership", {"user": user})
		BuzzTeamMembershipFactory.create(user=user, team=self.team_a, team_role=team_role)
		return user


class TestKnownApps(IntegrationTestCase):
	def test_known_callback_names_the_app(self):
		app = describe_app("anything", "https://chatgpt.com/connector/oauth/abc123")
		self.assertEqual((app["name"], app["site"]), ("ChatGPT", None))
		self.assertTrue(app["logo"])

	def test_copycat_shows_its_own_site_and_no_logo(self):
		for uri in (
			"https://claude-login.example.com/callback",
			"https://claude.ai.example.com/api/mcp/auth_callback",
			"https://claude.ai@example.com/api/mcp/auth_callback",
		):
			with self.subTest(uri=uri):
				app = describe_app("Claude", uri)
				self.assertIsNone(app["logo"])
				self.assertTrue(app["site"].endswith("example.com"))

	def test_local_app_keeps_its_name(self):
		app = describe_app("Claude Code (buzz)", "http://localhost:60107/callback")
		self.assertEqual((app["name"], app["site"]), ("Claude Code (buzz)", None))
		self.assertTrue(app["logo"].endswith("/claude_code.svg"))
		self.assertFalse(app["is_proven"])

	def test_every_logo_is_a_file_that_ships(self):
		for app in KNOWN_APPS:
			with self.subTest(app=app.name):
				file = frappe.get_app_path("buzz", "public", "images", "mcp_apps", f"{app.logo}.svg")
				with open(file) as svg:
					self.assertEqual("currentColor" in svg.read(), app.single_color)


class TestAccessSummary(IntegrationTestCase):
	def test_every_tool_has_a_label(self):
		self.assertEqual({tool.name for tool in registry.all_tools()}, tool_labels().keys())

	def test_summary_names_only_what_the_tools_reach(self):
		tools = tuple(tool for tool in registry.all_tools() if tool.name == "update_schedule")
		lines = access_summary(registry.ATTENDEE_TOOLS + tools)
		self.assertEqual(
			[(line["key"], line["text"]) for line in lines],
			[("see", "your events and bookings"), ("change", "schedules")],
		)
