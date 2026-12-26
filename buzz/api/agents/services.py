from collections import Counter

import frappe
from frappe.utils import get_url

from buzz.api.agents.schemas import AgentAccess, ConnectedAgent
from buzz.mcp.token_scope import is_mcp_client

SERVER_PATH = "/api/v2/method/buzz.mcp.endpoint.handle"
TOKEN = "OAuth Bearer Token"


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
		installs = Counter(self.client_names().values())
		return [
			ConnectedAgent(name=name, installs=count)
			for name, count in sorted(installs.items(), key=lambda item: item[0].casefold())
		]

	def disconnect(self, name: str) -> None:
		"""Revokes every sign-in under the name, which stops renewal as well as access."""
		clients = [client for client, app_name in self.client_names().items() if app_name == name]
		if clients:
			frappe.db.set_value(TOKEN, {**self.active, "client": ("in", clients)}, "status", "Revoked")

	def client_names(self) -> dict[str, str]:
		signed_in = frappe.get_all(TOKEN, filters=self.active, pluck="client", distinct=True)
		if not signed_in:
			return {}
		clients = frappe.get_all("OAuth Client", filters={"name": ("in", signed_in)}, fields=["*"])
		return {client.name: client.app_name for client in clients if is_mcp_client(client)}

	@property
	def active(self) -> dict[str, str]:
		return {"user": self.user, "status": "Active"}
