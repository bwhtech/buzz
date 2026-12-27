from collections import Counter

import frappe
from frappe.utils import get_url

from buzz.api.agents.schemas import AgentAccess, ConnectedAgent
from buzz.mcp.known_apps import app_named
from buzz.mcp.token_scope import MCP_ENDPOINT, is_mcp_client

SERVER_PATH = f"/api/v2/method/{MCP_ENDPOINT}"
TOKEN = "OAuth Bearer Token"
APPROVAL = "OAuth Authorization Code"


class AgentConnections:
	"""The agents one user has signed in to the Buzz MCP server.

	A sign-in is an active bearer token of an MCP client. Its expiry is ignored: only the
	access token expires, and the agent renews it with the refresh token on the same row.
	"""

	def __init__(self, user: str):
		self.user = user

	def access(self) -> AgentAccess:
		enabled = bool(frappe.get_system_settings("enable_mcp"))
		return AgentAccess(
			enabled=enabled,
			server_url=get_url(SERVER_PATH),
			agents=self.agents() if enabled else [],
		)

	def agents(self) -> list[ConnectedAgent]:
		installs = Counter(self.client_names(TOKEN, self.active).values())
		return [
			ConnectedAgent(name=name, installs=count, logo=known.logo if (known := app_named(name)) else None)
			for name, count in sorted(installs.items(), key=lambda item: item[0].casefold())
		]

	def disconnect(self, name: str) -> None:
		"""Revokes every sign-in under the name, which stops renewal as well as access."""
		# The agent can still trade an approval it has not used yet for a new token.
		self.revoke(name, APPROVAL, {"user": self.user, "validity": "Valid"}, {"validity": "Invalid"})
		self.revoke(name, TOKEN, self.active, {"status": "Revoked"})

	def revoke(self, name: str, doctype: str, filters: dict, values: dict) -> None:
		names = self.client_names(doctype, filters)
		clients = [client for client, app_name in names.items() if app_name == name]
		if clients:
			frappe.db.set_value(doctype, {**filters, "client": ("in", clients)}, values)

	def client_names(self, doctype: str, filters: dict) -> dict[str, str]:
		"""The app name of each MCP client that has a matching sign-in or approval."""
		client_ids = frappe.get_all(doctype, filters=filters, pluck="client", distinct=True)
		if not client_ids:
			return {}
		fields = ["name", "app_name", "owner"]
		if frappe.get_meta("OAuth Client").has_field("is_dynamic_client"):  # Not in Frappe 16.
			fields.append("is_dynamic_client")
		clients = frappe.get_all("OAuth Client", filters={"name": ("in", client_ids)}, fields=fields)
		return {client.name: client.app_name for client in clients if is_mcp_client(client)}

	@property
	def active(self) -> dict[str, str]:
		return {"user": self.user, "status": "Active"}
