import frappe
from pydantic import ValidationError

from buzz.events.doctype.buzz_form.form_types import REGISTRATION_FORM_DOCTYPE, event_form
from buzz.mcp.registry import all_tools, tools_for_user
from buzz.mcp.tools.my import ATTENDEE_TOOLS
from buzz.mcp.tools.read import ORGANIZER_READ_TOOLS
from buzz.mcp.ui_resources import tool_definition
from buzz.tests.factories import (
	BuzzCouponCodeFactory,
	BuzzEventCollaboratorFactory,
	BuzzTeamMembershipFactory,
	TalkProposalFactory,
	TicketAddOnFactory,
)
from buzz.tests.mcp_test_case import REFUSED_ERRORS, McpToolTestCase

# The argument that picks what a tool does, for tools that do more than one thing.
DISCRIMINATORS = ("action", "view", "resource", "kind")

# The collaborator holds View on the event's details and guests, nothing else.
MATRIX = """
variant                                 owner  collaborator  other_organizer  booker  stranger
get_my_buzz:events                      yes    yes           yes              yes     yes
get_my_buzz:bookings                    yes    yes           yes              yes     yes
get_my_buzz:booking                     no     no            no               yes     no
get_my_buzz:ticket                      no     no            no               yes     no
get_my_buzz:teams                       yes    yes           yes              yes     yes
get_event_view:overview                 yes    yes           no               no      no
get_event_view:tickets                  yes    no            no               no      no
get_event_view:coupons                  yes    no            no               no      no
get_event_view:schedule                 yes    no            no               no      no
get_event_view:form_by_id               yes    yes           no               no      no
get_event_view:form_by_type             yes    yes           no               no      no
get_event_view:sales                    yes    no            no               no      no
get_event_view:trend                    yes    yes           no               no      no
get_event_view:breakdown                yes    yes           no               no      no
get_event_view:sponsors                 yes    no            no               no      no
get_event_view:announcement_preview     yes    no            no               no      no
list_event_records:guests               yes    yes           no               no      no
list_event_records:guest                yes    yes           no               no      no
list_event_records:approval_requests    yes    no            no               no      no
list_event_records:waitlist_requests    yes    no            no               no      no
list_event_records:proposals            yes    no            no               no      no
list_event_records:forms                yes    yes           no               no      no
find_venues                             yes    no            no               no      no
manage_event:create                     yes    no            no               no      no
manage_event:update                     yes    no            no               no      no
manage_event:create_venue               yes    no            no               no      no
update_schedule                         yes    no            no               no      no
manage_ticketing:create_ticket          yes    no            no               no      no
manage_ticketing:update_ticket          yes    no            no               no      no
manage_ticketing:create_coupon          yes    no            no               no      no
manage_ticketing:update_coupon          yes    no            no               no      no
manage_ticketing:create_add_on          yes    no            no               no      no
manage_ticketing:update_add_on          yes    no            no               no      no
manage_form:set_state                   yes    no            no               no      no
manage_form:add_field                   yes    no            no               no      no
manage_form:update_field                yes    no            no               no      no
manage_form:remove_field                yes    no            no               no      no
review_submissions:approve_request      yes    no            no               no      no
review_submissions:decline_request      yes    no            no               no      no
review_submissions:accept_proposal      yes    no            no               no      no
review_submissions:reject_proposal      yes    no            no               no      no
send_announcement:send                  yes    no            no               no      no
"""


def parse_matrix(table: str) -> dict[str, dict[str, bool]]:
	header, *rows = (line.split() for line in table.strip().splitlines())
	personas = header[1:]
	return {row[0]: dict(zip(personas, (cell == "yes" for cell in row[1:]), strict=True)) for row in rows}


class TestPermissionMatrix(McpToolTestCase):
	def personas(self) -> dict[str, str]:
		return {
			"owner": self.alice,
			"collaborator": self.collaborator,
			"other_organizer": self.bob,
			"booker": self.booker,
			"stranger": self.stranger,
		}

	def cases(self) -> dict[str, tuple[str, dict]]:
		event = str(self.event_a)
		registration = event_form(event, REGISTRATION_FORM_DOCTYPE)
		registration.append(
			"questions", {"label": "Removable", "fieldname": "removable", "fieldtype": "Data"}
		)
		registration.append(
			"questions", {"label": "Company", "fieldname": "company", "fieldtype": "Data", "enabled": 1}
		)
		registration.save()
		form = registration.name
		coupon = BuzzCouponCodeFactory.create(event=event, code="EDITME").name
		add_on = TicketAddOnFactory.create(event=event).name
		return {
			"get_my_buzz:events": ("get_my_buzz", {"resource": "events"}),
			"get_my_buzz:bookings": ("get_my_buzz", {"resource": "bookings"}),
			"get_my_buzz:booking": ("get_my_buzz", {"resource": "booking", "id": self.booking}),
			"get_my_buzz:ticket": ("get_my_buzz", {"resource": "ticket", "id": self.ticket}),
			"get_my_buzz:teams": ("get_my_buzz", {"resource": "teams"}),
			"get_event_view:overview": ("get_event_view", {"event": event, "view": "overview"}),
			"get_event_view:tickets": ("get_event_view", {"event": event, "view": "tickets"}),
			"get_event_view:coupons": ("get_event_view", {"event": event, "view": "coupons"}),
			"get_event_view:schedule": ("get_event_view", {"event": event, "view": "schedule"}),
			"get_event_view:form_by_id": ("get_event_view", {"event": event, "view": "form", "form": form}),
			"get_event_view:form_by_type": (
				"get_event_view",
				{"event": event, "view": "form", "form_type": "registration"},
			),
			"get_event_view:sales": ("get_event_view", {"event": event, "view": "sales"}),
			"get_event_view:trend": ("get_event_view", {"event": event, "view": "trend"}),
			"get_event_view:breakdown": (
				"get_event_view",
				{"event": event, "view": "breakdown", "question": "company"},
			),
			"get_event_view:sponsors": ("get_event_view", {"event": event, "view": "sponsors"}),
			"get_event_view:announcement_preview": (
				"get_event_view",
				{"event": event, "view": "announcement_preview", "audience": "Guests"},
			),
			"list_event_records:guests": ("list_event_records", {"event": event, "resource": "guests"}),
			"list_event_records:guest": (
				"list_event_records",
				{"event": event, "resource": "guest", "id": self.ticket},
			),
			"list_event_records:approval_requests": (
				"list_event_records",
				{"event": event, "resource": "approval_requests"},
			),
			"list_event_records:waitlist_requests": (
				"list_event_records",
				{"event": event, "resource": "waitlist_requests"},
			),
			"list_event_records:proposals": ("list_event_records", {"event": event, "resource": "proposals"}),
			"list_event_records:forms": ("list_event_records", {"event": event, "resource": "forms"}),
			"find_venues": ("find_venues", {"team": self.team_a}),
			"manage_event:create": (
				"manage_event",
				{"action": "create", "team": self.team_a, "title": "Matrix Event"},
			),
			"manage_event:update": ("manage_event", {"action": "update", "event": event, "title": "Renamed"}),
			"manage_event:create_venue": (
				"manage_event",
				{
					"action": "create_venue",
					"team": self.team_a,
					"new_venue": {"venue_name": "Matrix Hall", "address": "1 Main St"},
				},
			),
			"update_schedule": ("update_schedule", {"event": event, "is_published": False}),
			"manage_ticketing:create_ticket": (
				"manage_ticketing",
				{"action": "create_ticket", "event": event, "ticket": {"title": "Matrix Tier"}},
			),
			"manage_ticketing:update_ticket": (
				"manage_ticketing",
				{
					"action": "update_ticket",
					"ticket_type": self.ticket_type,
					"ticket": {"title": "Renamed Tier"},
				},
			),
			"manage_ticketing:create_coupon": (
				"manage_ticketing",
				{
					"action": "create_coupon",
					"event": event,
					"coupon_data": {"code": "MATRIX10", "discount_percentage": 10},
				},
			),
			"manage_ticketing:update_coupon": (
				"manage_ticketing",
				{"action": "update_coupon", "coupon": coupon, "coupon_data": {"enabled": False}},
			),
			"manage_ticketing:create_add_on": (
				"manage_ticketing",
				{
					"action": "create_add_on",
					"event": event,
					"add_on_data": {"title": "Matrix Hoodie"},
				},
			),
			"manage_ticketing:update_add_on": (
				"manage_ticketing",
				{
					"action": "update_add_on",
					"add_on": add_on,
					"add_on_data": {"enabled": False},
				},
			),
			"manage_form:set_state": (
				"manage_form",
				{"action": "set_state", "event": event, "form_type": "sponsorship", "closed": True},
			),
			"manage_form:add_field": (
				"manage_form",
				{"action": "add_field", "form": form, "field": {"label": "Company", "fieldtype": "Data"}},
			),
			"manage_form:update_field": (
				"manage_form",
				{
					"action": "update_field",
					"form": form,
					"field": {"fieldname": "buyer_phone", "label": "Mobile"},
				},
			),
			"manage_form:remove_field": (
				"manage_form",
				{"action": "remove_field", "form": form, "field": {"fieldname": "removable"}},
			),
			"review_submissions:approve_request": (
				"review_submissions",
				{"kind": "registration_request", "id": self.request(), "decision": "approve"},
			),
			"review_submissions:decline_request": (
				"review_submissions",
				{"kind": "registration_request", "id": self.request(), "decision": "decline"},
			),
			"review_submissions:accept_proposal": (
				"review_submissions",
				{
					"kind": "proposal",
					"id": TalkProposalFactory.create(event=event).name,
					"decision": "approve",
				},
			),
			"review_submissions:reject_proposal": (
				"review_submissions",
				{
					"kind": "proposal",
					"id": TalkProposalFactory.create(event=event).name,
					"decision": "decline",
				},
			),
			"send_announcement:send": (
				"send_announcement",
				{
					"event": event,
					"audience": "Guests",
					"subject": "Hello",
					"message": "Doors open at 9",
					"expected_recipient_count": 1,
				},
			),
		}

	def test_every_tool_is_covered_in_the_matrix(self):
		tools_in_matrix = {variant.split(":", 1)[0] for variant in parse_matrix(MATRIX)}
		self.assertEqual(tools_in_matrix, {tool.name for tool in all_tools()})

	def test_every_action_of_every_tool_has_a_case(self):
		"""Reads each tool's definition as tools/list sends it, so a new action needs a matrix row."""
		# cases() saves fixtures on the shared event; undo them so test_matrix can build its own.
		frappe.db.savepoint("matrix_cases")
		try:
			cases = self.cases()
		finally:
			frappe.db.rollback(save_point="matrix_cases")
		self.assertEqual(cases.keys(), parse_matrix(MATRIX).keys())
		covered = {
			(name, arguments.get(field))
			for name, arguments in cases.values()
			for field in (*DISCRIMINATORS, None)
		}
		for tool in all_tools():
			properties = tool_definition(tool)["inputSchema"]["properties"]
			field = next((field for field in DISCRIMINATORS if field in properties), None)
			for value in properties[field]["enum"] if field else [None]:
				with self.subTest(tool=tool.name, value=value):
					self.assertIn((tool.name, value), covered)

	def test_matrix(self):
		personas = self.personas()
		cases = self.cases()
		for variant, expected in parse_matrix(MATRIX).items():
			tool_name, arguments = cases[variant]
			for persona, allowed in expected.items():
				with self.subTest(variant=variant, persona=persona):
					self.assert_access(personas[persona], tool_name, arguments, allowed)

	def assert_access(self, user: str, name: str, arguments: dict, allowed: bool):
		if allowed:
			self.assertIsInstance(self.call(user, name, **arguments), dict)
			return
		with self.assertRaises(REFUSED_ERRORS):
			self.call(user, name, **arguments)


class TestToolVisibilityAndPayloads(McpToolTestCase):
	def test_website_user_gets_only_attendee_tool(self):
		with self.set_user(self.booker):
			self.assertEqual(tools_for_user(), ATTENDEE_TOOLS)
			self.assertEqual(len(tools_for_user()), 1)

	def test_team_owner_gets_all_ten_tools(self):
		with self.set_user(self.alice):
			self.assertEqual(tools_for_user(), all_tools())
			self.assertEqual(len(tools_for_user()), 10)

	def test_team_viewer_gets_only_four_read_tools(self):
		viewer = BuzzTeamMembershipFactory.create(team=self.team_a, team_role="Viewer").user
		with self.set_user(viewer):
			self.assertEqual(tools_for_user(), ATTENDEE_TOOLS + ORGANIZER_READ_TOOLS)
			self.assertEqual(len(tools_for_user()), 4)

	def test_view_collaborator_gets_only_four_read_tools(self):
		with self.set_user(self.collaborator):
			self.assertEqual(tools_for_user(), ATTENDEE_TOOLS + ORGANIZER_READ_TOOLS)

	def test_edit_collaborator_gets_only_the_write_tools_of_their_sections(self):
		expected = {
			"details": {"manage_event"},
			"talks": {"update_schedule", "manage_form", "review_submissions"},
			"ticketing": {"manage_ticketing", "manage_form"},
			"guests": {"manage_form", "review_submissions"},
			"sponsors": {"manage_form"},
			"communications": {"send_announcement"},
			"payments": set(),
		}
		read_tools = {tool.name for tool in ATTENDEE_TOOLS + ORGANIZER_READ_TOOLS}
		for section, writes in expected.items():
			with self.subTest(section=section):
				editor = BuzzEventCollaboratorFactory.create(
					"accepted", event=self.event_a, **{f"{section}_access": "Edit"}
				).user
				with self.set_user(editor):
					self.assertEqual({tool.name for tool in tools_for_user()}, read_tools | writes)

	def test_listed_write_tools_succeed_for_their_section_editor(self):
		"""A section editor's listed write tools pass the event's own permission check."""
		editor = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, talks_access="Edit").user
		self.call(editor, "update_schedule", event=str(self.event_a), is_published=False)
		self.call(
			editor,
			"manage_form",
			action="set_state",
			event=str(self.event_a),
			form_type="talk_proposal",
			closed=True,
		)

	def test_desk_user_gets_write_tools(self):
		with self.set_user("Administrator"):
			self.assertEqual(tools_for_user(), all_tools())

	def test_guest_list_leaves_out_contact_details(self):
		page = self.call(self.alice, "list_event_records", event=str(self.event_a), resource="guests")
		self.assertEqual([guest["name"] for guest in page["guests"]], [self.ticket])
		self.assertNotIn("attendee_email", page["guests"][0])

	def test_proposal_list_leaves_out_speaker_emails(self):
		TalkProposalFactory.create(
			event=self.event_a, speakers=[{"first_name": "Ada", "email": "ada@example.com"}]
		)
		page = self.call(self.alice, "list_event_records", event=str(self.event_a), resource="proposals")
		self.assertEqual(page["proposals"][0]["speakers"], [{"first_name": "Ada", "last_name": None}])

	def test_one_guest_includes_contact_details(self):
		guest = self.call(
			self.alice, "list_event_records", event=str(self.event_a), resource="guest", id=self.ticket
		)
		self.assertEqual(guest["attendee_email"], self.booker_email)

	def test_paged_tools_default_to_20_and_cap_at_50(self):
		paged = [tool for tool in all_tools() if "limit" in tool.input_schema["properties"]]
		self.assertEqual(
			{tool.name for tool in paged},
			{"get_my_buzz", "get_event_view", "list_event_records"},
		)
		defaults = {
			"get_my_buzz": {"resource": "events"},
			"get_event_view": {"event": "1", "view": "sponsors"},
			"list_event_records": {"event": "1", "resource": "guests"},
		}
		for tool in paged:
			sample = defaults[tool.name]
			with self.subTest(tool=tool.name):
				self.assertEqual(tool.arguments.model_validate(sample).limit, 20)
				with self.assertRaises(ValidationError):
					tool.arguments.model_validate(sample | {"limit": 51})
