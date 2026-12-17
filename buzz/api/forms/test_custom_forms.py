from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from buzz.api.forms import form_service, get_custom_form_data, submit_custom_form
from buzz.api.forms.exceptions import (
	EventNotFound,
	FormNotAvailable,
	LoginRequired,
	MandatoryFieldsHidden,
	SubmissionsClosed,
	UnknownQuestions,
)
from buzz.api.forms.fields import get_link_field_options
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzTeamFactory,
	EventTicketTypeFactory,
	SponsorshipTierFactory,
	UserFactory,
)

SPEAKERS = [{"first_name": "Jane", "email": "jane@example.com"}]
SUBMITTER = "form-submitter@example.com"


class FormsTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.team = BuzzTeamFactory.create_owned_by().name

	def setUp(self):
		frappe.clear_messages()

	def build_event(self, **form_fields):
		"""An event whose own talk proposal form is open, with the given settings."""
		event = BuzzEventFactory.create(team=self.team)
		form = self.form_of(event.name, "Talk Proposal")
		form.update({"publish": 1, **form_fields})
		form.save(ignore_permissions=True)
		return event, form.route

	def submit(self, *args, **kwargs):
		"""Forms are filled by website users; a System User would pass checks they must meet."""
		with self.set_user(UserFactory.create_once(SUBMITTER).name):
			return submit_custom_form(*args, **kwargs)

	def submitted_proposal(self, title: str):
		return frappe.get_last_doc("Talk Proposal", filters={"title": title})

	def form_of(self, event: str, form_doctype: str):
		"""The form every event is created with."""
		return frappe.get_doc("Buzz Form", {"event": event, "form_doctype": form_doctype})

	def add_question(self, form, **question):
		form.append("questions", {"label": "Feedback", "fieldtype": "Small Text", "enabled": 1, **question})
		form.publish = 1
		form.save(ignore_permissions=True)
		return form


class TestCustomFormResponse(FormsTestCase):
	def test_event_name_travels_as_a_string(self):
		event, form_route = self.build_event()

		data = get_custom_form_data(event.route, form_route)

		self.assertEqual(data.event.name, str(event.name))
		self.assertIsInstance(data.__json__()["event"]["name"], str)

	def test_open_form_carries_its_title_and_success_copy(self):
		event, form_route = self.build_event(
			title="Speak at our meetup", success_title="Nice one", success_message="See you there"
		)

		data = get_custom_form_data(event.route, form_route)

		self.assertFalse(data.closed)
		self.assertEqual((data.success_title, data.success_message), ("Nice one", "See you there"))
		self.assertEqual(data.form_title, "Speak at our meetup")


class TestCustomFormStandardRows(FormsTestCase):
	def test_every_offered_field_gets_a_row(self):
		event, _ = self.build_event()

		rows = [
			row.fieldname for row in self.form_of(event.name, "Talk Proposal").questions if row.is_standard
		]
		self.assertEqual(set(rows), {"title", "speakers", "description", "phone"})

	def test_a_hidden_field_is_not_rendered(self):
		returned = self.form_fieldnames(*self.build_event_hiding("phone"))

		self.assertNotIn("phone", returned)
		self.assertTrue({"title", "description", "speakers"} <= returned)

	def test_submit_drops_hidden_field_value(self):
		event, form_route = self.build_event_hiding("phone")
		data = {"title": "Hidden Phone", "description": "<p>desc</p>", "speakers": SPEAKERS}

		self.submit(event.route, form_route, data={**data, "phone": "+919999999999"})

		created = self.submitted_proposal("Hidden Phone")
		self.assertEqual(str(created.event), str(event.name))
		self.assertFalse(created.phone, f"phone should be dropped but was {created.phone!r}")
		self.assertEqual(created.description, "<p>desc</p>")
		self.assertEqual(
			[(row.first_name, row.email) for row in created.speakers], [("Jane", "jane@example.com")]
		)

	def test_hiding_a_mandatory_field_throws(self):
		with self.assertRaises(MandatoryFieldsHidden):
			self.build_event_hiding("speakers")

	def test_rows_render_in_form_order_with_their_label(self):
		event, form_route = self.build_event()
		form = self.form_of(event.name, "Talk Proposal")
		phone = next(row for row in form.questions if row.fieldname == "phone")
		phone.label = "Mobile"
		form.set("questions", [phone, *(row for row in form.questions if row is not phone)])
		form.save(ignore_permissions=True)

		first = get_custom_form_data(event.route, form_route).form_fields[0]
		self.assertEqual((first["fieldname"], first["label"]), ("phone", "Mobile"))

	def test_a_question_cannot_take_a_standard_fieldname(self):
		event, _ = self.build_event()

		with self.assertRaises(frappe.ValidationError):
			self.add_question(self.form_of(event.name, "Talk Proposal"), fieldname="title")

	def build_event_hiding(self, *fieldnames):
		event, form_route = self.build_event()
		form = self.form_of(event.name, "Talk Proposal")
		for row in form.questions:
			if row.fieldname in fieldnames:
				row.enabled = 0
		form.save(ignore_permissions=True)
		return event, form_route

	def form_fieldnames(self, event, form_route) -> set[str]:
		return {f["fieldname"] for f in get_custom_form_data(event.route, form_route).form_fields}


class TestCustomFormAccess(FormsTestCase):
	def test_unknown_event_route(self):
		with self.assertRaises(EventNotFound):
			get_custom_form_data("no-such-event-route", "feedback")

		self.assertEqual(frappe.local.message_log[-1]["title"], "Not Found")
		self.assertIn("Event not found", frappe.local.message_log[-1]["message"])

	def test_unpublished_event_is_not_found(self):
		# A route is only assigned on publish, so unpublish after the fact to keep one.
		event, form_route = self.build_event()
		frappe.db.set_value("Buzz Event", event.name, "is_published", 0)
		frappe.clear_document_cache("Buzz Event", event.name)

		with self.assertRaises(EventNotFound):
			get_custom_form_data(event.route, form_route)

	def test_unknown_form_route(self):
		event, _ = self.build_event()

		with self.assertRaises(FormNotAvailable):
			get_custom_form_data(event.route, "no-such-form-route")

		self.assertIn("not available for this event", frappe.local.message_log[-1]["message"])

	def test_form_service_with_an_unknown_route_is_not_available(self):
		event, _ = self.build_event()

		with self.assertRaises(FormNotAvailable):
			form_service(event.route, "no-such-form-route")

	def test_unpublished_form_row_is_not_available(self):
		event, form_route = self.build_event(publish=0)

		with self.assertRaises(FormNotAvailable):
			get_custom_form_data(event.route, form_route)

	def test_a_form_type_without_a_page_is_not_available(self):
		event, _ = self.build_event()
		# The registration form is published, but /book-tickets serves it.
		with self.assertRaises(FormNotAvailable):
			form_service(event.route, "register")

	def test_guest_needs_login_when_form_requires_it(self):
		event, form_route = self.build_event(login_required=1)

		with self.set_user("Guest"), self.assertRaises(LoginRequired):
			get_custom_form_data(event.route, form_route)

		self.assertEqual(frappe.local.message_log[-1]["title"], "Login Required")

	def test_guest_cannot_submit_a_login_only_form(self):
		event, form_route = self.build_event(login_required=1)

		with self.set_user("Guest"), self.assertRaises(LoginRequired):
			submit_custom_form(event.route, form_route, data={"title": "Nope"})

	def test_logged_in_user_passes_the_login_gate(self):
		event, form_route = self.build_event(login_required=1)

		self.assertFalse(get_custom_form_data(event.route, form_route).closed)


class TestCustomFormClosing(FormsTestCase):
	def test_closed_form_returns_the_closed_copy_and_no_fields(self):
		event, form_route = self.build_event(
			auto_close_at=add_to_date(now_datetime(), days=-1),
			closed_title="All done",
			closed_message="Come back next year",
		)

		data = get_custom_form_data(event.route, form_route)

		self.assertTrue(data.closed)
		self.assertEqual((data.form_fields, data.custom_fields), ([], []))
		self.assertEqual((data.closed_title, data.closed_message), ("All done", "Come back next year"))
		self.assertEqual((data.success_title, data.success_message), ("", ""))

	def test_future_close_time_leaves_the_form_open(self):
		event, form_route = self.build_event(auto_close_at=add_to_date(now_datetime(), days=30))

		self.assertFalse(get_custom_form_data(event.route, form_route).closed)

	def test_submitting_a_closed_form_conflicts(self):
		event, form_route = self.build_event(auto_close_at=add_to_date(now_datetime(), days=-1))

		with self.assertRaises(SubmissionsClosed):
			self.submit(event.route, form_route, data={"title": "Too late"})

		self.assertEqual(frappe.local.message_log[-1]["title"], "Submissions Closed")


class TestCustomFormCustomFields(FormsTestCase):
	def test_definitions_are_returned_with_the_form(self):
		event, form_route = self.build_event_with_question(mandatory=1, placeholder="Veg?")

		custom_fields = get_custom_form_data(event.route, form_route).custom_fields

		self.assertEqual([field.label for field in custom_fields], ["Dietary Preference"])
		# Check fields travel as 0/1, not booleans; the question follows the four core rows.
		self.assertEqual((custom_fields[0].mandatory, custom_fields[0].order), (1, 5))

	def test_submitted_values_land_in_additional_fields(self):
		created = self.submit_with_question("Answered", {"dietary_preference": "Vegetarian"})

		values = [(row.fieldname, row.value) for row in created.additional_fields]
		self.assertEqual(values, [("dietary_preference", "Vegetarian")])
		self.assertEqual(created.owner, UserFactory.create_once(SUBMITTER).name)

	def test_blank_values_are_not_appended(self):
		created = self.submit_with_question("Blank", {"dietary_preference": ""})

		self.assertEqual(created.additional_fields, [])

	def test_a_required_question_is_enforced(self):
		event = BuzzEventFactory.create(team=self.team)
		self.add_question(
			self.form_of(event.name, "Event Feedback"),
			fieldname="feedback",
			label="How was it?",
			mandatory=1,
		)

		with self.assertRaises(frappe.MandatoryError):
			self.submit(event.route, "feedback", data={"how_can_we_improve": "Fine"})

	def test_an_answer_to_an_unknown_question_is_refused(self):
		event = BuzzEventFactory.create(team=self.team)
		self.add_question(self.form_of(event.name, "Event Feedback"), fieldname="feedback")

		with self.assertRaises(UnknownQuestions):
			self.submit(event.route, "feedback", data={}, custom_fields_data={"unasked": "value"})

	def test_feedback_answers_land_in_additional_fields(self):
		event = BuzzEventFactory.create(team=self.team)
		self.add_question(
			self.form_of(event.name, "Event Feedback"), fieldname="highlight", label="Highlight"
		)

		self.submit(
			event.route,
			"feedback",
			data={"how_can_we_improve": "More coffee"},
			custom_fields_data={"highlight": "The keynote"},
		)

		feedback = frappe.get_last_doc("Event Feedback", filters={"event": event.name})
		self.assertEqual(feedback.how_can_we_improve, "More coffee")
		self.assertEqual(feedback.owner, UserFactory.create_once(SUBMITTER).name)
		self.assertEqual(
			[(row.fieldname, row.value) for row in feedback.additional_fields], [("highlight", "The keynote")]
		)

	def test_a_disabled_question_is_not_asked(self):
		event, form_route = self.build_event_with_question(enabled=0)

		self.assertEqual(get_custom_form_data(event.route, form_route).custom_fields, [])

	def build_event_with_question(self, **question):
		event, form_route = self.build_event()
		self.add_question(
			self.form_of(event.name, "Talk Proposal"),
			label="Dietary Preference",
			fieldname="dietary_preference",
			fieldtype="Data",
			**question,
		)
		return event, form_route

	def submit_with_question(self, title: str, custom_fields_data: dict):
		event, form_route = self.build_event_with_question()
		data = {"title": title, "speakers": SPEAKERS}
		self.submit(event.route, form_route, data=data, custom_fields_data=custom_fields_data)
		return self.submitted_proposal(title)


class TestCustomFormLinkEventFilter(FormsTestCase):
	def test_tier_options_filtered_to_form_event(self):
		event, form_route = self.build_sponsorship_event()
		other_event, _ = self.build_sponsorship_event()
		tier = SponsorshipTierFactory.create(event=event.name, title="Gold A").name
		other_tier = SponsorshipTierFactory.create(event=other_event.name, title="Gold B").name

		option_values = [option["value"] for option in self.link_options(event, form_route, "tier")]

		self.assertIn(tier, option_values)
		self.assertNotIn(other_tier, option_values, "tiers from other events must not leak")

	def test_link_field_without_event_is_not_filtered(self):
		# Country has no `event` field, so it stays unfiltered.
		event, form_route = self.build_sponsorship_event()

		self.assertTrue(len(self.link_options(event, form_route, "country")) > 1)

	def build_sponsorship_event(self):
		event, _ = self.build_event()
		form = frappe.get_doc("Buzz Form", {"event": event.name, "form_doctype": "Sponsorship Enquiry"})
		form.publish = 1
		form.save()
		return event, form.route

	def link_options(self, event, form_route: str, fieldname: str) -> list[dict]:
		fields = get_custom_form_data(event.route, form_route).form_fields
		return next(f for f in fields if f["fieldname"] == fieldname)["link_options"]


class TestCustomFormRateLimit(FormsTestCase):
	def setUp(self):
		super().setUp()
		# One fixed IP per test so every call lands in the same limiter bucket.
		self.enterContext(
			patch.object(
				frappe.local,
				"request",
				SimpleNamespace(method="POST", host=None, headers={}, path="/"),
				create=True,
			)
		)
		self.enterContext(
			patch.object(frappe.local, "request_ip", frappe.generate_hash(length=12), create=True)
		)

	def submit_request(self, event_route: str, form_route: str, data: dict):
		# The limiter reads the request's form_dict, which set_user resets, so set it inside.
		with self.set_user(UserFactory.create_once(SUBMITTER).name):
			frappe.local.form_dict = frappe._dict(event_route=event_route, form_route=form_route)
			return submit_custom_form(event_route, form_route, data=data)

	def test_a_talk_proposal_is_rate_limited(self):
		event, form_route = self.build_event()
		for attempt in range(20):
			proposal = {"title": f"Talk {attempt}", "description": "<p>d</p>", "speakers": SPEAKERS}
			self.submit_request(event.route, form_route, proposal)

		with self.assertRaises(frappe.RateLimitExceededError):
			self.submit_request(event.route, form_route, {"title": "One too many"})

	def test_feedback_is_not_rate_limited(self):
		event = BuzzEventFactory.create(team=self.team)
		form = self.add_question(self.form_of(event.name, "Event Feedback"))
		for _attempt in range(25):
			self.submit_request(event.route, form.route, {})


class TestGuestLinkOptions(FormsTestCase):
	def test_a_guest_is_offered_published_events_only(self):
		published = BuzzEventFactory.create(team=self.team)
		draft = BuzzEventFactory.create("unpublished", team=self.team)

		# A busy site overflows the shortlist, so lift the cap and read the whole set.
		with patch("buzz.api.forms.fields.LINK_OPTION_LIMIT", 100_000):
			values = [option["value"] for option in self.as_guest("Buzz Event")]

		self.assertIn(published.name, values)
		self.assertNotIn(draft.name, values, "a draft event must not be offered")

	def test_the_shortlist_is_capped(self):
		with self.set_user("Guest"):
			self.assertLessEqual(len(get_link_field_options("Buzz Event")), 100)

	def test_a_doctype_the_guest_may_not_read_offers_nothing(self):
		self.assertEqual(self.as_guest("Buzz Team Membership"), [])

	def test_a_guest_gets_every_country(self):
		self.assertEqual(len(self.as_guest("Country")), frappe.db.count("Country"))

	def test_a_guest_is_not_offered_a_hidden_ticket_type(self):
		event = BuzzEventFactory.create(team=self.team)
		shown = EventTicketTypeFactory.create(event=event.name)
		hidden = EventTicketTypeFactory.create(event=event.name, is_hidden=1)

		values = [option["value"] for option in self.as_guest("Event Ticket Type", event.name)]

		self.assertIn(shown.name, values)
		self.assertNotIn(hidden.name, values)

	def as_guest(self, doctype: str, event: str | None = None) -> list[dict]:
		with self.set_user("Guest"):
			return get_link_field_options(doctype, event)
