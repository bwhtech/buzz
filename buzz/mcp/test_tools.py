import json
from unittest.mock import patch

import frappe
from frappe.utils import add_days, today
from pydantic import ValidationError

from buzz.api.events.exceptions import CannotManageEvent
from buzz.api.maps.exceptions import CannotAddVenues, PlaceSearchFailed
from buzz.events.doctype.buzz_form.form_types import (
	REGISTRATION_FORM_DOCTYPE,
	SPONSORSHIP_FORM_DOCTYPE,
	TALK_PROPOSAL_FORM_DOCTYPE,
	event_form,
)
from buzz.mcp.registry import all_tools
from buzz.tests.factories import (
	BuzzEventCollaboratorFactory,
	BuzzEventFactory,
	BuzzFormFactory,
	BuzzScheduleFactory,
	BuzzScheduleTrackFactory,
	BuzzTeamMembershipFactory,
	EventBookingFactory,
	EventTalkFactory,
	EventTicketFactory,
	EventTicketTypeFactory,
	EventVenueFactory,
	SpeakerProfileFactory,
	TalkProposalFactory,
	UserFactory,
)
from buzz.tests.mcp_test_case import REFUSED_ERRORS, McpToolTestCase

GOOGLE_MAPS_SETTINGS = {"google_maps_enabled": 1, "google_places_api_key": "secret-places-key"}


class TestEventAndVenueTools(McpToolTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.clear_document_cache, "Buzz Settings", "Buzz Settings")
		self.enterContext(self.change_settings("Buzz Settings", GOOGLE_MAPS_SETTINGS))

	def test_create_and_update_event_with_inline_new_venue(self):
		created = self.call(
			self.alice,
			"manage_event",
			action="create",
			team=self.team_a,
			title="Venue Launch",
			new_venue={"venue_name": "Inline Hall", "address": "10 Church St, Bengaluru"},
		)
		self.assertEqual(created["venue"]["venue_name"], "Inline Hall")

		updated = self.call(
			self.alice,
			"manage_event",
			action="update",
			event=created["name"],
			new_venue={"venue_name": "Second Hall", "address": "20 MG Road, Bengaluru"},
		)
		self.assertEqual(updated["venue"]["venue_name"], "Second Hall")

	def test_details_editor_updates_event(self):
		editor = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, details_access="Edit")
		event = self.call(
			editor.user, "manage_event", action="update", event=str(self.event_a), start_time="09:30:00"
		)
		self.assertEqual(str(event["start_time"]), "9:30:00")

	def test_find_venues_falls_back_gracefully_when_google_fails(self):
		saved = EventVenueFactory.create(team=self.team_a, venue_name="Backup Hall", address="Pune")
		with patch("buzz.api.maps.services.GooglePlaces.search", side_effect=PlaceSearchFailed):
			result = self.call(self.alice, "find_venues", team=self.team_a, search="Backup")

		self.assertEqual([venue["name"] for venue in result["saved_venues"]], [saved.name])
		self.assertEqual(result["google_places"], [])
		self.assertIsNone(result["session_token"])
		self.assertIn("Google Maps or OpenStreetMap", result["next_step"])

	def test_event_cannot_use_another_teams_venue(self):
		theirs = EventVenueFactory.create(team=self.team_b, venue_name="Their Hall", address="Goa")
		with self.assertRaises(frappe.PermissionError):
			self.call(
				self.alice,
				"manage_event",
				action="update",
				event=str(self.event_a),
				medium="In Person",
				venue=theirs.name,
			)

	def test_viewer_can_find_saved_venues_but_cannot_create(self):
		viewer = UserFactory.create_once("mcp-venue-viewer@example.com").name
		BuzzTeamMembershipFactory.create(team=self.team_a, user=viewer, team_role="Viewer")
		EventVenueFactory.create(team=self.team_a, venue_name="Viewer Visible Hall", address="Delhi")
		with patch("buzz.api.maps.venues.place_search_enabled", return_value=False):
			result = self.call(viewer, "find_venues", team=self.team_a, search="Viewer")
		self.assertEqual(len(result["saved_venues"]), 1)
		with self.assertRaises(CannotAddVenues):
			self.call(
				viewer,
				"manage_event",
				action="create_venue",
				team=self.team_a,
				new_venue={"venue_name": "Blocked", "address": "Delhi"},
			)


class TestTicketingAndCouponTools(McpToolTestCase):
	def test_ticketing_editor_creates_paid_tier(self):
		editor = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, ticketing_access="Edit")
		prices = [{"currency": "INR", "price": 500.0}]
		tier = self.call(
			editor.user,
			"manage_ticketing",
			action="create_ticket",
			event=str(self.event_a),
			ticket={"title": "VIP", "prices": prices},
		)
		self.assertEqual([(price["currency"], price["price"]) for price in tier["prices"]], [("INR", 500.0)])

	def test_ticketing_editor_manages_coupons_but_talks_editor_cannot(self):
		ticketing = BuzzEventCollaboratorFactory.create(
			"accepted", event=self.event_a, ticketing_access="Edit"
		).user
		talks = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, talks_access="Edit").user

		created = self.call(
			ticketing,
			"manage_ticketing",
			action="create_coupon",
			event=str(self.event_a),
			coupon_data={"code": "TEAM15", "discount_percentage": 15},
		)
		self.assertEqual(created["code"], "TEAM15")
		disabled = self.call(
			ticketing,
			"manage_ticketing",
			action="update_coupon",
			coupon=created["name"],
			coupon_data={"enabled": False},
		)
		self.assertFalse(disabled["enabled"])

		with self.assertRaises(CannotManageEvent):
			self.call(
				talks,
				"manage_ticketing",
				action="create_coupon",
				event=str(self.event_a),
				coupon_data={"code": "NOPE10", "discount_percentage": 10},
			)

	def test_ticketing_editor_creates_and_updates_add_on_options_and_scope(self):
		ticketing = BuzzEventCollaboratorFactory.create(
			"accepted", event=self.event_a, ticketing_access="Edit"
		).user
		talks = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, talks_access="Edit").user

		created = self.call(
			ticketing,
			"manage_ticketing",
			action="create_add_on",
			event=str(self.event_a),
			add_on_data={
				"title": "Conference Hoodie",
				"price": 750.0,
				"currency": "INR",
				"options": [" S ", "M", "L", ""],
				"ticket_types": [self.ticket_type],
			},
		)
		self.assertEqual(created["options"], ["S", "M", "L"])
		self.assertTrue(created["user_selects_option"])
		self.assertEqual(created["ticket_types"], [str(self.ticket_type)])

		updated = self.call(
			ticketing,
			"manage_ticketing",
			action="update_add_on",
			add_on=created["name"],
			add_on_data={"options": [], "ticket_types": [], "enabled": False, "price": 0},
		)
		self.assertEqual(updated["options"], [])
		self.assertFalse(updated["user_selects_option"])
		self.assertEqual(updated["ticket_types"], [])
		self.assertFalse(updated["enabled"])
		self.assertEqual(updated["price"], 0.0)

		tickets_view = self.call(ticketing, "get_event_view", event=str(self.event_a), view="tickets")
		self.assertIn(created["name"], [item["name"] for item in tickets_view["add_ons"]])

		with self.assertRaises(CannotManageEvent):
			self.call(
				talks,
				"manage_ticketing",
				action="create_add_on",
				event=str(self.event_a),
				add_on_data={"title": "Unauthorized Tee"},
			)


class TestFormTools(McpToolTestCase):
	def form(self, form_doctype: str = REGISTRATION_FORM_DOCTYPE) -> str:
		return event_form(str(self.event_a), form_doctype).name

	def fieldnames(self, form: dict) -> list[str]:
		return [question["fieldname"] for question in form["questions"]]

	def test_list_event_forms_scopes_to_readable_forms(self):
		owner_forms = self.call(self.alice, "list_event_records", event=str(self.event_a), resource="forms")[
			"forms"
		]
		self.assertEqual(len(owner_forms), 5)
		guest_forms = self.call(
			self.collaborator, "list_event_records", event=str(self.event_a), resource="forms"
		)["forms"]
		self.assertEqual(
			{form["form_doctype"] for form in guest_forms},
			{"Event Booking", "Event Booking Attendee", "Event Feedback"},
		)

	def test_get_form_by_form_type_and_by_id(self):
		by_id = self.call(
			self.alice, "get_event_view", event=str(self.event_a), view="form", form=self.form()
		)
		by_type = self.call(
			self.alice, "get_event_view", event=str(self.event_a), view="form", form_type="registration"
		)
		self.assertEqual(by_type["name"], by_id["name"])
		self.assertEqual(self.fieldnames(by_type)[:3], ["buyer_name", "buyer_email", "buyer_phone"])
		self.assertTrue(all(question["fieldtype"] for question in by_type["questions"]))

	def test_view_collaborator_cannot_read_talk_form(self):
		with self.assertRaises(CannotManageEvent):
			self.call(
				self.collaborator,
				"get_event_view",
				event=str(self.event_a),
				view="form",
				form=self.form(TALK_PROPOSAL_FORM_DOCTYPE),
			)
		with self.assertRaises(CannotManageEvent):
			self.call(
				self.collaborator,
				"get_event_view",
				event=str(self.event_a),
				view="form",
				form_type="talk_proposal",
			)

	def test_ticketing_editor_closes_registration(self):
		editor = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, ticketing_access="Edit")
		state = self.call(
			editor.user,
			"manage_form",
			action="set_state",
			event=str(self.event_a),
			form_type="registration",
			closed=True,
		)
		self.assertTrue(state["is_closed"])

	def test_set_state_by_form_name(self):
		closed = self.call(self.alice, "manage_form", action="set_state", form=self.form(), closed=True)
		self.assertEqual((closed["name"], closed["is_closed"]), (self.form(), True))

		auto_close_at = f"{add_days(today(), 30)} 10:00:00"
		scheduled = self.call(
			self.alice, "manage_form", action="set_state", form=self.form(), auto_close_at=auto_close_at
		)
		self.assertEqual(str(scheduled["auto_close_at"]), auto_close_at)

	def test_set_state_by_form_name_refuses_other_teams_and_sections(self):
		talks_editor = BuzzEventCollaboratorFactory.create(
			"accepted", event=self.event_a, talks_access="Edit"
		).user
		self.call(self.alice, "manage_form", action="set_state", form=self.form(), closed=False)
		for user in (self.bob, talks_editor):
			with self.subTest(user=user), self.assertRaises(CannotManageEvent):
				self.call(user, "manage_form", action="set_state", form=self.form(), closed=True)
		self.assertFalse(self.form_is_closed())

	def form_is_closed(self) -> bool:
		return bool(
			self.call(self.alice, "get_event_view", event=str(self.event_a), view="form", form=self.form())[
				"is_closed"
			]
		)

	def test_form_view_refuses_another_events_form(self):
		other = str(BuzzEventFactory.create(team=self.team_a).name)
		other_form = event_form(other, REGISTRATION_FORM_DOCTYPE).name
		with self.assertRaises(CannotManageEvent):
			self.call(self.alice, "get_event_view", event=str(self.event_a), view="form", form=other_form)

	def test_close_registration_and_auto_close_at(self):
		closed_state = self.call(
			self.alice,
			"manage_form",
			action="set_state",
			event=str(self.event_a),
			form_type="registration",
			closed=True,
		)
		self.assertEqual((closed_state["name"], closed_state["is_closed"]), (self.form(), True))

		auto_close_at = f"{add_days(today(), 30)} 10:00:00"
		scheduled = self.call(
			self.alice,
			"manage_form",
			action="set_state",
			event=str(self.event_a),
			form_type="registration",
			closed=False,
			auto_close_at=auto_close_at,
		)
		self.assertFalse(scheduled["is_closed"])
		self.assertEqual(str(scheduled["auto_close_at"]), auto_close_at)

		cleared = self.call(
			self.alice,
			"manage_form",
			action="set_state",
			event=str(self.event_a),
			form_type="registration",
			auto_close_at="",
		)
		self.assertIsNone(cleared["auto_close_at"])

	def test_add_update_and_remove_custom_field_by_form_type(self):
		form = self.call(
			self.alice,
			"manage_form",
			action="add_field",
			event=str(self.event_a),
			form_type="registration",
			field={"label": "Company", "fieldtype": "Data", "position": 1},
		)
		self.assertEqual(self.fieldnames(form)[0], "company")
		form = self.call(
			self.alice,
			"manage_form",
			action="update_field",
			event=str(self.event_a),
			form_type="registration",
			field={"fieldname": "company", "position": 4, "mandatory": True},
		)
		self.assertEqual(self.fieldnames(form)[3], "company")
		self.assertTrue(form["questions"][3]["mandatory"])
		form = self.call(
			self.alice,
			"manage_form",
			action="remove_field",
			event=str(self.event_a),
			form_type="registration",
			field={"fieldname": "company"},
		)
		self.assertNotIn("company", self.fieldnames(form))

	def test_talks_editor_edits_only_the_talk_form(self):
		editor = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, talks_access="Edit").user
		state = self.call(
			editor,
			"manage_form",
			action="set_state",
			event=str(self.event_a),
			form_type="talk_proposal",
			closed=True,
		)
		self.assertTrue(state["is_closed"])
		with self.assertRaises(CannotManageEvent):
			self.call(
				editor,
				"manage_form",
				action="add_field",
				form=self.form(SPONSORSHIP_FORM_DOCTYPE),
				field={"label": "Sponsor Budget", "fieldtype": "Data"},
			)


class TestSubmissionAndAnnouncementTools(McpToolTestCase):
	def requests(self, resource: str = "approval_requests", **arguments) -> dict:
		return self.call(
			self.alice, "list_event_records", event=str(self.event_a), resource=resource, **arguments
		)

	def proposal(self, speaker_email: str = "speaker@example.com") -> str:
		speakers = [{"first_name": "Speaker", "email": speaker_email}]
		return TalkProposalFactory.create(event=self.event_a, speakers=speakers).name

	def announce(self, user: str, **arguments) -> dict:
		return self.call(
			user,
			"send_announcement",
			event=str(self.event_a),
			audience="Guests",
			subject="Hello",
			message="Doors open at 9",
			**arguments,
		)

	def communications(self) -> int:
		return frappe.db.count("Event Communication", {"event": self.event_a, "subject": "Hello"})

	def test_request_list_leaves_out_emails_and_pages(self):
		first = self.request(buyer_email="buyer@example.com")
		self.request()
		waiting = self.request("Waitlist")
		rows = {row["name"]: row for row in self.requests(limit=50)["requests"]}
		self.assertNotIn("buyer_email", rows[first])
		self.assertNotIn("email", rows[first]["attendees"][0])
		self.assertNotIn(waiting, rows)
		self.assertIn(waiting, [row["name"] for row in self.requests("waitlist_requests")["requests"]])
		total = self.requests(limit=1)["total"]
		self.assertTrue(self.requests(limit=1)["has_next_page"])
		self.assertFalse(self.requests(start=total - 1, limit=1)["has_next_page"])

	def test_request_list_leaves_out_contact_answers(self):
		booking = frappe.get_doc("Event Booking", self.request())
		booking.append(
			"additional_fields",
			{"fieldname": "mobile", "label": "Mobile", "value": "+91-98", "fieldtype": "Phone"},
		)
		booking.append(
			"additional_fields",
			{"fieldname": "company", "label": "Company", "value": "Acme", "fieldtype": "Data"},
		)
		booking.save(ignore_permissions=True)
		row = next(row for row in self.requests(limit=50)["requests"] if row["name"] == booking.name)
		self.assertEqual(row["answers"], [{"label": "Company", "value": "Acme"}])

	def test_guests_editor_approves(self):
		editor = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, guests_access="Edit")
		booking = self.request()
		result = self.call(
			editor.user, "review_submissions", kind="registration_request", id=booking, decision="approve"
		)
		self.assertEqual(result["status"], "Confirmed")

	def test_speaker_cannot_reject_own_proposal(self):
		proposal = self.proposal(self.booker_email)
		with self.assertRaises(REFUSED_ERRORS):
			self.call(self.booker, "review_submissions", kind="proposal", id=proposal, decision="decline")
		self.assertNotEqual(frappe.db.get_value("Talk Proposal", proposal, "status"), "Rejected")

	def test_talks_editor_accepts_and_rejects(self):
		editor = BuzzEventCollaboratorFactory.create("accepted", event=self.event_a, talks_access="Edit").user
		self.assertEqual(
			self.call(editor, "review_submissions", kind="proposal", id=self.proposal(), decision="approve")[
				"status"
			],
			"Accepted",
		)
		self.assertEqual(
			self.call(editor, "review_submissions", kind="proposal", id=self.proposal(), decision="decline")[
				"status"
			],
			"Rejected",
		)

	def test_changed_count_is_refused(self):
		before = self.communications()
		with self.assertRaisesRegex(frappe.ValidationError, "expected 5, but 1 recipients"):
			self.announce(self.alice, expected_recipient_count=5)
		self.assertEqual(self.communications(), before)

	def test_send_now_and_scheduled(self):
		before = self.communications()
		sent = self.announce(self.alice, expected_recipient_count=1)
		self.assertEqual((sent["recipient_count"], sent["scheduled_at"]), (1, None))
		scheduled_at = f"{add_days(today(), 30)} 09:00:00"
		later = self.announce(self.alice, expected_recipient_count=1, scheduled_at=scheduled_at)
		self.assertEqual(str(later["scheduled_at"]), scheduled_at)
		self.assertEqual(self.communications(), before + 2)

	def test_only_communications_editors_send(self):
		sender = BuzzEventCollaboratorFactory.create(
			"accepted", event=self.event_a, communications_access="Edit"
		).user
		self.assertEqual(self.announce(sender, expected_recipient_count=1)["recipient_count"], 1)
		talks_editor = BuzzEventCollaboratorFactory.create(
			"accepted", event=self.event_a, talks_access="Edit"
		).user
		with self.assertRaises(REFUSED_ERRORS):
			self.announce(talks_editor, expected_recipient_count=1)


class TestAnalyticsAndSponsorTools(McpToolTestCase):
	def setUp(self):
		super().setUp()
		self.event = str(BuzzEventFactory.create(team=self.team_a).name)
		self.tier = EventTicketTypeFactory.create(event=self.event).name
		BuzzFormFactory.add_question(
			self.event, "Event Booking Attendee", label="Company", fieldname="company"
		)

	def attendee(self, company: str | None = None) -> dict:
		row = {
			"ticket_type": self.tier,
			"first_name": "Guest",
			"email": f"{frappe.generate_hash(length=8)}@example.com",
		}
		if company:
			row["custom_fields"] = json.dumps({"company": company})
		return row

	def test_counts_confirmed_attendees_by_answer(self):
		EventBookingFactory.create(
			event=self.event, attendees=[self.attendee("Frappe"), self.attendee("Frappe "), self.attendee()]
		).submit()
		asked_once = EventBookingFactory.create(event=self.event, attendees=[self.attendee()])
		asked_once.append("additional_fields", {"fieldname": "company", "label": "Company", "value": "Acme"})
		asked_once.save()
		asked_once.submit()
		EventBookingFactory.create(event=self.event, attendees=[self.attendee("Unconfirmed Co")])

		result = self.call(
			self.alice, "get_event_view", event=self.event, view="breakdown", question="company"
		)

		counts = {group["answer"]: group["count"] for group in result["groups"]}
		self.assertEqual(counts, {"Frappe": 2, "Acme": 1, "Not answered": 1})
		self.assertEqual(result["total"], 4)

	def test_breakdown_refuses_standard_and_contact_questions(self):
		BuzzFormFactory.add_question(
			self.event, "Event Booking Attendee", label="Mobile", fieldname="mobile", fieldtype="Phone"
		)
		for question in ("buyer_name", "mobile"):
			with self.subTest(question=question), self.assertRaises(frappe.ValidationError):
				self.call(self.alice, "get_event_view", event=self.event, view="breakdown", question=question)

	def test_trend_sends_only_days_with_registrations(self):
		EventBookingFactory.create(event=self.event, attendees=[self.attendee()]).submit()
		trend = self.call(self.alice, "get_event_view", event=self.event, view="trend", days=7)
		self.assertEqual([row["count"] for row in trend["per_day"]], [1])
		self.assertEqual((trend["since"], trend["days"]), (str(add_days(today(), -6)), 7))

	def test_skips_cancelled_tickets_and_blank_answers(self):
		booking = EventBookingFactory.create(
			event=self.event,
			attendees=[self.attendee("Frappe"), self.attendee("Gone Co"), self.attendee("   ")],
		)
		booking.submit()
		cancelled = frappe.get_doc(
			"Event Ticket", {"booking": booking.name, "attendee_email": booking.attendees[1].email}
		)
		cancelled.cancel()

		result = self.call(
			self.alice, "get_event_view", event=self.event, view="breakdown", question="company"
		)

		counts = {group["answer"]: group["count"] for group in result["groups"]}
		self.assertEqual(counts, {"Frappe": 1, "Not answered": 1})
		self.assertEqual(result["total"], 2)


class TestScheduleTools(McpToolTestCase):
	def event_day(self, event: str) -> str:
		return str(frappe.db.get_value("Buzz Event", event, "start_date"))

	def test_read_schedule_without_existing_doc_returns_defaults_and_talks_without_emails(self):
		event = str(BuzzEventFactory.create(team=self.team_a).name)
		speaker_user = UserFactory.create(
			first_name="Grace", last_name="Hopper", email="grace@example.com"
		).name
		speaker = SpeakerProfileFactory.create(user=speaker_user)
		talk = EventTalkFactory.create(
			event=event, title="Compilers 101", speakers=[{"speaker": speaker.name}]
		)

		schedule = self.call(self.alice, "get_event_view", event=event, view="schedule")

		self.assertIsNone(schedule["schedule"])
		self.assertFalse(schedule["is_published"])
		self.assertEqual(schedule["days"], [{"date": self.event_day(event), "label": "Day 1"}])
		self.assertEqual([track["name"] for track in schedule["tracks"]], ["Main Track"])
		self.assertIn("Talk", [item_type["name"] for item_type in schedule["item_types"]])
		self.assertEqual(
			schedule["talks"],
			[{"name": str(talk.name), "title": "Compilers 101", "speakers": ["Grace Hopper"]}],
		)
		self.assertNotIn("grace@example.com", json.dumps(schedule))
		self.assertFalse(frappe.db.exists("Buzz Schedule", {"event": event}))

		with self.assertRaises(CannotManageEvent):
			self.call(self.collaborator, "get_event_view", event=event, view="schedule")

	def test_talks_viewer_reads_schedule_and_only_talks_editor_writes(self):
		viewer = BuzzTeamMembershipFactory.create(team=self.team_a, team_role="Viewer").user
		talks_editor = BuzzEventCollaboratorFactory.create(
			"accepted", event=self.event_a, talks_access="Edit"
		).user
		ticketing_editor = BuzzEventCollaboratorFactory.create(
			"accepted", event=self.event_a, ticketing_access="Edit"
		).user

		viewed = self.call(viewer, "get_event_view", event=str(self.event_a), view="schedule")
		self.assertFalse(viewed["can_write"])

		with self.assertRaises(CannotManageEvent):
			self.call(
				viewer,
				"update_schedule",
				event=str(self.event_a),
				is_published=True,
			)
		with self.assertRaises(CannotManageEvent):
			self.call(
				ticketing_editor,
				"update_schedule",
				event=str(self.event_a),
				is_published=True,
			)

		updated = self.call(
			talks_editor,
			"update_schedule",
			event=str(self.event_a),
			is_published=True,
		)
		self.assertTrue(updated["is_published"])

	def test_default_track_cannot_be_removed(self):
		event = str(BuzzEventFactory.create(team=self.team_a).name)
		with self.assertRaises(frappe.ValidationError):
			self.call(
				self.alice,
				"update_schedule",
				event=event,
				remove_tracks=["Main Track"],
			)

	def test_schedule_fork_tracks_schedule_talk_adjust_times_and_publish(self):
		event = str(BuzzEventFactory.create(team=self.team_a).name)
		day = self.event_day(event)
		talk = EventTalkFactory.create(event=event, title="Keynote Talk")

		first = self.call(
			self.alice,
			"update_schedule",
			event=event,
			update_tracks=[{"track": "Main Track", "title": "Main Stage", "capacity": 200}],
			add_tracks=[{"title": "Workshop Room", "capacity": 50}],
			add_items=[
				{"date": day, "start_time": "09:00:00", "talk": str(talk.name)},
				{"date": day, "start_time": "10:30:00", "type": "Break"},
			],
		)

		self.assertIsNotNone(first["schedule"])
		tracks_by_title = {track["title"]: track for track in first["tracks"]}
		self.assertEqual(set(tracks_by_title), {"Main Stage", "Workshop Room"})
		self.assertFalse(tracks_by_title["Main Stage"]["is_standard"])
		self.assertEqual(tracks_by_title["Main Stage"]["capacity"], 200)

		talk_item, break_item = first["items"]
		self.assertEqual(
			(talk_item["title"], talk_item["type"], talk_item["track_title"]),
			("Keynote Talk", "Talk", "Main Stage"),
		)
		self.assertEqual(
			(talk_item["start_time"], talk_item["end_time"], talk_item["duration_minutes"]),
			("09:00:00", "09:30:00", 30),
		)
		self.assertTrue(break_item["all_tracks"])
		self.assertEqual((break_item["title"], break_item["duration_minutes"]), ("Break", 15))

		# Shift start_time (preserving duration) and resize duration_minutes (recomputing end_time).
		second = self.call(
			self.alice,
			"update_schedule",
			event=event,
			is_published=True,
			update_items=[
				{"name": talk_item["name"], "start_time": "09:15:00", "track": "Workshop Room"},
				{"name": break_item["name"], "duration_minutes": 45},
			],
		)
		self.assertTrue(second["is_published"])
		by_name = {item["name"]: item for item in second["items"]}
		self.assertEqual(
			(
				by_name[talk_item["name"]]["start_time"],
				by_name[talk_item["name"]]["end_time"],
				by_name[talk_item["name"]]["duration_minutes"],
				by_name[talk_item["name"]]["track_title"],
			),
			("09:15:00", "09:45:00", 30, "Workshop Room"),
		)
		self.assertEqual(
			(
				by_name[break_item["name"]]["start_time"],
				by_name[break_item["name"]]["end_time"],
				by_name[break_item["name"]]["duration_minutes"],
			),
			("10:30:00", "11:15:00", 45),
		)

		cleaned = self.call(
			self.alice,
			"update_schedule",
			event=event,
			remove_tracks=["Workshop Room"],
			remove_items=[break_item["name"]],
		)
		self.assertEqual(cleaned["items"], [])
		self.assertEqual([track["title"] for track in cleaned["tracks"]], ["Main Stage"])

	def test_schedule_refuses_other_events_talk_and_track(self):
		day = self.event_day(str(self.event_a))
		other_talk = EventTalkFactory.create(event=self.event_b).name
		other_schedule = BuzzScheduleFactory.create(event=str(self.event_b)).name
		other_track = BuzzScheduleTrackFactory.create(schedule=other_schedule).name

		with self.assertRaises(frappe.ValidationError):
			self.call(
				self.alice,
				"update_schedule",
				event=str(self.event_a),
				add_items=[{"date": day, "start_time": "09:00:00", "talk": str(other_talk)}],
			)
		with self.assertRaises(frappe.ValidationError):
			self.call(
				self.alice,
				"update_schedule",
				event=str(self.event_a),
				add_items=[{"date": day, "start_time": "09:00:00", "track": other_track}],
			)


class TestMyBuzzTools(McpToolTestCase):
	def test_events_show_drafts_only_to_their_hosts(self):
		hosted = self.events_of(self.alice)
		self.assertEqual(hosted[str(self.event_a)]["status"], "Draft")
		# The booker holds a ticket to the draft but is not on its team; Bob is on another team.
		self.assertNotIn(str(self.event_a), self.events_of(self.booker))
		self.assertNotIn(str(self.event_a), self.events_of(self.bob))

	def test_published_events_are_labelled_published(self):
		event = str(BuzzEventFactory.create(team=self.team_a).name)
		self.assertEqual(self.events_of(self.alice)[event]["status"], "Published")

	def events_of(self, user: str) -> dict[str, dict]:
		events = self.call(user, "get_my_buzz", resource="events", limit=50)["events"]
		return {str(event["name"]): event for event in events}

	def test_booking_is_a_trimmed_receipt_for_its_buyer_only(self):
		booking = self.call(self.booker, "get_my_buzz", resource="booking", id=self.booking)
		self.assertEqual([ticket["name"] for ticket in booking["tickets"]], [self.ticket])
		self.assertEqual(str(booking["event"]), str(self.event_a))
		self.assertFalse({"doc", "owner", "modified_by", "payments"} & booking.keys())
		# Organizers read guests through list_event_records, not someone else's receipt.
		with self.assertRaises(frappe.PermissionError):
			self.call(self.alice, "get_my_buzz", resource="booking", id=self.booking)

	def test_zoom_link_goes_only_to_the_attendee(self):
		friend_user = UserFactory.create_once("mcp-friend@example.com").name
		# Stored with different casing than the user's address, as typed at checkout.
		friend = EventTicketFactory.create(
			"submitted", event=self.event_a, booking=self.booking, attendee_email="MCP-Friend@example.com"
		).name
		zoom = {"join_url": "https://zoom.example/j/1"}
		with patch("buzz.api.tickets.services.TicketService.zoom_registration", return_value=zoom):
			own = self.call(self.booker, "get_my_buzz", resource="ticket", id=self.ticket)
			booked_for_friend = self.call(self.booker, "get_my_buzz", resource="ticket", id=friend)
			attendee_view = self.call(friend_user, "get_my_buzz", resource="ticket", id=friend)
			with self.assertRaises(REFUSED_ERRORS):
				self.call(self.alice, "get_my_buzz", resource="ticket", id=self.ticket)
		self.assertEqual(own["zoom_join_url"], zoom["join_url"])
		self.assertEqual(attendee_view["zoom_join_url"], zoom["join_url"])
		self.assertIsNone(booked_for_friend["zoom_join_url"])
		self.assertEqual(booked_for_friend["booking"], self.booking)


class TestArgumentRouting(McpToolTestCase):
	def test_null_for_an_unused_argument_is_accepted(self):
		tool = next(tool for tool in all_tools() if tool.name == "get_event_view")
		tool.arguments.model_validate({"event": "1", "view": "overview", "question": None})
		with self.assertRaises(ValidationError):
			tool.arguments.model_validate({"event": "1", "view": "overview", "days": 7})
