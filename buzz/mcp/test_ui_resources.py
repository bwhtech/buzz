from unittest.mock import patch

from buzz.mcp.registry import all_tools
from buzz.mcp.ui_resources import CARD_URI, UI_EXTENSION, UI_MIME_TYPE, card_contents
from buzz.tests.mcp_test_case import McpTestCase

UNIFIED_CARD = CARD_URI
CARD_TOOLS = {
	"get_event_view",
	"manage_event",
	"update_schedule",
	"manage_ticketing",
	"manage_form",
	"send_announcement",
}
NON_CARD_TOOLS = {"get_my_buzz", "list_event_records", "find_venues", "review_submissions"}
INITIALIZE = {
	"protocolVersion": "2025-11-25",
	"capabilities": {},
	"clientInfo": {"name": "test", "version": "1"},
}


class TestMcpUiResources(McpTestCase):
	def setUp(self):
		super().setUp()
		self.authorization = self.bearer_for(self.website_user("mcp-attendee@example.com"))

	def test_initialize_advertises_resources_and_mcp_apps(self):
		result = self.rpc("initialize", INITIALIZE, authorization=self.authorization).json["result"]
		self.assertEqual(result["capabilities"]["resources"], {})
		self.assertEqual(result["capabilities"]["extensions"], {UI_EXTENSION: {"mimeTypes": [UI_MIME_TYPE]}})

	def test_resources_list_exposes_single_unified_card(self):
		result = self.rpc("resources/list", authorization=self.authorization).json["result"]
		self.assertEqual([resource["uri"] for resource in result["resources"]], [UNIFIED_CARD])
		(resource,) = result["resources"]
		self.assertEqual(resource["mimeType"], UI_MIME_TYPE)
		self.assertTrue(resource["name"])

	def test_resources_read_returns_the_card_html(self):
		result = self.rpc("resources/read", {"uri": UNIFIED_CARD}, authorization=self.authorization).json
		(content,) = result["result"]["contents"]
		self.assertEqual(content["uri"], UNIFIED_CARD)
		self.assertEqual(content["mimeType"], UI_MIME_TYPE)
		self.assertTrue(content["text"].lower().startswith("<!doctype html>"))

	def test_resources_need_oauth(self):
		self.assertEqual(self.rpc("resources/list").status_code, 401)
		self.assertEqual(self.rpc("resources/read", {"uri": UNIFIED_CARD}).status_code, 401)

	def test_only_card_tools_name_the_unified_card(self):
		with patch("buzz.mcp.registry.tools_for_user", return_value=all_tools()):
			listed = self.rpc("tools/list", authorization=self.authorization).json["result"]["tools"]
		meta = {tool["name"]: tool.get("_meta") for tool in listed}
		self.assertEqual(meta.keys(), CARD_TOOLS | NON_CARD_TOOLS)
		for name in CARD_TOOLS:
			self.assertEqual(meta[name]["ui"], {"resourceUri": UNIFIED_CARD}, name)
		for name in NON_CARD_TOOLS:
			self.assertIsNone(meta[name], name)

	def test_card_interactive_buttons_call_consolidated_tools(self):
		html = card_contents()["text"]
		tool_names = {tool.name for tool in all_tools()}
		for interactive_tool in ("manage_event", "send_announcement"):
			self.assertIn(interactive_tool, tool_names)
			self.assertIn(interactive_tool, html)
		self.assertIn("Schedule", html)
		self.assertIn("Add-on", html)
		self.assertNotIn("send_event_announcement", html)
