import dataclasses
import json
from unittest.mock import MagicMock, patch

import frappe
from frappe.mcp.tools import success_result
from frappe.tests import UnitTestCase

from buzz.mcp import registry
from buzz.mcp.server import MAX_RESULT_CHARACTERS, capped_write, instructions, pages
from buzz.mcp.tools.my import ATTENDEE_TOOLS
from buzz.mcp.tools.read import ORGANIZER_READ_TOOLS
from buzz.mcp.ui_resources import tool_definition
from buzz.tests.factories import BuzzEventCollaboratorFactory, BuzzEventFactory, BuzzTeamFactory
from buzz.tests.mcp_test_case import ENDPOINT, McpTestCase

READ_TOOLS = {tool.name for tool in ATTENDEE_TOOLS + ORGANIZER_READ_TOOLS}
MAX_DESCRIPTION_CHARACTERS = 250
MAX_TOOLS_LIST_TOKENS = 6000
# Valid arguments for each tool. Names need not exist: validation never reads the database.
VALID_ARGUMENTS = {
	"get_my_buzz": {"resource": "teams"},
	"get_event_view": {"event": "1", "view": "overview"},
	"list_event_records": {"resource": "forms", "event": "1"},
	"find_venues": {"team": "team-1"},
	"manage_event": {"action": "update", "event": "1", "title": "Renamed"},
	"update_schedule": {"event": "1", "is_published": True},
	"manage_ticketing": {"action": "update_coupon", "coupon": "c-1", "coupon_data": {"enabled": False}},
	"manage_form": {"action": "set_state", "event": "1", "form_type": "registration", "closed": True},
	"review_submissions": {"kind": "proposal", "id": "p-1", "decision": "approve"},
	"send_announcement": {
		"event": "1",
		"audience": "Guests",
		"subject": "Hello",
		"message": "Doors open at 9",
		"expected_recipient_count": 1,
	},
}
# A key that the tool takes, but not for the action in VALID_ARGUMENTS.
FOREIGN_ARGUMENTS = {
	"get_my_buzz": {"when": "past"},
	"get_event_view": {"days": 7},
	"list_event_records": {"search": "Ada"},
	"manage_event": {"team": "team-1"},
	"manage_ticketing": {"event": "1"},
	"manage_form": {"field": {"fieldname": "company"}},
	"review_submissions": {"message": "Sorry"},
}


class TestToolCoverage(McpTestCase):
	"""Reads tools/list over HTTP, as an MCP client does, for each kind of caller."""

	def setUp(self):
		super().setUp()
		self.organizer = self.fresh_user()
		self.team = BuzzTeamFactory.create_owned_by(self.organizer).name
		self.event = str(BuzzEventFactory.create(team=self.team).name)
		self.addCleanup(self.delete_committed_event, self.team, self.event)

	def listed(self, user: str, query: str = "") -> list[dict]:
		response = self.rpc("tools/list", authorization=self.bearer_for(user), path=ENDPOINT + query)
		return response.json["result"]["tools"]

	def listed_names(self, user: str, query: str = "") -> set[str]:
		return {tool["name"] for tool in self.listed(user, query)}

	def test_tools_list_sends_each_tool_as_the_registry_defines_it(self):
		self.assertEqual(
			self.listed("Administrator"), [tool_definition(tool) for tool in registry.all_tools()]
		)

	def test_every_tool_has_valid_and_foreign_argument_cases(self):
		names = {tool.name for tool in registry.all_tools()}
		self.assertEqual(VALID_ARGUMENTS.keys(), names)
		for tool in registry.all_tools():
			properties = tool_definition(tool)["inputSchema"]["properties"]
			picks_an_action = any(field in properties for field in ("action", "view", "resource", "kind"))
			self.assertEqual(tool.name in FOREIGN_ARGUMENTS, picks_an_action, tool.name)

	def test_unknown_and_foreign_arguments_never_reach_the_handler(self):
		handlers = {tool.name: MagicMock(return_value={}) for tool in registry.all_tools()}
		mocked = tuple(
			dataclasses.replace(tool, handler=handlers[tool.name]) for tool in registry.all_tools()
		)
		authorization = self.bearer_for(self.organizer)
		with patch("buzz.mcp.registry.tools_for_user", return_value=mocked):
			for name, valid in VALID_ARGUMENTS.items():
				with self.subTest(tool=name):
					self.assertFalse(self.call_tool(name, valid, authorization=authorization)["isError"])
					self.assertEqual(handlers[name].call_count, 1)

					refused = [{**valid, "unknown_key": 1}]
					if name in FOREIGN_ARGUMENTS:
						refused.append({**valid, **FOREIGN_ARGUMENTS[name]})
					for arguments in refused:
						self.assertTrue(
							self.call_tool(name, arguments, authorization=authorization)["isError"]
						)
					self.assertEqual(handlers[name].call_count, 1)

	def test_tools_list_stays_within_budget(self):
		tools = self.listed("Administrator")
		self.assertLessEqual(
			len(json.dumps({"tools": tools}, separators=(",", ":"))) // 4, MAX_TOOLS_LIST_TOKENS
		)
		for tool in tools:
			self.assertLessEqual(len(tool["description"]), MAX_DESCRIPTION_CHARACTERS, tool["name"])

	def test_each_caller_lists_only_tools_they_can_call(self):
		attendee = self.website_user("mcp-coverage-attendee@example.com")
		talks_editor = self.collaborator(talks_access="Edit")
		viewer = self.collaborator(guests_access="View")

		self.assertEqual(self.listed_names(attendee), {"get_my_buzz"})
		self.assertEqual(self.listed_names(viewer), READ_TOOLS)
		self.assertEqual(
			self.listed_names(talks_editor),
			READ_TOOLS | {"update_schedule", "manage_form", "review_submissions"},
		)
		self.assertEqual(self.listed_names(self.organizer), {tool.name for tool in registry.all_tools()})

	def test_hidden_tool_cannot_be_called(self):
		talks_editor = self.collaborator(talks_access="Edit")
		response = self.rpc(
			"tools/call",
			{"name": "send_announcement", "arguments": VALID_ARGUMENTS["send_announcement"]},
			authorization=self.bearer_for(talks_editor),
		)
		self.assertEqual(response.status_code, 404)

	def test_read_only_lists_and_calls_only_read_tools(self):
		self.assertEqual(self.listed_names(self.organizer, "?read_only=true"), READ_TOOLS)
		response = self.rpc(
			"tools/call",
			{"name": "update_schedule", "arguments": {"event": self.event, "is_published": True}},
			authorization=self.bearer_for(self.organizer),
			path=ENDPOINT + "?read_only=true",
		)
		self.assertEqual(response.status_code, 404)
		self.assertFalse(frappe.db.exists("Buzz Schedule", {"event": self.event}))

	def test_toolsets_narrow_the_write_tools(self):
		self.assertEqual(
			self.listed_names(self.organizer, "?toolsets=comms"), READ_TOOLS | {"send_announcement"}
		)
		self.assertEqual(
			self.listed_names(self.organizer, "?toolsets=events,forms"),
			READ_TOOLS | {"manage_event", "update_schedule", "manage_form", "review_submissions"},
		)

	def test_toolsets_never_add_tools(self):
		attendee = self.website_user("mcp-coverage-attendee@example.com")
		self.assertEqual(self.listed_names(attendee, "?toolsets=comms"), {"get_my_buzz"})

	def test_unknown_toolset_is_refused(self):
		response = self.rpc(
			"tools/list", authorization=self.bearer_for(self.organizer), path=ENDPOINT + "?toolsets=billing"
		)
		self.assertEqual(response.status_code, 400)
		self.assertIn("billing", response.json["error"]["message"])

	def test_unclear_narrowing_is_refused(self):
		for query in ("?read_only=tru", "?toolsets=", "?toolsets=,", "?toolsets=comms&toolsets=events"):
			with self.subTest(query=query):
				response = self.rpc(
					"tools/list", authorization=self.bearer_for(self.organizer), path=ENDPOINT + query
				)
				self.assertEqual(response.status_code, 400)

	def test_bare_read_only_and_toolset_case(self):
		self.assertEqual(self.listed_names(self.organizer, "?read_only"), READ_TOOLS)
		self.assertEqual(
			self.listed_names(self.organizer, "?toolsets=Comms"), READ_TOOLS | {"send_announcement"}
		)

	def test_tool_outside_toolsets_cannot_be_called(self):
		response = self.rpc(
			"tools/call",
			{"name": "update_schedule", "arguments": {"event": self.event, "is_published": True}},
			authorization=self.bearer_for(self.organizer),
			path=ENDPOINT + "?toolsets=comms",
		)
		self.assertEqual(response.status_code, 404)

	def test_every_write_tool_is_in_a_toolset(self):
		writes = {tool.name for tool in registry.organizer_write_tools()}
		self.assertEqual(registry.WRITE_TOOL_SECTIONS.keys(), writes)
		self.assertEqual(set().union(*registry.TOOLSETS.values()), writes)

	def test_cards_offer_no_button_for_an_unlisted_tool(self):
		authorization = self.bearer_for(self.organizer)
		overview = {"event": self.event, "view": "overview"}
		preview = {"event": self.event, "view": "announcement_preview", "audience": "Guests"}
		for query, can_write, can_send in (("", True, True), ("?read_only=true", False, False)):
			with self.subTest(query=query):
				path = ENDPOINT + query
				event = self.call_tool("get_event_view", overview, authorization=authorization, path=path)
				draft = self.call_tool("get_event_view", preview, authorization=authorization, path=path)
				self.assertEqual(event["structuredContent"]["can_write"], can_write)
				self.assertEqual(draft["structuredContent"]["can_send"], can_send)

	def collaborator(self, **access) -> str:
		row = BuzzEventCollaboratorFactory.create("accepted", event=self.event, **access)
		self.addCleanup(self.delete_committed, "User", row.user)
		self.addCleanup(self.delete_committed, "Buzz Event Collaborator", row.name)
		return row.user


class TestInstructions(McpTestCase):
	def test_initialize_describes_only_the_narrowed_tools(self):
		authorization = self.bearer_for("Administrator")
		params = {
			"protocolVersion": "2025-06-18",
			"capabilities": {},
			"clientInfo": {"name": "t", "version": "1"},
		}
		full = self.rpc("initialize", params, authorization=authorization)
		narrowed = self.rpc(
			"initialize", params, authorization=authorization, path=ENDPOINT + "?read_only=true"
		)
		self.assertIn("Write tools", full.json["result"]["instructions"])
		self.assertNotIn("Write tools", narrowed.json["result"]["instructions"])

	def test_attendee_instructions_mention_no_write_tool(self):
		text = instructions(ATTENDEE_TOOLS)
		self.assertIn("get_my_buzz", text)
		self.assertNotIn("write tool", text.lower())
		self.assertNotIn("announcement", text)

	def test_instructions_name_only_listed_high_impact_writes(self):
		comms = next(tool for tool in registry.all_tools() if tool.name == "send_announcement")
		text = instructions(ATTENDEE_TOOLS + ORGANIZER_READ_TOOLS + (comms,))
		self.assertIn("sending an announcement", text)
		self.assertNotIn("declining a guest", text)
		self.assertNotIn("form question", text)

	def test_editor_instructions_name_every_high_impact_write(self):
		text = instructions(registry.all_tools())
		for action in ("sending an announcement", "declining a guest", "form question", "emails every guest"):
			self.assertIn(action, text)


class TestResultCap(UnitTestCase):
	def test_limit_is_suggested_only_where_the_view_takes_one(self):
		tools = {tool.name: tool for tool in registry.all_tools()}
		arguments = tools["get_event_view"].arguments
		self.assertTrue(pages(arguments.model_validate({"event": "1", "view": "sponsors"})))
		self.assertFalse(pages(arguments.model_validate({"event": "1", "view": "schedule"})))

	def test_oversized_write_result_reports_the_saved_change(self):
		big = success_result({"text": "x" * (MAX_RESULT_CHARACTERS + 1)})
		result = capped_write(big)
		self.assertFalse(result["isError"])
		self.assertTrue(result["structuredContent"]["saved"])
