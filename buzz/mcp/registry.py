from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import frappe
from frappe.mcp.protocol import INVALID_PARAMS, METHOD_NOT_FOUND, McpError
from frappe.mcp.tools import Tool
from frappe.permissions import SYSTEM_USER_ROLE
from werkzeug.wrappers import Request

from buzz.mcp.tools.my import ATTENDEE_TOOLS
from buzz.permissions import EDIT, SECTIONS, WRITE_ROLES, is_unrestricted, my_team_names

# A write tool is listed to whoever edits one of its sections on some event; the tool
# still checks the event it is called on.
WRITE_TOOL_SECTIONS = {
	"manage_event": frozenset({"details"}),
	"update_schedule": frozenset({"talks"}),
	"manage_ticketing": frozenset({"ticketing"}),
	"manage_form": frozenset({"guests", "talks", "sponsors", "ticketing"}),
	"review_submissions": frozenset({"guests", "talks"}),
	"send_announcement": frozenset({"communications"}),
}
TOOLSETS = {
	"events": frozenset({"manage_event", "update_schedule"}),
	"ticketing": frozenset({"manage_ticketing"}),
	"forms": frozenset({"manage_form", "review_submissions"}),
	"comms": frozenset({"send_announcement"}),
}
BOOLEAN_VALUES = {"": True, "1": True, "true": True, "yes": True, "0": False, "false": False, "no": False}


@dataclass(frozen=True)
class Narrowing:
	"""What the client asked to leave out through the endpoint URL. It never adds a tool."""

	read_only: bool = False
	toolsets: frozenset[str] | None = None

	@classmethod
	def from_request(cls, request: Request) -> "Narrowing":
		# A typo must not fall back to every write tool, so anything unclear is refused.
		read_only = BOOLEAN_VALUES.get(single_arg(request, "read_only", "false").strip().lower())
		if read_only is None:
			raise invalid_params("read_only must be true or false")
		requested = single_arg(request, "toolsets", None)
		if requested is None:
			return cls(read_only=read_only)
		toolsets = frozenset(name.strip().lower() for name in requested.split(",") if name.strip())
		if not toolsets:
			raise invalid_params("toolsets is empty. Use {0}".format(", ".join(TOOLSETS)))
		if unknown := toolsets - TOOLSETS.keys():
			raise invalid_params(
				"Unknown toolsets: {0}. Use {1}".format(", ".join(sorted(unknown)), ", ".join(TOOLSETS))
			)
		return cls(read_only=read_only, toolsets=toolsets)

	def allows(self, tool_name: str) -> bool:
		if tool_name not in WRITE_TOOL_SECTIONS:
			return True
		if self.read_only:
			return False
		return self.toolsets is None or any(tool_name in TOOLSETS[name] for name in self.toolsets)


def single_arg(request: Request, name: str, default: str | None) -> str | None:
	values = request.args.getlist(name)
	if len(values) > 1:
		raise invalid_params("Pass {0} once".format(name))
	return values[0] if values else default


def invalid_params(message: str) -> McpError:
	return McpError(INVALID_PARAMS, message, status=400)


@contextmanager
def narrowed(narrowing: Narrowing) -> Iterator[None]:
	"""Lets a tool see the request's narrowing, so its card hides buttons for unlisted tools."""
	frappe.local.mcp_narrowing = narrowing
	try:
		yield
	finally:
		frappe.local.mcp_narrowing = None


def lists_tool(name: str) -> bool:
	"""Whether the MCP request being served lists this tool; outside a tool call, every tool."""
	return (getattr(frappe.local, "mcp_narrowing", None) or Narrowing()).allows(name)


def tools_for_user(narrowing: Narrowing | None = None) -> tuple[Tool, ...]:
	"""Everyone gets get_my_buzz; organizers get read views/records, and editors the write tools of their sections."""
	user = frappe.session.user
	if not runs_events(user):
		return ATTENDEE_TOOLS
	sections = editable_sections(user)
	writes = tuple(tool for tool in organizer_write_tools() if WRITE_TOOL_SECTIONS[tool.name] & sections)
	tools = ATTENDEE_TOOLS + organizer_read_tools() + writes
	if narrowing is None:
		return tools
	return tuple(tool for tool in tools if narrowing.allows(tool.name))


def all_tools() -> tuple[Tool, ...]:
	return ATTENDEE_TOOLS + organizer_read_tools() + organizer_write_tools()


def organizer_read_tools() -> tuple[Tool, ...]:
	from buzz.mcp.tools.read import ORGANIZER_READ_TOOLS

	return ORGANIZER_READ_TOOLS


def organizer_write_tools() -> tuple[Tool, ...]:
	from buzz.mcp.tools.actions import ACTION_WRITE_TOOLS
	from buzz.mcp.tools.events import EVENT_WRITE_TOOLS
	from buzz.mcp.tools.forms import FORM_WRITE_TOOLS

	return EVENT_WRITE_TOOLS + FORM_WRITE_TOOLS + ACTION_WRITE_TOOLS


def runs_events(user: str) -> bool:
	# Organizers are mostly Website Users, so the role alone does not find them.
	return (
		SYSTEM_USER_ROLE in frappe.get_roles(user)
		or bool(my_team_names(user))
		or bool(frappe.db.exists("Buzz Event Collaborator", {"user": user, "status": "Accepted"}))
	)


def editable_sections(user: str) -> frozenset[str]:
	"""Sections the user can edit on at least one event."""
	membership = {"user": user, "enabled": 1, "team_role": ["in", list(WRITE_ROLES)]}
	if is_unrestricted(user) or frappe.db.exists("Buzz Team Membership", membership):
		return frozenset(SECTIONS)
	collaborator = frappe.qb.DocType("Buzz Event Collaborator")
	rows = (
		frappe.qb.from_(collaborator)
		.select(*(collaborator[f"{section}_access"] for section in SECTIONS))
		.where((collaborator.user == user) & (collaborator.status == "Accepted"))
		.run(as_dict=True)
	)
	return frozenset(section for row in rows for section in SECTIONS if row[f"{section}_access"] == EDIT)


def find_tool(name: object, narrowing: Narrowing | None = None) -> Tool:
	tool = next((tool for tool in tools_for_user(narrowing) if tool.name == name), None)
	if tool is None:
		raise McpError(METHOD_NOT_FOUND, "Unknown tool: {0}".format(name), status=404)
	return tool
