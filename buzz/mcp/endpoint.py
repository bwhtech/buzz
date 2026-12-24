import frappe
from frappe.integrations.oauth2 import (
	_get_protected_resource_metadata,
	get_resource_url,
	is_oauth_metadata_enabled,
)
from frappe.mcp.transport import RequestContext, json_response
from frappe.rate_limiter import rate_limit
from werkzeug.exceptions import NotFound
from werkzeug.wrappers import Request, Response

from buzz.mcp.server import McpServer
from buzz.mcp.token_scope import METHOD_PREFIXES

NO_LIMIT = 10**9
HANDLE_PATHS = {f"{prefix}/buzz.mcp.endpoint.handle" for prefix in METHOD_PREFIXES}


def requests_per_minute() -> int:
	return frappe.db.get_single_value("Buzz Settings", "mcp_requests_per_minute") or NO_LIMIT


# Guests must reach the endpoint to get the 401 that starts an MCP client's OAuth flow.
# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET", "POST", "DELETE"])
@rate_limit(endpoint="buzz.mcp.endpoint.handle", limit=requests_per_minute, seconds=60, user_based=True)
def handle() -> Response:
	if not frappe.get_system_settings("enable_mcp"):
		raise NotFound
	frappe.local.mcp_request = RequestContext()
	return McpServer(frappe.request).respond()


# MCP clients read this before signing in, to find where to authorize.
# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET"], rate_limit=None)
def resource_metadata() -> Response:
	"""Frappe's protected resource metadata, with `resource` set to this endpoint as clients require."""
	if not frappe.get_system_settings("enable_mcp") or not is_oauth_metadata_enabled("resource"):
		raise NotFound
	return json_response({**_get_protected_resource_metadata(), "resource": sibling_method_url("handle")})


def point_to_resource_metadata(response: Response, request: Request) -> None:
	"""Replaces Frappe's site-wide header; after_request also covers the expired-token 401 raised before `handle`."""
	if response.status_code in (401, 403) and request.path in HANDLE_PATHS:
		url = sibling_method_url("resource_metadata")
		frappe.local.response_headers["WWW-Authenticate"] = f'Bearer resource_metadata="{url}"'


def sibling_method_url(method: str) -> str:
	"""This request's URL with its method swapped, so v1 and v2 requests each name their own path."""
	module_path = frappe.request.path.rsplit(".", 1)[0]
	return f"{get_resource_url()}{module_path}.{method}"
