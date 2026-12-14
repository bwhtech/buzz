from frappe.utils import add_days, today
from pydantic import ValidationError

from buzz.events.doctype.buzz_form.form_types import REGISTRATION_FORM_DOCTYPE, event_form
from buzz.mcp.registry import all_tools, tools_for_user
from buzz.mcp.tools.attendee import ATTENDEE_TOOLS
from buzz.mcp.tools.organizer import ORGANIZER_READ_TOOLS
from buzz.tests.factories import (
	BuzzCouponCodeFactory,
	BuzzEventCollaboratorFactory,
	BuzzEventFactory,
	BuzzTeamMembershipFactory,
	SponsorshipEnquiryFactory,
	SponsorshipTierFactory,
	TalkProposalFactory,
	UserFactory,
)
from buzz.tests.mcp_test_case import REFUSED_ERRORS, McpToolTestCase

# The collaborator holds View on the event's details and guests, nothing else.
MATRIX = """
tool                            owner  collaborator  other_organizer  booker  stranger
get_event                       yes    yes           no               no      no
list_event_guests               yes    yes           no               no      no
get_guest                       yes    yes           no               no      no
get_registration_trend          yes    yes           no               no      no
list_ticket_types               yes    no            no               no      no
get_sales_summary               yes    no            no               no      no
list_event_proposals            yes    no            no               no      no
list_my_teams                   yes    yes           yes              yes     yes
get_team_overview               yes    no            no               no      no
list_my_events                  yes    yes           yes              yes     yes
list_my_bookings                yes    yes           yes              yes     yes
get_booking                     yes    yes           no               yes     no
get_ticket                      yes    yes           no               yes     no
list_my_proposals               yes    yes           yes              yes     yes
list_my_sponsorship_enquiries   yes    yes           yes              yes     yes
create_event                    yes    no            no               no      no
update_event                    yes    no            no               no      no
create_ticket_type              yes    no            no               no      no
update_ticket_type              yes    no            no               no      no
list_event_forms                yes    yes           no               no      no
get_form                        yes    yes           no               no      no
set_form_state                  yes    no            no               no      no
update_form_settings            yes    no            no               no      no
add_form_field                  yes    no            no               no      no
update_form_field               yes    no            no               no      no
remove_form_field               yes    no            no               no      no
list_registration_requests      yes    no            no               no      no
approve_registration_request    yes    no            no               no      no
decline_registration_request    yes    no            no               no      no
accept_proposal                 yes    no            no               no      no
reject_proposal                 yes    no            no               no      no
count_announcement_recipients   yes    no            no               no      no
send_event_announcement         yes    no            no               no      no
find_venues                     yes    no            no               no      no
create_venue                    yes    no            no               no      no
list_event_coupons              yes    no            no               no      no
create_coupon                   yes    no            no               no      no
update_coupon                   yes    no            no               no      no
delete_coupon                   yes    no            no               no      no
list_sponsorship_enquiries      yes    no            no               no      no
get_registration_breakdown      yes    yes           no               no      no
create_sponsorship_payment_link no     no            no               no      no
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

	def arguments(self) -> dict[str, dict]:
		event = str(self.event_a)
		registration = event_form(event, REGISTRATION_FORM_DOCTYPE)
		registration.append(
			"questions", {"label": "Removable", "fieldname": "removable", "fieldtype": "Data"}
		)
		registration.save()
		form = registration.name
		return {
			"get_event": {"event": event},
			"list_event_guests": {"event": event},
			"get_guest": {"event": event, "guest": self.ticket},
			"get_registration_trend": {"event": event},
			"list_ticket_types": {"event": event},
			"get_sales_summary": {"event": event},
			"list_event_proposals": {"event": event},
			"get_team_overview": {"team": self.team_a},
			"get_booking": {"booking_id": self.booking},
			"get_ticket": {"ticket_id": self.ticket},
			"create_event": {"team": self.team_a, "title": "Matrix Event"},
			"update_event": {"event": event, "title": "Renamed"},
			"create_ticket_type": {"event": event, "title": "Matrix Tier"},
			"update_ticket_type": {"ticket_type": self.ticket_type, "title": "Renamed Tier"},
			"list_event_forms": {"event": event},
			"get_form": {"form": form},
			"set_form_state": {"event": event, "form_type": "sponsorship", "closed": True},
			"update_form_settings": {"form": form, "submit_label": "Register"},
			"add_form_field": {"form": form, "label": "Company", "fieldtype": "Data"},
			"update_form_field": {"form": form, "fieldname": "buyer_phone", "label": "Mobile"},
			"remove_form_field": {"form": form, "fieldname": "removable"},
			"list_registration_requests": {"event": event, "request_type": "Approval"},
			"approve_registration_request": {"booking": self.request()},
			"decline_registration_request": {"booking": self.request()},
			"accept_proposal": {"proposal": TalkProposalFactory.create(event=event).name},
			"reject_proposal": {"proposal": TalkProposalFactory.create(event=event).name},
			"count_announcement_recipients": {"event": event, "audience": "Guests"},
			# Approving above issues a ticket to the booker, who is already the one guest.
			"send_event_announcement": {
				"event": event,
				"audience": "Guests",
				"subject": "Hello",
				"message": "Doors open at 9",
				"expected_recipient_count": 1,
			},
			"find_venues": {"team": self.team_a},
			"create_venue": {"team": self.team_a, "venue_name": "Matrix Hall", "address": "1 Main St"},
			"list_event_coupons": {"event": event},
			"create_coupon": {"event": event, "code": "MATRIX10", "discount_percentage": 10},
			"update_coupon": {
				"coupon": BuzzCouponCodeFactory.create(event=event, code="EDITME").name,
				"enabled": False,
			},
			"delete_coupon": {
				"coupon": BuzzCouponCodeFactory.create(event=event, code="DELETEME").name,
			},
			"list_sponsorship_enquiries": {"event": event},
			"get_registration_breakdown": {"event": event, "question": "company"},
			# Only the enquiry's own applicant may pay for it, and no persona applied.
			"create_sponsorship_payment_link": self.payment_link_arguments(event),
		}

	def payment_link_arguments(self, event: str) -> dict:
		tier = SponsorshipTierFactory.create(event=event, prices=[{"currency": "INR", "price": 5000}]).name
		enquiry = SponsorshipEnquiryFactory.create(event=event, tier=tier).name
		return {"enquiry": enquiry, "tier": tier}

	def test_every_tool_has_a_row(self):
		tools = {tool.name for tool in all_tools()}
		self.assertEqual(set(parse_matrix(MATRIX)), tools)

	def test_matrix(self):
		personas = self.personas()
		arguments = self.arguments()
		for name, expected in parse_matrix(MATRIX).items():
			for persona, allowed in expected.items():
				with self.subTest(tool=name, persona=persona):
					self.assert_access(personas[persona], name, arguments.get(name, {}), allowed)

	def assert_access(self, user: str, name: str, arguments: dict, allowed: bool):
		if allowed:
			self.assertIsInstance(self.call(user, name, **arguments), dict)
			return
		with self.assertRaises(REFUSED_ERRORS):
			self.call(user, name, **arguments)


class TestToolPayloads(McpToolTestCase):
	def test_website_user_gets_only_attendee_tools(self):
		with self.set_user(self.booker):
			self.assertEqual(tools_for_user(), ATTENDEE_TOOLS)

	def test_team_owner_gets_write_tools(self):
		with self.set_user(self.alice):
			self.assertEqual(tools_for_user(), all_tools())

	def test_team_viewer_gets_no_write_tools(self):
		viewer = BuzzTeamMembershipFactory.create(team=self.team_a, team_role="Viewer").user
		with self.set_user(viewer):
			self.assertEqual(tools_for_user(), ATTENDEE_TOOLS + ORGANIZER_READ_TOOLS)

	def test_view_collaborator_gets_no_write_tools(self):
		with self.set_user(self.collaborator):
			self.assertEqual(tools_for_user(), ATTENDEE_TOOLS + ORGANIZER_READ_TOOLS)

	def test_edit_collaborator_gets_write_tools(self):
		editor = BuzzEventCollaboratorFactory.create(
			"accepted", event=self.event_a, ticketing_access="Edit"
		).user
		with self.set_user(editor):
			self.assertEqual(tools_for_user(), all_tools())

	def test_desk_user_gets_write_tools(self):
		with self.set_user("Administrator"):
			self.assertEqual(tools_for_user(), all_tools())

	def test_guest_list_leaves_out_contact_details(self):
		page = self.call(self.alice, "list_event_guests", event=str(self.event_a))
		self.assertEqual([guest["name"] for guest in page["guests"]], [self.ticket])
		self.assertNotIn("attendee_email", page["guests"][0])

	def test_proposal_list_leaves_out_speaker_emails(self):
		TalkProposalFactory.create(
			event=self.event_a, speakers=[{"first_name": "Ada", "email": "ada@example.com"}]
		)
		page = self.call(self.alice, "list_event_proposals", event=str(self.event_a))
		self.assertEqual(page["proposals"][0]["speakers"], [{"first_name": "Ada", "last_name": None}])

	def test_my_events_are_paged(self):
		BuzzEventFactory.create_list(2, team=self.team_a, start_date=add_days(today(), 30))
		page = self.call(self.alice, "list_my_events", role="hosting", limit=1)
		self.assertEqual(len(page["events"]), 1)
		self.assertTrue(page["has_next_page"])

	def test_one_guest_includes_contact_details(self):
		guest = self.call(self.alice, "get_guest", event=str(self.event_a), guest=self.ticket)
		self.assertEqual(guest["attendee_email"], self.booker_email)

	def test_paged_tools_default_to_20_and_cap_at_50(self):
		paged = [tool for tool in all_tools() if "limit" in tool.input_schema["properties"]]
		self.assertEqual(
			{tool.name for tool in paged},
			{
				"list_event_guests",
				"list_event_proposals",
				"list_my_bookings",
				"list_my_events",
				"list_registration_requests",
				"list_sponsorship_enquiries",
			},
		)
		for tool in paged:
			required = {
				key: "Approval" if key == "request_type" else "1"
				for key in tool.input_schema.get("required", [])
			}
			with self.subTest(tool=tool.name):
				self.assertEqual(tool.arguments.model_validate(required).limit, 20)
				with self.assertRaises(ValidationError):
					tool.arguments.model_validate(required | {"limit": 51})

	def test_my_bookings_lists_the_users_own(self):
		page = self.call(self.booker, "list_my_bookings")["result"]
		self.assertEqual([booking["name"] for booking in page["bookings"]], [self.booking])
		self.assertEqual(page["bookings"][0]["event"], str(self.event_a))
		self.assertFalse(page["has_next_page"])
		self.assertEqual(self.call(self.stranger, "list_my_bookings")["result"]["bookings"], [])

	def test_my_teams_lists_only_the_users_teams(self):
		teams = self.call(self.bob, "list_my_teams")["result"]
		self.assertNotIn(self.team_a, [team["name"] for team in teams])
