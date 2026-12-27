import base64
import hashlib
from random import randrange
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlparse

import frappe
from frappe.auth import CookieManager, LoginManager
from frappe.tests.test_api import make_request
from frappe.utils import add_to_date, get_test_client, now_datetime, set_request

from buzz.api.agents import disconnect_agent, get_agent_access
from buzz.api.agents.schemas import AgentAccess
from buzz.tests.factories import OAuthBearerTokenFactory, OAuthClientFactory
from buzz.tests.mcp_test_case import McpTestCase

REDIRECT_URI = "http://localhost:33418/callback"
VERIFIER = "buzz-agent-test-verifier-0123456789-0123456789"
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip("=")


class TestAgentAccess(McpTestCase):
	def setUp(self):
		super().setUp()
		self.user = self.website_user("agent-owner@example.com")

	def access(self) -> AgentAccess:
		with self.set_user(self.user):
			return get_agent_access()

	def disconnect(self, name: str) -> None:
		with self.set_user(self.user):
			disconnect_agent(name)

	def names(self) -> list[str]:
		return [agent.name for agent in self.access().agents]

	def sign_in(self, app_name: str, user: str | None = None, **token) -> str:
		client = OAuthClientFactory.create_dynamic(app_name=app_name).name
		return self.bearer_for(user or self.user, client=client, **token)

	def test_lists_each_agent_once_with_its_installs(self):
		self.sign_in("Cursor")
		self.sign_in("Claude")
		self.sign_in("Claude")
		agents = [(agent.name, agent.installs) for agent in self.access().agents]
		self.assertEqual(agents, [("Claude", 2), ("Cursor", 1)])

	def test_each_agent_carries_the_logo_of_the_app_it_calls_itself(self):
		for name in ("Claude", "Claude Code (buzz)", "codex-mcp-client", "Visual Studio Code", "Cursorless"):
			self.sign_in(name)
		logos = {agent.name: agent.logo for agent in self.access().agents}
		self.assertEqual(
			logos,
			{
				"Claude": "claude",
				"Claude Code (buzz)": "claude_code",
				"codex-mcp-client": "chatgpt",
				"Visual Studio Code": "vscode",
				"Cursorless": None,
			},
		)

	def test_leaves_out_an_app_an_admin_registered(self):
		client = OAuthClientFactory.create(app_name="Company Website").name
		self.bearer_for(self.user, client=client)
		self.assertEqual(self.names(), [])

	def test_leaves_out_another_users_agent(self):
		self.sign_in("Claude", user=self.website_user("agent-stranger@example.com"))
		self.assertEqual(self.names(), [])

	def test_keeps_an_agent_whose_access_token_ran_out(self):
		self.sign_in("Claude", expiration_time=add_to_date(now_datetime(), days=-2))
		self.assertEqual(self.names(), ["Claude"])

	def test_leaves_out_a_revoked_sign_in(self):
		self.sign_in("Claude", status="Revoked")
		self.assertEqual(self.names(), [])

	def test_a_site_without_mcp_offers_nothing(self):
		self.sign_in("Claude")
		self.set_system_settings(enable_mcp=0)
		access = self.access()
		self.assertFalse(access.enabled)
		self.assertEqual(access.agents, [])

	def test_disconnect_stops_every_install_of_that_agent_only(self):
		laptop, desktop = self.sign_in("Claude"), self.sign_in("Claude")
		cursor = self.sign_in("Cursor")
		self.assertEqual(self.rpc("tools/list", authorization=laptop).status_code, 200)

		self.disconnect("Claude")

		self.assertEqual(self.names(), ["Cursor"])
		self.assertEqual(self.rpc("tools/list", authorization=laptop).status_code, 401)
		self.assertEqual(self.rpc("tools/list", authorization=desktop).status_code, 401)
		self.assertEqual(self.rpc("tools/list", authorization=cursor).status_code, 200)

	def test_disconnect_leaves_another_users_agent_connected(self):
		# Hosted agents may register once and sign every user in through that client.
		client = OAuthClientFactory.create_dynamic(app_name="Claude").name
		mine = self.bearer_for(self.user, client=client)
		theirs = self.bearer_for(self.website_user("agent-stranger@example.com"), client=client)
		self.disconnect("Claude")
		self.assertEqual(self.rpc("tools/list", authorization=mine).status_code, 401)
		self.assertEqual(self.rpc("tools/list", authorization=theirs).status_code, 200)

	def test_disconnect_leaves_an_admin_registered_app_of_the_same_name(self):
		client = OAuthClientFactory.create(app_name="Claude").name
		token = OAuthBearerTokenFactory.create(user=self.user, client=client)
		self.addCleanup(self.delete_committed, "OAuth Client", client)
		self.addCleanup(self.delete_committed, "OAuth Bearer Token", token.name)
		self.disconnect("Claude")
		self.assertEqual(frappe.db.get_value("OAuth Bearer Token", token.name, "status"), "Active")


class TestAgentSignIn(McpTestCase):
	"""The whole sign-in over HTTP, as an agent does it: register, get approved, trade the code."""

	def setUp(self):
		super().setUp()
		self.set_single_settings("OAuth Settings", enable_dynamic_client_registration=1)
		self.user = self.fresh_user()

	def test_an_agent_shows_up_when_it_signs_in_and_is_shut_out_when_disconnected(self):
		client = self.register("Claude")
		self.assertEqual(self.agents(), [])

		first = self.sign_in(client)
		self.assertEqual(self.agents(), [("Claude", 1)])
		self.assertEqual(self.mcp_status(first), 200)

		renewed = self.renew(client, first).json
		self.assertEqual(self.agents(), [("Claude", 1)], "renewing is not a second connection")

		with self.set_user(self.user):
			disconnect_agent("Claude")
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the test client reads it
		self.assertEqual(self.agents(), [])
		self.assertEqual(self.mcp_status(renewed), 401)
		# Frappe 16 refuses with 403, later versions with 400.
		self.assertIn(self.renew(client, renewed).status_code, (400, 403))

	def test_disconnect_cancels_an_approval_the_agent_has_not_used_yet(self):
		self.sign_in(self.register("Claude"))
		second_install, cursor = self.register("Claude"), self.register("Cursor")
		code, cursor_code = self.approve(second_install), self.approve(cursor)

		with self.set_user(self.user):
			disconnect_agent("Claude")

		# Frappe 16 refuses with 403, later versions with 400.
		self.assertIn(self.trade(second_install, code).status_code, (400, 403))
		self.assertEqual(self.trade(cursor, cursor_code).status_code, 200)
		self.assertEqual(self.agents(), [("Cursor", 1)])

	def agents(self) -> list[tuple[str, int]]:
		frappe.db.rollback()  # A new snapshot, to read what the test client committed.
		with self.set_user(self.user):
			return [(agent.name, agent.installs) for agent in get_agent_access().agents]

	def register(self, name: str) -> str:
		response = self.post(
			{
				"client_name": name,
				"redirect_uris": [REDIRECT_URI],
				"token_endpoint_auth_method": "none",
				"grant_types": ["authorization_code", "refresh_token"],
				"response_types": ["code"],
			},
			# Registration is limited to five per address, so each run comes from its own.
			headers={"X-Forwarded-For": f"10.{randrange(256)}.{randrange(256)}.{randrange(256)}"},
			path="/api/method/frappe.integrations.oauth2.register_client",
		)
		self.assertEqual(response.status_code, 201, response.text)
		client = response.json["client_id"]
		self.addCleanup(self.delete_committed, "OAuth Client", client)
		self.addCleanup(self.delete_sign_ins, client)
		return client

	def delete_sign_ins(self, client: str):
		for doctype in ("OAuth Bearer Token", "OAuth Authorization Code"):
			frappe.db.delete(doctype, {"client": client})
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- removes what the HTTP sign-in committed

	def sign_in(self, client: str) -> dict:
		tokens = self.trade(client, self.approve(client))
		self.assertEqual(tokens.status_code, 200, tokens.text)
		return tokens.json

	def approve(self, client: str) -> str:
		"""The code Buzz hands the agent once its user allows access."""
		query = {
			"client_id": client,
			"redirect_uri": REDIRECT_URI,
			"response_type": "code",
			"scope": "all",
			"code_challenge": CHALLENGE,
			"code_challenge_method": "S256",
		}
		approval = self.browser_post(f"/api/method/frappe.integrations.oauth2.approve?{urlencode(query)}")
		return parse_qs(urlparse(approval.headers["Location"]).query)["code"][0]

	def trade(self, client: str, code: str):
		return self.token_request(
			client,
			grant_type="authorization_code",
			code=code,
			redirect_uri=REDIRECT_URI,
			code_verifier=VERIFIER,
		)

	def renew(self, client: str, tokens: dict):
		return self.token_request(client, grant_type="refresh_token", refresh_token=tokens["refresh_token"])

	def mcp_status(self, tokens: dict) -> int:
		return self.rpc("tools/list", authorization=f"Bearer {tokens['access_token']}").status_code

	def token_request(self, client: str, **fields):
		return self.post(
			body=urlencode({"client_id": client, **fields}),
			headers={"Content-Type": "application/x-www-form-urlencoded"},
			path="/api/method/frappe.integrations.oauth2.get_token",
		)

	def browser_post(self, path: str):
		"""A request from the user's own logged-in browser."""
		client = get_test_client(use_cookies=True)
		client.set_cookie(key="sid", value=self.session_id())
		return make_request(client.post, args=(path,), site=frappe.local.site)

	def session_id(self) -> str:
		with patch.object(frappe.local, "request", None, create=True), self.set_user("Administrator"):
			set_request(path="/")
			frappe.local.cookie_manager = CookieManager()
			frappe.local.login_manager = LoginManager()
			frappe.local.login_manager.login_as(self.user)
			frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the test client reads the session
			return frappe.session.sid
