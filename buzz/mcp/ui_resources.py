"""Unified MCP Apps card served as a UI resource for Buzz tool results.

One self-contained HTML file (`buzz/mcp/cards/card.html`) renders inline views for events,
venues, tickets, add-ons, coupons, schedules, forms, sales, sponsors and announcements.
Tools name it in `_meta.ui.resourceUri`. Hosts without MCP Apps ignore `_meta` and show the text result.
"""

from pathlib import Path

from frappe.mcp.protocol import INVALID_PARAMS, McpError
from frappe.mcp.tools import Tool

UI_EXTENSION = "io.modelcontextprotocol/ui"
UI_MIME_TYPE = "text/html;profile=mcp-app"
CARD_PATH = Path(__file__).parent / "cards" / "card.html"
CARD_URI = "ui://buzz/card.html"
CARD_TOOLS = frozenset(
	{
		"get_event_view",
		"manage_event",
		"update_schedule",
		"manage_ticketing",
		"manage_form",
		"send_announcement",
	}
)
CARD_LISTING = {
	"uri": CARD_URI,
	"name": "Buzz",
	"description": (
		"Inline Buzz card for events, venues, tickets, add-ons, coupons, schedules, "
		"forms, sales, sponsors and announcements."
	),
	"mimeType": UI_MIME_TYPE,
}


def card_contents() -> dict:
	html = CARD_PATH.read_text(encoding="utf-8")
	# The card inlines its fonts, images and scripts, so the host's default CSP is enough.
	return {
		"uri": CARD_URI,
		"mimeType": UI_MIME_TYPE,
		"text": html,
		"_meta": {"ui": {"prefersBorder": False}},
	}


def list_resources() -> dict:
	return {"resources": [CARD_LISTING]}


def read_resource(uri: object) -> dict:
	if uri != CARD_URI:
		raise McpError(INVALID_PARAMS, "Unknown resource: {0}".format(uri))
	return {"contents": [card_contents()]}


def tool_definition(tool: Tool) -> dict:
	"""The tool's definition, naming its card when it has one."""
	definition = tool.definition()
	if tool.name in CARD_TOOLS:
		# Hosts built before `ui.resourceUri` read the flat key.
		definition["_meta"] = {"ui": {"resourceUri": CARD_URI}, "ui/resourceUri": CARD_URI}
	return definition
