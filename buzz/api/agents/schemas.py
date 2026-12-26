from buzz.api.schemas import APIResponse


class ConnectedAgent(APIResponse):
	# What the app called itself when it registered. Nothing verifies it.
	name: str
	# Separate registrations under this name, such as the same app on two computers.
	installs: int


class AgentAccess(APIResponse):
	# False when the site has MCP turned off, so clients offer nothing to connect to.
	enabled: bool
	server_url: str
	agents: list[ConnectedAgent]
