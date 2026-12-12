"""Cards that MCP Apps hosts draw inline for a tool's result.

Each card is one self-contained HTML file in `buzz/mcp/cards/`. A tool names its card in
`_meta.ui.resourceUri`; the host reads the card with `resources/read` and sends it the tool's
result. Hosts without MCP Apps ignore `_meta` and show the text result.
"""

import functools
from dataclasses import dataclass
from pathlib import Path

import frappe
from frappe.mcp.protocol import INVALID_PARAMS, McpError
from frappe.mcp.tools import Tool

UI_EXTENSION = "io.modelcontextprotocol/ui"
UI_MIME_TYPE = "text/html;profile=mcp-app"
CARDS_FOLDER = Path(__file__).parent / "cards"


@dataclass(frozen=True)
class Card:
	slug: str
	name: str
	description: str
	tools: tuple[str, ...]

	@property
	def uri(self) -> str:
		return f"ui://buzz/{self.slug}.html"

	def listing(self) -> dict:
		return {"uri": self.uri, "name": self.name, "description": self.description, "mimeType": UI_MIME_TYPE}

	def contents(self) -> dict:
		# Developer mode skips the cache so rebuilt cards show without a restart.
		read = _read_card_html.__wrapped__ if frappe.conf.developer_mode else _read_card_html
		html = read(self.slug)
		# Cards inline their fonts, images and scripts, so the host's default CSP is enough.
		return {
			"uri": self.uri,
			"mimeType": UI_MIME_TYPE,
			"text": html,
			"_meta": {"ui": {"prefersBorder": False}},
		}


CARDS = (
	Card(
		slug="event",
		name="Event",
		description="An event's date, venue, team and ticket tiers, with a Publish button while it is a draft.",
		tools=("create_event", "get_event", "update_event"),
	),
	Card(
		slug="tickets",
		name="Tickets and coupons",
		description="An event's ticket tiers with prices and sales, and its coupons.",
		tools=(
			"list_ticket_types",
			"create_ticket_type",
			"update_ticket_type",
			"list_event_coupons",
			"create_coupon",
			"update_coupon",
		),
	),
	Card(
		slug="form",
		name="Form",
		description="A form's questions and whether it is open.",
		tools=(
			"get_form",
			"add_form_field",
			"update_form_field",
			"remove_form_field",
			"set_form_state",
			"update_form_settings",
		),
	),
	Card(
		slug="announcement",
		name="Announcement",
		description="An announcement's audience, recipient count and draft, with a Send button.",
		tools=("count_announcement_recipients", "send_event_announcement"),
	),
	Card(
		slug="sales",
		name="Sales",
		description="Tickets sold and money collected, per day and per tier, or attendees by one answer.",
		tools=("get_sales_summary", "get_registration_trend", "get_registration_breakdown"),
	),
	Card(
		slug="sponsors",
		name="Sponsors",
		description="An event's sponsorship enquiries, or the payment link for one.",
		tools=("list_sponsorship_enquiries", "create_sponsorship_payment_link"),
	),
)
CARD_FOR_TOOL = {tool: card for card in CARDS for tool in card.tools}
CARD_BY_URI = {card.uri: card for card in CARDS}


@functools.lru_cache(maxsize=len(CARDS))
def _read_card_html(slug: str) -> str:
	return (CARDS_FOLDER / f"{slug}.html").read_text(encoding="utf-8")


def list_resources() -> dict:
	return {"resources": [card.listing() for card in CARDS]}


def read_resource(uri: object) -> dict:
	if not isinstance(uri, str) or uri not in CARD_BY_URI:
		raise McpError(INVALID_PARAMS, "Unknown resource: {0}".format(uri))
	return {"contents": [CARD_BY_URI[uri].contents()]}


def tool_definition(tool: Tool) -> dict:
	"""The tool's definition, naming its card when it has one."""
	definition = tool.definition()
	card = CARD_FOR_TOOL.get(tool.name)
	if card:
		# Hosts built before `ui.resourceUri` read the flat key.
		definition["_meta"] = {"ui": {"resourceUri": card.uri}, "ui/resourceUri": card.uri}
	return definition
