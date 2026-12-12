import frappe
from frappe.utils import add_days, today

from buzz.api.events.exceptions import CannotManageEvent
from buzz.api.forms.exceptions import FormNotAvailable
from buzz.events.doctype.buzz_form.form_types import (
	REGISTRATION_FORM_DOCTYPE,
	SPONSORSHIP_FORM_DOCTYPE,
	TALK_PROPOSAL_FORM_DOCTYPE,
	event_form,
)
from buzz.tests.factories import (
	BuzzEventCollaboratorFactory,
	BuzzEventFactory,
	EventBookingFactory,
	EventTicketTypeFactory,
)
from buzz.tests.mcp_test_case import McpToolTestCase


class TestEventWriteTools(McpToolTestCase):
	def write(self, user: str, name: str, **arguments) -> dict:
		return self.call(user, name, **arguments)["result"]

	def test_create_event_for_own_team(self):
		start_date = str(add_days(today(), 30))
		created = self.call(
			self.alice, "create_event", team=self.team_a, title="Launch", start_date=start_date
		)
		event = frappe.get_doc("Buzz Event", created["name"])
		self.assertEqual(
			(event.team, event.title, str(event.start_date)), (self.team_a, "Launch", start_date)
		)

	def test_update_event_keeps_fields_left_out(self):
		start_date = frappe.db.get_value("Buzz Event", self.event_a, "start_date")
		event = self.call(self.alice, "update_event", event=str(self.event_a), title="Renamed")
		self.assertEqual(event["title"], "Renamed")
		self.assertEqual(str(event["start_date"]), str(start_date))

	def test_update_event_toggles_countdown(self):
		shown = self.call(self.alice, "update_event", event=str(self.event_a), show_countdown=True)
		self.assertTrue(shown["show_countdown"])
		hidden = self.call(self.alice, "update_event", event=str(self.event_a), show_countdown=False)
		self.assertFalse(hidden["show_countdown"])

	def test_details_editor_updates_event(self):
		editor = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, details_access="Edit")
		event = self.call(editor.user, "update_event", event=str(self.event_a), start_time="09:30:00")
		self.assertEqual(str(event["start_time"]), "9:30:00")

	def test_ticketing_editor_creates_paid_tier(self):
		editor = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, ticketing_access="Edit")
		prices = [{"currency": "INR", "price": 500.0}]
		tier = self.write(
			editor.user, "create_ticket_type", event=str(self.event_a), title="VIP", prices=prices
		)
		self.assertEqual([(price["currency"], price["price"]) for price in tier["prices"]], [("INR", 500.0)])

	def test_create_ticket_type_clears_event_approval_flag_when_disabled(self):
		frappe.db.set_value("Buzz Event", self.event_a, "requires_approval", 1)
		tier = self.write(
			self.alice,
			"create_ticket_type",
			event=str(self.event_a),
			title="Open",
			requires_approval=False,
		)
		self.assertFalse(tier["requires_approval"])
		self.assertFalse(frappe.db.get_value("Buzz Event", self.event_a, "requires_approval"))

	def test_update_ticket_type_keeps_fields_left_out(self):
		paid = EventTicketTypeFactory.create("paid", event=self.event_a).name
		tier = self.write(self.alice, "update_ticket_type", ticket_type=paid, max_tickets_available=10)
		self.assertEqual(tier["max_tickets_available"], 10)
		self.assertEqual(tier["prices"][0]["price"], 500)

	def test_sold_price_is_locked(self):
		paid = EventTicketTypeFactory.create("paid", event=self.event_a).name
		attendee = {"ticket_type": paid, "first_name": "Buyer", "email": "buyer@example.com"}
		EventBookingFactory.create(event=self.event_a, payment_status="Paid", attendees=[attendee]).submit()
		prices = [{"currency": "INR", "price": 900.0}]
		with self.assertRaises(frappe.ValidationError):
			self.call(self.alice, "update_ticket_type", ticket_type=paid, prices=prices)

	def test_turning_approval_off_clears_the_event_flag(self):
		frappe.db.set_value("Buzz Event", self.event_a, "requires_approval", 1)
		self.call(self.alice, "update_ticket_type", ticket_type=self.ticket_type, requires_approval=False)
		self.assertFalse(frappe.db.get_value("Buzz Event", self.event_a, "requires_approval"))
		self.assertFalse(frappe.db.get_value("Event Ticket Type", self.ticket_type, "requires_approval"))


class TestFormTools(McpToolTestCase):
	def form(self, form_doctype: str = REGISTRATION_FORM_DOCTYPE) -> str:
		return event_form(str(self.event_a), form_doctype).name

	def fieldnames(self, form: dict) -> list[str]:
		return [question["fieldname"] for question in form["questions"]]

	def test_list_event_forms(self):
		owner_forms = self.call(self.alice, "list_event_forms", event=str(self.event_a))["result"]
		self.assertEqual(len(owner_forms), 5)
		guest_forms = self.call(self.collaborator, "list_event_forms", event=str(self.event_a))["result"]
		self.assertEqual(
			{form["form_doctype"] for form in guest_forms},
			{"Event Booking", "Event Booking Attendee", "Event Feedback"},
		)

	def test_get_form_lists_questions_in_order(self):
		form = self.call(self.alice, "get_form", form=self.form())
		self.assertEqual(self.fieldnames(form)[:3], ["buyer_name", "buyer_email", "buyer_phone"])
		self.assertEqual(form["event"], str(self.event_a))

	def test_view_collaborator_cannot_read_talk_form(self):
		with self.assertRaises(CannotManageEvent):
			self.call(self.collaborator, "get_form", form=self.form(TALK_PROPOSAL_FORM_DOCTYPE))

	def test_close_registration(self):
		state = self.call(
			self.alice, "set_form_state", event=str(self.event_a), form_type="registration", closed=True
		)
		self.assertEqual((state["name"], state["is_closed"]), (self.form(), True))

	def test_set_registration_state_without_form_throws_form_not_available(self):
		event = str(BuzzEventFactory.create(team=self.team_a).name)
		frappe.delete_doc("Buzz Form", event_form(event, REGISTRATION_FORM_DOCTYPE).name, force=True)
		with self.assertRaises(FormNotAvailable):
			self.call(self.alice, "set_form_state", event=event, form_type="registration", closed=True)

	def test_page_forms_open_only_on_published_events(self):
		for form_type in ("talk_proposal", "sponsorship", "feedback"):
			with self.subTest(form_type=form_type):
				arguments = {"event": str(self.event_a), "form_type": form_type}
				self.assertTrue(
					self.call(self.alice, "set_form_state", **arguments, closed=True)["is_closed"]
				)
				with self.assertRaisesRegex(frappe.ValidationError, "Publish the event"):
					self.call(self.alice, "set_form_state", **arguments, closed=False)
		frappe.db.set_value("Buzz Event", self.event_a, "is_published", 1)
		for form_type in ("talk_proposal", "sponsorship", "feedback"):
			with self.subTest(form_type=form_type, published=True):
				state = self.call(
					self.alice, "set_form_state", event=str(self.event_a), form_type=form_type, closed=False
				)
				self.assertFalse(state["is_closed"])

	def test_update_form_settings(self):
		auto_close_at = f"{add_days(today(), 30)} 10:00:00"
		form = self.call(
			self.alice,
			"update_form_settings",
			form=self.form(),
			auto_close_at=auto_close_at,
			success_title="Thanks",
			success_message="See you there",
			closed_message="Registrations are closed",
		)
		self.assertEqual(str(form["auto_close_at"]), auto_close_at)
		self.assertEqual(
			(form["success_title"], form["success_message"], form["closed_message"]),
			("Thanks", "See you there", "Registrations are closed"),
		)
		cleared = self.call(self.alice, "update_form_settings", form=self.form(), auto_close_at="")
		self.assertIsNone(cleared["auto_close_at"])
		self.assertEqual(cleared["success_title"], "Thanks")

	def test_add_update_and_remove_custom_field(self):
		form = self.call(
			self.alice, "add_form_field", form=self.form(), label="Company", fieldtype="Data", position=1
		)
		self.assertEqual(self.fieldnames(form)[0], "company")
		form = self.call(
			self.alice, "update_form_field", form=self.form(), fieldname="company", position=4, mandatory=True
		)
		self.assertEqual(self.fieldnames(form)[3], "company")
		self.assertTrue(form["questions"][3]["mandatory"])
		form = self.call(self.alice, "remove_form_field", form=self.form(), fieldname="company")
		self.assertNotIn("company", self.fieldnames(form))

	def test_hide_standard_field(self):
		form = self.call(
			self.alice, "update_form_field", form=self.form(), fieldname="buyer_phone", enabled=False
		)
		phone = next(question for question in form["questions"] if question["fieldname"] == "buyer_phone")
		self.assertFalse(phone["enabled"])

	def test_locked_field_cannot_be_hidden(self):
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be hidden"):
			self.call(
				self.alice, "update_form_field", form=self.form(), fieldname="buyer_email", enabled=False
			)

	def test_standard_field_cannot_be_removed(self):
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be removed"):
			self.call(self.alice, "remove_form_field", form=self.form(), fieldname="buyer_phone")

	def test_talks_editor_edits_only_the_talk_form(self):
		editor = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, talks_access="Edit").user
		form = self.call(
			editor, "update_form_settings", form=self.form(TALK_PROPOSAL_FORM_DOCTYPE), submit_label="Propose"
		)
		self.assertEqual(form["submit_label"], "Propose")
		state = self.call(
			editor, "set_form_state", event=str(self.event_a), form_type="talk_proposal", closed=True
		)
		self.assertTrue(state["is_closed"])
		with self.assertRaises(CannotManageEvent):
			self.call(
				editor,
				"update_form_settings",
				form=self.form(SPONSORSHIP_FORM_DOCTYPE),
				submit_label="Enquire",
			)
