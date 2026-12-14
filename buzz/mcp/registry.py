import frappe
from frappe.mcp.protocol import METHOD_NOT_FOUND, McpError
from frappe.mcp.tools import Tool
from frappe.permissions import SYSTEM_USER_ROLE
from frappe.query_builder import Criterion

from buzz.mcp.tools.attendee import ATTENDEE_TOOLS
from buzz.permissions import EDIT, SECTIONS, WRITE_ROLES, my_team_names


def tools_for_user() -> tuple[Tool, ...]:
	"""Everyone gets the attendee tools; organizers get the read tools, and editors the write tools.

	Sponsorship applicants also get the tool that pays for their own enquiry.
	"""
	user = frappe.session.user
	if can_write_events(user):
		return all_tools()
	tools = ATTENDEE_TOOLS + organizer_read_tools() if runs_events(user) else ATTENDEE_TOOLS
	return tools + applicant_tools() if has_sponsorship_enquiry(user) else tools


def all_tools() -> tuple[Tool, ...]:
	return ATTENDEE_TOOLS + organizer_read_tools() + organizer_write_tools() + applicant_tools()


def applicant_tools() -> tuple[Tool, ...]:
	from buzz.mcp.tools.sponsors import APPLICANT_TOOLS

	return APPLICANT_TOOLS


def has_sponsorship_enquiry(user: str) -> bool:
	return bool(frappe.db.exists("Sponsorship Enquiry", {"owner": user}))


def organizer_read_tools() -> tuple[Tool, ...]:
	from buzz.mcp.tools.organizer import ORGANIZER_READ_TOOLS

	return ORGANIZER_READ_TOOLS


def organizer_write_tools() -> tuple[Tool, ...]:
	from buzz.mcp.tools.communications import COMMUNICATION_WRITE_TOOLS
	from buzz.mcp.tools.coupons import COUPON_WRITE_TOOLS
	from buzz.mcp.tools.events import EVENT_WRITE_TOOLS
	from buzz.mcp.tools.forms import FORM_WRITE_TOOLS
	from buzz.mcp.tools.guests import GUEST_WRITE_TOOLS
	from buzz.mcp.tools.proposals import PROPOSAL_WRITE_TOOLS
	from buzz.mcp.tools.venues import VENUE_WRITE_TOOLS

	return (
		EVENT_WRITE_TOOLS
		+ FORM_WRITE_TOOLS
		+ GUEST_WRITE_TOOLS
		+ PROPOSAL_WRITE_TOOLS
		+ COMMUNICATION_WRITE_TOOLS
		+ VENUE_WRITE_TOOLS
		+ COUPON_WRITE_TOOLS
	)


def runs_events(user: str) -> bool:
	# Organizers are mostly Website Users, so the role alone does not find them.
	return (
		SYSTEM_USER_ROLE in frappe.get_roles(user)
		or bool(my_team_names(user))
		or bool(frappe.db.exists("Buzz Event Collaborator", {"user": user, "status": "Accepted"}))
	)


def can_write_events(user: str) -> bool:
	"""Write tools are listed to anyone who can edit some event; each tool checks the event itself."""
	membership = {"user": user, "enabled": 1, "team_role": ["in", list(WRITE_ROLES)]}
	return (
		SYSTEM_USER_ROLE in frappe.get_roles(user)
		or bool(frappe.db.exists("Buzz Team Membership", membership))
		or edits_any_section(user)
	)


def edits_any_section(user: str) -> bool:
	collaborator = frappe.qb.DocType("Buzz Event Collaborator")
	edits = [collaborator[f"{section}_access"] == EDIT for section in SECTIONS]
	query = (
		frappe.qb.from_(collaborator)
		.select(collaborator.name)
		.where((collaborator.user == user) & (collaborator.status == "Accepted"))
		.where(Criterion.any(edits))
		.limit(1)
	)
	return bool(query.run())


def find_tool(name: object) -> Tool:
	tool = next((tool for tool in tools_for_user() if tool.name == name), None)
	if tool is None:
		raise McpError(METHOD_NOT_FOUND, "Unknown tool: {0}".format(name), status=404)
	return tool
