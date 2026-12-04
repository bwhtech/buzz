from unittest.mock import patch

import frappe

from buzz.mcp import registry
from buzz.mcp.tools import NoArguments, read_only_tool, write_tool
from buzz.mcp.tools.events import EVENT_WRITE_TOOLS
from buzz.tests.mcp_test_case import ENDPOINT, McpTestCase

METADATA = "/api/v2/method/buzz.mcp.endpoint.resource_metadata"
ADDITIVE_TOOLS = {"create_event", "create_ticket_type", "create_coupon", "create_venue", "add_form_field"}
NOTE = "written by a write tool"
INITIALIZE = {
	"protocolVersion": "2025-11-25",
	"capabilities": {},
	"clientInfo": {"name": "test", "version": "1"},
}


class TestMcpEndpoint(McpTestCase):
	def setUp(self):
		super().setUp()
		self.attendee = self.website_user("mcp-attendee@example.com")
		self.authorization = self.bearer_for(self.attendee)

	def test_initialize_names_buzz(self):
		result = self.rpc("initialize", INITIALIZE, authorization=self.authorization).json["result"]
		self.assertEqual(result["serverInfo"]["name"], "buzz")
		self.assertIn("read-only", result["instructions"])
		self.assertIn("write tools", result["instructions"])

	def test_ping(self):
		response = self.rpc("ping", authorization=self.authorization)
		self.assertEqual(response.json, {"jsonrpc": "2.0", "id": 1, "result": {}})

	def test_notification_gets_no_body(self):
		payload = {"jsonrpc": "2.0", "method": "notifications/initialized"}
		self.assertEqual(self.post(payload, authorization=self.authorization).status_code, 202)

	def test_tools_are_read_only(self):
		tools = self.rpc("tools/list", authorization=self.authorization).json["result"]["tools"]
		self.assertIn("list_my_events", [tool["name"] for tool in tools])
		for tool in tools:
			self.assertTrue(tool["annotations"]["readOnlyHint"], tool["name"])

	def test_write_tools_carry_their_hints(self):
		with patch("buzz.mcp.registry.tools_for_user", return_value=EVENT_WRITE_TOOLS):
			tools = self.rpc("tools/list", authorization=self.authorization).json["result"]["tools"]
		hints = {tool["name"]: tool["annotations"] for tool in tools}
		self.assertEqual(
			hints["update_event"],
			{
				"title": "Update event",
				"readOnlyHint": False,
				"destructiveHint": True,
				"idempotentHint": True,
				"openWorldHint": False,
			},
		)
		self.assertFalse(hints["create_ticket_type"]["idempotentHint"])

	def test_every_tool_has_a_title_and_the_hints_directories_require(self):
		for tool in registry.all_tools():
			annotations = tool.definition()["annotations"]
			self.assertTrue(annotations["title"], tool.name)
			self.assertIn("openWorldHint", annotations, tool.name)
			if not annotations["readOnlyHint"]:
				self.assertIn("destructiveHint", annotations, tool.name)

	def test_only_tools_that_add_a_record_are_non_destructive(self):
		for tool in registry.all_tools():
			hints = tool.definition()["annotations"]
			if not hints["readOnlyHint"]:
				self.assertEqual(hints["destructiveHint"], tool.name not in ADDITIVE_TOOLS, tool.name)

	def test_a_tool_that_searches_google_places_is_open_world(self):
		tools = {tool.name: tool.definition()["annotations"] for tool in registry.all_tools()}
		self.assertTrue(tools["find_venues"]["openWorldHint"])
		self.assertFalse(tools["list_my_events"]["openWorldHint"])

	def test_list_my_events(self):
		result = self.call_tool("list_my_events", authorization=self.authorization)
		self.assertFalse(result["isError"])
		self.assertEqual(set(result["structuredContent"]), {"events", "has_next_page"})

	def test_unknown_tool(self):
		response = self.rpc("tools/call", {"name": "delete_document"}, authorization=self.authorization)
		self.assertEqual(response.status_code, 404)

	def test_unknown_argument_is_refused(self):
		result = self.call_tool("list_my_events", {"page": 5}, authorization=self.authorization)
		self.assertTrue(result["isError"])


class TestMcpAccess(McpTestCase):
	def setUp(self):
		super().setUp()
		self.attendee = self.website_user("mcp-attendee@example.com")
		self.set_single_settings("OAuth Settings", show_protected_resource_metadata=1)

	def test_guest_401_points_to_buzz_metadata(self):
		response = self.rpc("ping")
		self.assertEqual(response.status_code, 401)
		self.assertEqual(
			response.headers["WWW-Authenticate"],
			f'Bearer resource_metadata="{frappe.utils.get_url()}{METADATA}"',
		)

	def test_api_key_is_refused_and_pointed_to_buzz_metadata(self):
		user = frappe.get_doc("User", self.attendee)
		user.api_key = frappe.generate_hash(length=15)
		user.api_secret = "secret-for-test"
		user.save(ignore_permissions=True)
		response = self.rpc("ping", authorization=f"token {user.api_key}:secret-for-test")
		self.assertEqual(response.status_code, 401)
		self.assertIn(METADATA, response.headers["WWW-Authenticate"])

	def test_expired_token_401_points_to_buzz_metadata(self):
		response = self.rpc("ping", authorization="Bearer not-a-real-token")
		self.assertEqual(response.status_code, 401)
		self.assertIn(METADATA, response.headers["WWW-Authenticate"])

	def test_v1_401_points_to_v1_metadata(self):
		response = self.rpc("ping", path="/api/method/buzz.mcp.endpoint.handle")
		self.assertIn(
			'/api/method/buzz.mcp.endpoint.resource_metadata"', response.headers["WWW-Authenticate"]
		)

	def test_success_carries_no_authenticate_header(self):
		response = self.rpc("ping", authorization=self.bearer_for(self.attendee))
		self.assertNotIn("WWW-Authenticate", response.headers)

	def test_metadata_resource_is_the_endpoint(self):
		response = self.get(METADATA)
		self.assertEqual(response.mimetype, "application/json")
		self.assertEqual(response.json["resource"], frappe.utils.get_url() + ENDPOINT)
		self.assertEqual(response.json["authorization_servers"][0], frappe.utils.get_url())

	def test_v1_metadata_names_the_v1_endpoint(self):
		response = self.get("/api/method/buzz.mcp.endpoint.resource_metadata")
		self.assertEqual(
			response.json["resource"], frappe.utils.get_url() + "/api/method/buzz.mcp.endpoint.handle"
		)

	def test_metadata_is_not_found_when_mcp_is_disabled(self):
		self.set_system_settings(enable_mcp=0)
		self.assertEqual(self.get(METADATA).status_code, 404)

	def test_metadata_is_not_found_when_oauth_settings_hide_it(self):
		self.set_single_settings("OAuth Settings", show_protected_resource_metadata=0)
		self.assertEqual(self.get(METADATA).status_code, 404)

	def get(self, path: str):
		return self.post(method="GET", path=path, body="")

	def test_disabled_endpoint_is_not_found(self):
		self.set_system_settings(enable_mcp=0)
		self.assertEqual(self.rpc("ping", authorization=self.bearer_for(self.attendee)).status_code, 404)

	def test_only_post(self):
		response = self.post(method="GET", body="", authorization=self.bearer_for(self.attendee))
		self.assertEqual(response.status_code, 405)
		self.assertEqual(response.headers["Allow"], "POST")

	def test_oversized_body_is_refused(self):
		body = '{"jsonrpc":"2.0","id":1,"method":"ping","params":{"pad":"' + "x" * 70_000 + '"}}'
		response = self.post(body=body, authorization=self.bearer_for(self.attendee))
		self.assertEqual(response.status_code, 413)

	def test_burst_limit(self):
		self.set_buzz_settings(mcp_requests_per_minute=2)
		authorization = self.bearer_for(self.fresh_user())
		statuses = [self.rpc("ping", authorization=authorization).status_code for _ in range(3)]
		self.assertEqual(statuses, [200, 200, 429])

	def test_quota_is_a_tool_error(self):
		self.set_buzz_settings(mcp_calls_per_hour=1)
		authorization = self.bearer_for(self.fresh_user())
		self.call_tool("list_my_events", authorization=authorization)
		result = self.call_tool("list_my_events", authorization=authorization)
		self.assertTrue(result["isError"])
		self.assertIn("resets at", result["content"][0]["text"])

	def test_a_tool_cannot_write(self):
		writer = read_only_tool(
			"write_note",
			"Writes.",
			NoArguments,
			lambda: frappe.get_doc(doctype="ToDo", description="written by a tool").db_insert(),
		)
		with patch("buzz.mcp.registry.tools_for_user", return_value=(writer,)):
			result = self.call_tool("write_note", authorization=self.bearer_for(self.attendee))
		self.assertTrue(result["isError"])
		self.assertRegex(result["content"][0]["text"], "(?i)read.only")
		self.assertFalse(frappe.db.exists("ToDo", {"description": "written by a tool"}))

	def test_write_tool_commits(self):
		result = self.call_note_writer(lambda: None)
		self.assertFalse(result["isError"])
		self.assertTrue(frappe.db.exists("ToDo", {"description": NOTE}))

	def test_write_tool_rolls_back_a_user_error(self):
		result = self.call_note_writer(lambda: frappe.throw(frappe._("Refused")))
		self.assertEqual(result["content"][0]["text"], "Refused")
		self.assertFalse(frappe.db.exists("ToDo", {"description": NOTE}))

	def test_write_tool_rolls_back_an_internal_error(self):
		result = self.call_note_writer(lambda: 1 / 0)
		self.assertTrue(result["isError"])
		self.assertFalse(frappe.db.exists("ToDo", {"description": NOTE}))

	def call_note_writer(self, then) -> dict:
		def write_note():
			frappe.get_doc(doctype="ToDo", description=NOTE).db_insert()
			then()

		self.addCleanup(self.delete_notes)
		writer = write_tool("write_note", "Writes.", NoArguments, write_note)
		authorization = self.bearer_for(self.attendee)
		with patch("buzz.mcp.registry.tools_for_user", return_value=(writer,)):
			return self.call_tool("write_note", authorization=authorization)

	def delete_notes(self):
		frappe.db.delete("ToDo", {"description": NOTE})
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- removes what the test client committed
