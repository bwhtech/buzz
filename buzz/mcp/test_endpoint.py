from unittest.mock import patch

import frappe
from frappe.mcp.tools import ToolArguments
from frappe.utils import add_days, today

from buzz.mcp import registry
from buzz.mcp.tools import read_only_tool, write_tool
from buzz.mcp.tools.events import EVENT_WRITE_TOOLS
from buzz.tests.factories import BuzzEventFactory, BuzzTeamFactory
from buzz.tests.mcp_test_case import ENDPOINT, McpTestCase

METADATA = "/api/v2/method/buzz.mcp.endpoint.resource_metadata"
NOTE = "written by a write tool"
EXPECTED_TOOLS = {
	"get_my_buzz",
	"get_event_view",
	"list_event_records",
	"find_venues",
	"manage_event",
	"manage_ticketing",
	"manage_form",
	"review_submissions",
	"send_announcement",
}
OPEN_WORLD_TOOLS = {"find_venues", "manage_event", "review_submissions", "send_announcement"}


class NoArguments(ToolArguments):
	pass


class TestMcpEndpoint(McpTestCase):
	def setUp(self):
		super().setUp()
		self.attendee = self.website_user("mcp-attendee@example.com")
		self.authorization = self.bearer_for(self.attendee)

	def test_registry_exposes_exactly_nine_tools(self):
		self.assertEqual({tool.name for tool in registry.all_tools()}, EXPECTED_TOOLS)

	def test_tools_are_read_only_for_attendee(self):
		tools = self.rpc("tools/list", authorization=self.authorization).json["result"]["tools"]
		self.assertEqual([tool["name"] for tool in tools], ["get_my_buzz"])
		self.assertTrue(tools[0]["annotations"]["readOnlyHint"])

	def test_write_tools_carry_their_hints(self):
		with patch("buzz.mcp.registry.tools_for_user", return_value=EVENT_WRITE_TOOLS):
			tools = self.rpc("tools/list", authorization=self.authorization).json["result"]["tools"]
		hints = {tool["name"]: tool["annotations"] for tool in tools}
		self.assertEqual(
			hints["manage_event"],
			{
				"title": "Manage event",
				"readOnlyHint": False,
				"destructiveHint": True,
				"idempotentHint": False,
				"openWorldHint": True,
			},
		)
		self.assertEqual(
			hints["manage_ticketing"],
			{
				"title": "Manage ticketing",
				"readOnlyHint": False,
				"destructiveHint": True,
				"idempotentHint": False,
				"openWorldHint": False,
			},
		)

	def test_every_tool_has_a_title_and_directory_annotations(self):
		for tool in registry.all_tools():
			annotations = tool.definition()["annotations"]
			self.assertTrue(annotations["title"], tool.name)
			self.assertEqual(annotations["openWorldHint"], tool.name in OPEN_WORLD_TOOLS, tool.name)
			if not annotations["readOnlyHint"]:
				self.assertTrue(annotations["destructiveHint"], tool.name)

	def test_unknown_tool(self):
		response = self.rpc("tools/call", {"name": "delete_document"}, authorization=self.authorization)
		self.assertEqual(response.status_code, 404)

	def test_unknown_argument_is_refused(self):
		result = self.call_tool(
			"get_my_buzz", {"resource": "events", "page": 5}, authorization=self.authorization
		)
		self.assertTrue(result["isError"])

	def test_cross_action_invalid_arguments_are_refused(self):
		future_day = str(add_days(today(), 30))
		cases = [
			("get_my_buzz", {"resource": "booking"}),
			("get_my_buzz", {"resource": "teams", "id": "team-1"}),
			("get_my_buzz", {"resource": "teams", "start": 0}),
			("get_event_view", {"event": "1", "view": "overview", "days": 7}),
			("get_event_view", {"event": "1", "view": "schedule", "days": 7}),
			("get_event_view", {"event": "1", "view": "form"}),
			("list_event_records", {"resource": "venues", "event": "1"}),
			("find_venues", {"search": "Hall"}),
			("list_event_records", {"resource": "guests"}),
			("manage_event", {"action": "create", "event": "1", "title": "Oops"}),
			("manage_event", {"action": "update", "team": "t-1", "event": "1"}),
			(
				"manage_event",
				{
					"action": "update_schedule",
					"event": "1",
					"title": "Oops",
					"schedule": {"is_published": True},
				},
			),
			("manage_event", {"action": "update_schedule", "event": "1", "schedule": {}}),
			(
				"manage_event",
				{
					"action": "update_schedule",
					"event": "1",
					"schedule": {
						"add_items": [
							{
								"date": future_day,
								"start_time": "09:00:00",
								"end_time": "10:00:00",
								"duration_minutes": 60,
							}
						]
					},
				},
			),
			(
				"manage_event",
				{
					"action": "update_schedule",
					"event": "1",
					"schedule": {
						"add_items": [
							{
								"date": future_day,
								"start_time": "09:00:00",
								"all_tracks": True,
								"track": "Main Track",
							}
						]
					},
				},
			),
			(
				"manage_ticketing",
				{"action": "create_ticket", "event": "1", "coupon_data": {"code": "X"}},
			),
			(
				"manage_ticketing",
				{"action": "create_add_on", "event": "1", "add_on": "ao-1", "add_on_data": {"title": "Tee"}},
			),
			(
				"manage_ticketing",
				{
					"action": "update_add_on",
					"event": "1",
					"add_on": "ao-1",
					"add_on_data": {"enabled": False},
				},
			),
			("manage_form", {"action": "set_state", "event": "1", "form_type": "registration"}),
			(
				"manage_form",
				{
					"action": "set_state",
					"event": "1",
					"form_type": "registration",
					"closed": True,
					"auto_close_at": f"{future_day} 10:00:00",
				},
			),
			("review_submissions", {"kind": "proposal", "id": "p-1", "decision": "decline", "message": "No"}),
		]
		all_tools = registry.all_tools()
		with patch("buzz.mcp.registry.tools_for_user", return_value=all_tools):
			for name, args in cases:
				with self.subTest(tool=name, args=args):
					result = self.call_tool(name, args, authorization=self.authorization)
					self.assertTrue(result["isError"])


class TestMcpAccess(McpTestCase):
	def setUp(self):
		super().setUp()
		self.attendee = self.website_user("mcp-attendee@example.com")
		self.set_single_settings("OAuth Settings", show_protected_resource_metadata=1)

	def test_guest_401_points_to_buzz_metadata(self):
		response = self.rpc("ping")
		self.assertEqual(response.status_code, 401)
		self.assertRegex(
			response.headers["WWW-Authenticate"], rf'^Bearer resource_metadata="https?://[^"]+{METADATA}"$'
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
		self.assertEqual(response.json["resource"], response.json["authorization_servers"][0] + ENDPOINT)

	def test_v1_metadata_names_the_v1_endpoint(self):
		response = self.get("/api/method/buzz.mcp.endpoint.resource_metadata")
		self.assertTrue(response.json["resource"].endswith("/api/method/buzz.mcp.endpoint.handle"))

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
		self.call_tool("get_my_buzz", {"resource": "events"}, authorization=authorization)
		result = self.call_tool("get_my_buzz", {"resource": "events"}, authorization=authorization)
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

	def test_read_schedule_without_existing_doc_runs_read_only(self):
		organizer = self.fresh_user()
		team = BuzzTeamFactory.create_owned_by(organizer).name
		event = str(BuzzEventFactory.create(team=team).name)
		self.addCleanup(self.delete_committed_event, team, event)

		result = self.call_tool(
			"get_event_view",
			{"event": event, "view": "schedule"},
			authorization=self.bearer_for(organizer),
		)

		self.assertFalse(result["isError"])
		content = result["structuredContent"]
		self.assertIsNone(content["schedule"])
		self.assertEqual([track["name"] for track in content["tracks"]], ["Main Track"])
		self.assertFalse(frappe.db.exists("Buzz Schedule", {"event": event}))

	def delete_committed_event(self, team: str, event: str):
		for form in frappe.get_all("Buzz Form", filters={"event": event}, pluck="name"):
			frappe.delete_doc("Buzz Form", form, force=True)
		frappe.delete_doc_if_exists("Buzz Event", event, force=True)
		for host in frappe.get_all("Event Host", filters={"team": team}, pluck="name"):
			frappe.delete_doc("Event Host", host, force=True)
		frappe.delete_doc_if_exists("Buzz Team Settings", team, force=True)
		for member in frappe.get_all("Buzz Team Membership", filters={"team": team}, pluck="name"):
			frappe.delete_doc("Buzz Team Membership", member, force=True, ignore_on_trash=True)
		frappe.delete_doc_if_exists("Buzz Team", team, force=True)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- removes committed HTTP fixture tree
