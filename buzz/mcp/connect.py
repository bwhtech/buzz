import frappe
from frappe import _
from frappe.integrations import oauth2
from frappe.sessions import get_csrf_token
from frappe.utils import comma_and, get_user_display_id
from oauthlib.common import add_params_to_uri
from oauthlib.oauth2 import AccessDeniedError

from buzz.mcp import registry
from buzz.mcp.known_apps import describe_app
from buzz.mcp.token_scope import is_mcp_client
from buzz.permissions import HUMAN_MEMBER_FILTERS, is_unrestricted

CONNECT_ROUTE = "connect-app"


# Replaces Frappe's method of the same name, which guests must reach to be sent to the login page.
# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET", "POST"], rate_limit=None)
def authorize(**kwargs):
	"""Frappe's OAuth authorize step, with Buzz's screen in place of its own for MCP clients.

	Frappe still checks the request and decides whether to ask at all. Other OAuth clients keep
	Frappe's screen, because their tokens are not limited to MCP.
	"""
	result = oauth2.authorize(**kwargs)
	credentials = frappe.flags.oauth_credentials
	if frappe.local.response.get("type") != "page" or not credentials:
		return result
	client = frappe.get_cached_doc("OAuth Client", credentials["client_id"])
	if is_mcp_client(client):
		frappe.local.response["route"] = CONNECT_ROUTE
		frappe.local.response["context"] = connect_context(client, credentials, kwargs)
		# Another site must not frame the page and trick someone into pressing Allow.
		frappe.local.response_headers["X-Frame-Options"] = "DENY"
	return result


def connect_context(client, credentials: dict, request_args: dict) -> dict:
	tools = registry.tools_for_user()
	labels = tool_labels()
	app = describe_app(client.app_name, credentials["redirect_uri"])
	return {
		"client": {
			**app,
			"policy_uri": app_link(client.get("policy_uri"), app),
			"tos_uri": app_link(client.get("tos_uri"), app),
		},
		"account_email": get_user_display_id(frappe.session.user),
		"access": access_summary(tools),
		"tools": [labels.get(tool.name, tool.annotations["title"]) for tool in tools],
		"role_note": role_note(frappe.session.user),
		"allow_url": allow_url(request_args),
		"cancel_url": cancel_url(credentials),
		"oauth_csrf_token": get_csrf_token(),
	}


def app_link(url: str | None, app: dict) -> str | None:
	"""A link the app registered. Anyone can register under a known app's address, so those show none."""
	if app["is_proven"] or not (url or "").startswith(("https://", "http://")):
		return None
	return url


def allow_url(request_args: dict) -> str:
	arguments = oauth2.sanitize_kwargs(dict(request_args))
	arguments.pop("csrf_token", None)
	return "/api/method/frappe.integrations.oauth2.approve?" + oauth2.encode_params(arguments)


def cancel_url(credentials: dict) -> str:
	error = AccessDeniedError(state=credentials.get("state"))
	in_fragment = credentials.get("response_type") != "code"
	return add_params_to_uri(credentials["redirect_uri"], error.twotuples, fragment=in_fragment)


def tool_labels() -> dict[str, str]:
	"""What each tool lets the app do, for the full list."""
	return {
		"get_my_buzz": _("See your events, bookings, tickets and teams"),
		"get_event_view": _("See event details, schedules and reports, and sales if your role allows"),
		"list_event_records": _("See guests, requests and talk proposals"),
		"find_venues": _("Find venues"),
		"manage_event": _(
			"Create, edit and publish events, which emails guests if the date or venue changes"
		),
		"update_schedule": _("Edit the schedule"),
		"manage_ticketing": _("Edit tickets, add-ons and discount codes"),
		"manage_form": _("Edit forms, and open or close them"),
		"review_submissions": _("Approve or decline guests and talks"),
		"send_announcement": _("Email guests, speakers and sponsors"),
	}


def access_summary(tools: tuple) -> list[dict]:
	"""The tools in a few short lines, naming only what this person's tools reach."""
	groups = [
		(
			"see",
			_("See:"),
			{
				"get_my_buzz": [_("your events"), _("bookings")],
				"list_event_records": [_("guests")],
				"get_event_view": [_("event reports")],
			},
		),
		(
			"change",
			_("Change:"),
			{
				"manage_event": [_("events")],
				"manage_ticketing": [_("tickets")],
				"update_schedule": [_("schedules")],
				"manage_form": [_("forms")],
			},
		),
		(
			"contact",
			_("Reach people:"),
			{
				"send_announcement": [_("email guests")],
				"review_submissions": [_("approve or decline requests")],
			},
		),
	]
	names = {tool.name for tool in tools}
	lines = []
	for key, title, phrases in groups:
		if reached := [phrase for name in phrases if name in names for phrase in phrases[name]]:
			lines.append({"key": key, "title": title, "text": comma_and(reached, add_quotes=False)})
	return lines


def role_note(user: str) -> str | None:
	"""Names the role only when one team role is all the access this person has."""
	memberships = frappe.get_all(
		"Buzz Team Membership",
		filters={**HUMAN_MEMBER_FILTERS, "user": user},
		fields=["team_role", "team.team_name as team_name"],
		limit=2,
	)
	collaborates = frappe.db.exists("Buzz Event Collaborator", {"user": user, "status": "Accepted"})
	if len(memberships) != 1 or collaborates or is_unrestricted(user):
		return None
	return _("It uses your role: {0}, {1}.").format(_(memberships[0].team_role), memberships[0].team_name)
