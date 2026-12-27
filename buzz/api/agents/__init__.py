"""The AI agents the session user has connected to Buzz over MCP."""

import frappe

from buzz.api.agents.schemas import AgentAccess
from buzz.api.agents.services import AgentConnections


@frappe.whitelist()
def get_agent_access() -> AgentAccess:
	return AgentConnections(frappe.session.user).access()


@frappe.whitelist(methods=["POST"])
def disconnect_agent(name: str) -> None:
	"""Signs the agent out of the user's account. Disconnecting twice is a no-op."""
	AgentConnections(frappe.session.user).disconnect(name)
