from unittest.mock import patch

from frappe.mcp.protocol import INVALID_PARAMS

from buzz.mcp.registry import all_tools
from buzz.mcp.tools.events import EVENT_WRITE_TOOLS
from buzz.mcp.tools.organizer import ORGANIZER_READ_TOOLS
from buzz.mcp.ui_resources import CARDS, UI_EXTENSION, UI_MIME_TYPE
from buzz.tests.mcp_test_case import McpTestCase

EVENT_CARD = "ui://buzz/event.html"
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

	def test_resources_list_names_every_card(self):
		result = self.rpc("resources/list", authorization=self.authorization).json["result"]
		self.assertEqual([resource["uri"] for resource in result["resources"]], [card.uri for card in CARDS])
		for resource in result["resources"]:
			self.assertEqual(resource["mimeType"], UI_MIME_TYPE)
			self.assertTrue(resource["name"])

	def test_resources_read_returns_the_card_html(self):
		result = self.rpc("resources/read", {"uri": EVENT_CARD}, authorization=self.authorization).json
		(content,) = result["result"]["contents"]
		self.assertEqual(content["uri"], EVENT_CARD)
		self.assertEqual(content["mimeType"], UI_MIME_TYPE)
		self.assertTrue(content["text"].lower().startswith("<!doctype html>"))

	def test_resource_templates_are_empty(self):
		result = self.rpc("resources/templates/list", authorization=self.authorization).json["result"]
		self.assertEqual(result, {"resourceTemplates": []})

	def test_every_card_has_its_html_file(self):
		for card in CARDS:
			self.assertIn("<html", card.contents()["text"], card.slug)

	def test_every_card_attaches_to_real_tools(self):
		names = {tool.name for tool in all_tools()}
		for card in CARDS:
			self.assertLessEqual(set(card.tools), names, card.slug)

	def test_unknown_resource_is_an_rpc_error(self):
		for uri in ("ui://buzz/missing.html", ["bad"]):
			response = self.rpc("resources/read", {"uri": uri}, authorization=self.authorization)
			self.assertEqual(response.json["error"]["code"], INVALID_PARAMS)

	def test_resources_need_oauth(self):
		self.assertEqual(self.rpc("resources/list").status_code, 401)
		self.assertEqual(self.rpc("resources/read", {"uri": EVENT_CARD}).status_code, 401)

	def test_a_tool_with_a_card_names_it(self):
		tools = EVENT_WRITE_TOOLS + ORGANIZER_READ_TOOLS
		with patch("buzz.mcp.registry.tools_for_user", return_value=tools):
			listed = self.rpc("tools/list", authorization=self.authorization).json["result"]["tools"]
		meta = {tool["name"]: tool.get("_meta") for tool in listed}
		self.assertEqual(meta["create_event"]["ui"], {"resourceUri": EVENT_CARD})
		self.assertEqual(meta["get_event"]["ui"]["resourceUri"], EVENT_CARD)
		self.assertIsNone(meta["list_event_guests"])
