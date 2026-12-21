import json
from unittest.mock import patch

import frappe
from frappe.mcp.tools import success_result
from frappe.tests import IntegrationTestCase
from frappe.tests.test_api import make_request
from frappe.utils import get_test_client

from buzz.api.exceptions import NotPermitted
from buzz.mcp.registry import all_tools
from buzz.tests.base_test_cases import TeamPermissionTestCase
from buzz.tests.factories import (
	BuzzEventCollaboratorFactory,
	EventBookingFactory,
	EventTicketFactory,
	EventTicketTypeFactory,
	OAuthBearerTokenFactory,
	UserFactory,
)

ENDPOINT = "/api/v2/method/buzz.mcp.endpoint.handle"
REFUSED_ERRORS = (frappe.PermissionError, frappe.DoesNotExistError, NotPermitted)


class McpTestCase(IntegrationTestCase):
	"""Sends MCP requests over HTTP with an OAuth bearer token, as a real MCP client does.

	The test client runs on another database connection, so fixtures are committed and
	removed in cleanup.
	"""

	def setUp(self):
		super().setUp()
		self.set_system_settings(enable_mcp=1)
		self.set_buzz_settings(mcp_requests_per_minute=0, mcp_calls_per_hour=0, mcp_calls_per_day=0)

	def set_buzz_settings(self, **values):
		self.set_single_settings("Buzz Settings", **values)

	def set_system_settings(self, **values):
		self.set_single_settings("System Settings", **values)

	def set_single_settings(self, doctype: str, **values):
		original = {field: frappe.db.get_single_value(doctype, field) for field in values}
		self.write_single_settings(doctype, values)
		self.addCleanup(self.write_single_settings, doctype, original)

	def write_single_settings(self, doctype: str, values: dict):
		frappe.db.set_single_value(doctype, values)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- settings are read by the test client's connection
		frappe.clear_document_cache(doctype, doctype)
		frappe.client_cache.delete_value(frappe.get_document_cache_key(doctype, doctype))
		if doctype == "System Settings":
			frappe.local.system_settings = None

	def bearer_for(self, user: str, **token_overrides) -> str:
		access_token = frappe.generate_hash()
		token = OAuthBearerTokenFactory.create(user=user, access_token=access_token, **token_overrides)
		self.addCleanup(self.delete_committed, "OAuth Bearer Token", token.name)
		self.addCleanup(self.delete_committed, "OAuth Client", token.client)
		return f"Bearer {access_token}"

	def website_user(self, email: str) -> str:
		return UserFactory.create_once(email).name

	def fresh_user(self) -> str:
		"""Rate and quota counters are per user, so a test that counts needs a user of its own."""
		user = UserFactory.create(flags={"ignore_permissions": True}).name
		self.addCleanup(self.delete_committed, "User", user)
		return user

	def delete_committed(self, doctype: str, name: str):
		frappe.delete_doc_if_exists(doctype, name, force=True)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- fixture cleanup for the test client's connection

	def delete_committed_event(self, team: str, event: str):
		"""Removes an event and its team that a test committed so the HTTP client could see them."""
		for doctype in ("Buzz Form", "Buzz Event Collaborator"):
			for name in frappe.get_all(doctype, filters={"event": event}, pluck="name"):
				frappe.delete_doc(doctype, name, force=True)
		frappe.delete_doc_if_exists("Buzz Event", event, force=True)
		for host in frappe.get_all("Event Host", filters={"team": team}, pluck="name"):
			frappe.delete_doc("Event Host", host, force=True)
		frappe.delete_doc_if_exists("Buzz Team Settings", team, force=True)
		for member in frappe.get_all("Buzz Team Membership", filters={"team": team}, pluck="name"):
			frappe.delete_doc("Buzz Team Membership", member, force=True, ignore_on_trash=True)
		frappe.delete_doc_if_exists("Buzz Team", team, force=True)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- removes committed HTTP fixture tree

	def post(
		self, payload=None, *, authorization=None, headers=None, method="POST", path=ENDPOINT, body=None
	):
		request_headers = {"Content-Type": "application/json", "Accept": "application/json"}
		if authorization:
			request_headers["Authorization"] = authorization
		request_headers.update(headers or {})
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the test client reads committed fixtures
		try:
			return make_request(
				get_test_client(use_cookies=False).open,
				args=(),
				kwargs={
					"path": path,
					"method": method,
					"headers": request_headers,
					"data": body if body is not None else json.dumps(payload),
				},
				site=frappe.local.site,
			)
		finally:
			frappe.db.rollback()

	def rpc(self, method: str, params: dict | None = None, **kwargs):
		payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
		return self.post(payload, **kwargs)

	def call_tool(self, name: str, arguments: dict | None = None, **kwargs) -> dict:
		response = self.rpc("tools/call", {"name": name, "arguments": arguments or {}}, **kwargs)
		return response.json["result"]


class McpToolTestCase(TeamPermissionTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.collaborator = BuzzEventCollaboratorFactory.create("accepted", event=cls.event_a).user
		cls.booker_email = "mcp-booker@example.com"
		cls.booker = UserFactory.create_once(cls.booker_email).name
		cls.stranger = UserFactory.create_once("mcp-stranger@example.com").name
		cls.booking = EventBookingFactory.create(event=cls.event_a, user=cls.booker).name
		cls.ticket = EventTicketFactory.create(
			"submitted", event=cls.event_a, booking=cls.booking, attendee_email=cls.booker_email
		).name
		cls.ticket_type = EventTicketTypeFactory.create(event=cls.event_a).name

	def setUp(self):
		super().setUp()
		# Approving commits to switch isolation level, which would end the test's rollback.
		self.enterContext(patch("buzz.api.booking.requests.start_capacity_transaction"))
		self.enterContext(patch("frappe.sendmail"))  # CI has no outgoing Email Account.

	def request(self, request_type: str = "Approval", **overrides) -> str:
		status = "Requested" if request_type == "Approval" else "Waitlisted"
		attendee = {"ticket_type": self.ticket_type, "first_name": "Guest", "email": self.booker_email}
		return EventBookingFactory.create(
			event=self.event_a,
			status=status,
			request_type=request_type,
			attendees=overrides.pop("attendees", [attendee]),
			**overrides,
		).name

	def call(self, user: str, tool_name: str, /, **arguments):
		tool = next(tool for tool in all_tools() if tool.name == tool_name)
		with self.set_user(user):
			validated = tool.arguments.model_validate(arguments)
			return success_result(tool.handler(**validated.model_dump()))["structuredContent"]
