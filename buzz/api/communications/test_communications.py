import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, getdate, now_datetime, today

from buzz.api.checkin import checkin_ticket, undo_checkin
from buzz.api.communications import (
	count_recipients,
	get_event_communications,
	send_communication,
	update_support_email,
)
from buzz.api.communications.exceptions import CannotSendCommunication, NoRecipients
from buzz.api.events.exceptions import CannotManageEvent
from buzz.api.filters.exceptions import InvalidFilter
from buzz.api.teams.exceptions import CannotEditTeam
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzFormFactory,
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	EventCheckInFactory,
	EventCheckinZoneFactory,
	EventSponsorFactory,
	EventTicketFactory,
	TalkProposalFactory,
	UserFactory,
)
from buzz.tests.utils import html_part, mute_outgoing_email, queued_emails, queued_recipients
from buzz.users import email_of


class CommunicationsTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = UserFactory.create_once("comms-owner@example.com").name
		cls.viewer = UserFactory.create_once("comms-viewer@example.com").name
		cls.manager = UserFactory.create_once("comms-manager@example.com").name
		# The list reads User.full_name, so the test pins it rather than trusting a cached name.
		frappe.db.set_value(
			"User", cls.manager, {"first_name": "Mira", "last_name": "Sender", "full_name": "Mira Sender"}
		)
		cls.team = BuzzTeamFactory.create_owned_by(cls.owner).name
		BuzzTeamMembershipFactory.create(team=cls.team, user=cls.viewer, team_role="Viewer")
		BuzzTeamMembershipFactory.create(team=cls.team, user=cls.manager, team_role="Manager")

	def setUp(self):
		mute_outgoing_email(self)
		self.event = str(BuzzEventFactory.create(team=self.team).name)

	def issue_ticket(self, attendee_email: str, **values) -> str:
		return EventTicketFactory.create(
			"submitted", event=self.event, attendee_email=attendee_email, **values
		).name

	def create_talk_proposal(self, speaker_email: str) -> str:
		speakers = [{"first_name": "Speaker", "email": speaker_email}]
		return TalkProposalFactory.create(event=self.event, speakers=speakers).name

	def set_support_email(self, support_email: str | None):
		BuzzTeamFactory.set_settings(self.team, {"support_email": support_email})


class TestCountRecipients(CommunicationsTestCase):
	def test_counts_every_submitted_ticket_holder_once(self):
		self.issue_ticket("one@example.com")
		self.issue_ticket("two@example.com")
		self.issue_ticket("one@example.com")  # a second ticket, same address
		EventTicketFactory.create(
			event=self.event, attendee_email="draft@example.com"
		)  # still being paid for

		self.assertEqual(self.count("Guests"), 2)

	def test_narrows_guests_by_ticket_type(self):
		ticket = EventTicketFactory.create("submitted", event=self.event, attendee_email="tiered@example.com")
		self.issue_ticket("other@example.com")

		self.assertEqual(self.count("Guests", ["ticket_type", "in", [str(ticket.ticket_type)]]), 1)

	def test_narrows_guests_by_a_ticket_question(self):
		BuzzFormFactory.add_question(self.event, "Event Booking Attendee", label="Diet")
		self.issue_ticket("veg@example.com", additional_fields=[{"fieldname": "diet", "value": "Veg"}])
		self.issue_ticket("vegan@example.com", additional_fields=[{"fieldname": "diet", "value": "Vegan"}])
		self.issue_ticket("blank@example.com")

		self.assertEqual(self.count("Guests", ["diet", "=", "Veg"]), 1)
		self.assertEqual(self.count("Guests", ["diet", "is", "set"]), 2)

	def test_narrows_guests_by_checked_in(self):
		lounge = EventCheckinZoneFactory.create(event=self.event, title="Lounge").name
		first = self.issue_ticket("attended@example.com")
		duplicate = self.issue_ticket("attended@example.com")
		second = self.issue_ticket("lounge@example.com")
		undone = self.issue_ticket("undone@example.com")
		self.issue_ticket("absent@example.com")

		EventCheckInFactory.create(event=self.event, ticket=first, date=add_days(today(), -1))
		EventCheckInFactory.create(event=self.event, ticket=duplicate)
		EventCheckInFactory.create(event=self.event, ticket=second, zone=lounge)
		checkin_ticket(undone)
		undo_checkin(undone)

		self.assertEqual(self.count("Guests", ["checked_in", "in", ["1"]]), 2)
		self.assertEqual(self.count("Guests", ["checked_in", "not in", ["0"]]), 2)
		self.assertEqual(self.count("Guests", ["checked_in", "in", ["0"]]), 2)
		self.assertEqual(self.count("Guests", ["checked_in", "in", ["1", "0"]]), 4)
		self.assertEqual(self.count("Guests", ["checked_in", "not in", ["1", "0"]]), 0)

	def test_counts_proposal_speakers_once(self):
		self.create_talk_proposal("speaker@example.com")
		self.create_talk_proposal("speaker@example.com")
		self.create_talk_proposal("second@example.com")

		self.assertEqual(self.count("Speakers"), 2)

	def test_narrows_speakers_by_proposal_status(self):
		accepted = self.create_talk_proposal("yes@example.com")
		self.create_talk_proposal("pending@example.com")
		frappe.db.set_value("Talk Proposal", accepted, "status", "Accepted")

		self.assertEqual(self.count("Speakers", ["status", "in", ["Accepted"]]), 1)

	def test_counts_sponsor_contacts_and_skips_a_sponsor_without_one(self):
		EventSponsorFactory.create(event=self.event, contact_email="gold@example.com")
		EventSponsorFactory.create(event=self.event, contact_email="silver@example.com")
		EventSponsorFactory.create(event=self.event)

		self.assertEqual(self.count("Sponsors"), 2)

	def test_narrows_sponsors_by_tier(self):
		gold = EventSponsorFactory.create(event=self.event, contact_email="gold@example.com")
		EventSponsorFactory.create(event=self.event, contact_email="silver@example.com")

		self.assertEqual(self.count("Sponsors", ["tier", "in", [str(gold.tier)]]), 1)

	def test_an_unknown_filter_field_is_refused(self):
		with self.assertRaises(InvalidFilter):
			self.count("Guests", ["status", "in", ["Accepted"]])

	def count(self, audience: str, *conditions) -> int:
		filters = json.dumps(list(conditions)) if conditions else None
		with self.set_user(self.owner):
			return count_recipients(self.event, audience, filters).count

	def test_an_outsider_is_refused(self):
		outsider = UserFactory.create_once("comms-outsider@example.com").name

		with self.set_user(outsider), self.assertRaises(CannotManageEvent):
			count_recipients(self.event, "Guests")


class TestSendCommunication(CommunicationsTestCase):
	def test_queues_one_email_per_guest_with_the_team_reply_to(self):
		self.set_support_email("help@example.com")
		self.issue_ticket("a@example.com")
		self.issue_ticket("b@example.com")

		with self.set_user(self.manager):
			sent = send_communication(self.event, "Guests", "<p>Doors open at 9.</p>", subject="Doors")

		self.assertEqual(sent.recipient_count, 2)
		self.assertEqual(queued_recipients(sent.name), {"a@example.com", "b@example.com"})
		self.assertIn("Reply-To: help@example.com", queued_emails(sent.name)[0].message)

	def test_without_a_support_email_replies_go_to_the_sender(self):
		self.set_support_email(None)
		self.issue_ticket("c@example.com")

		with self.set_user(self.manager):
			sent = send_communication(self.event, "Guests", "<p>Hi</p>")

		self.assertIn(f"Reply-To: {email_of(self.manager)}", queued_emails(sent.name)[0].message)

	def test_a_schedule_lands_on_the_queue_as_send_after(self):
		self.issue_ticket("later@example.com")
		later = add_to_date(now_datetime(), hours=2).replace(microsecond=0)

		with self.set_user(self.manager):
			sent = send_communication(self.event, "Guests", "<p>Soon.</p>", scheduled_at=later)

		self.assertEqual(sent.scheduled_at, later)
		self.assertEqual(queued_emails(sent.name)[0].send_after, later)

	def test_no_subject_falls_back_to_the_event_title(self):
		title = "Comms Launch Night"
		frappe.db.set_value("Buzz Event", self.event, "title", title)
		frappe.clear_document_cache("Buzz Event", self.event)
		self.issue_ticket("titled@example.com")

		with self.set_user(self.manager):
			sent = send_communication(self.event, "Guests", "<p>Hi</p>")

		self.assertEqual(sent.subject, "")
		self.assertIn(f"Subject: {title}", queued_emails(sent.name)[0].message)

	def test_stores_the_filters_it_was_sent_with(self):
		self.issue_ticket("kept@example.com")
		filters = json.dumps([["ticket_type", "in", []]])

		with self.set_user(self.manager):
			sent = send_communication(self.event, "Guests", "<p>Hi</p>", filters=filters)

		self.assertEqual(sent.filters, filters)
		self.assertEqual(sent.recipient_count, 1)

	def test_nobody_to_send_to_is_refused(self):
		with self.set_user(self.manager), self.assertRaises(NoRecipients):
			send_communication(self.event, "Speakers", "<p>Hi</p>")

	def test_sends_only_to_checked_in_guests(self):
		attended = self.issue_ticket("here@example.com")
		self.issue_ticket("missing@example.com")
		filters = json.dumps([["checked_in", "in", ["1"]]])

		with self.set_user(self.manager), self.assertRaises(NoRecipients):
			send_communication(self.event, "Guests", "<p>Thanks!</p>", filters=filters)

		EventCheckInFactory.create(event=self.event, ticket=attended)
		with self.set_user(self.manager):
			sent = send_communication(self.event, "Guests", "<p>Thanks!</p>", filters=filters)

		self.assertEqual(sent.recipient_count, 1)
		self.assertEqual(sent.filters, filters)
		self.assertEqual(queued_recipients(sent.name), {"here@example.com"})

	def test_a_viewer_cannot_send(self):
		self.issue_ticket("v@example.com")

		with self.set_user(self.viewer), self.assertRaises(CannotSendCommunication):
			send_communication(self.event, "Guests", "<p>Hi</p>")


class TestGetEventCommunications(CommunicationsTestCase):
	def test_lists_what_was_sent_newest_first_with_the_sender(self):
		self.issue_ticket("list@example.com")
		with self.set_user(self.manager):
			first = send_communication(self.event, "Guests", "<p>One</p>", subject="First")
			second = send_communication(self.event, "Guests", "<p>Two</p>", subject="Second")

		with self.set_user(self.viewer):
			page = get_event_communications(self.event)

		self.assertEqual([row.name for row in page.communications], [second.name, first.name])
		self.assertEqual(page.communications[0].sent_by, "Mira Sender")
		self.assertFalse(page.can_write)
		self.assertFalse(page.can_edit_settings)

	def test_carries_the_filter_options_and_the_support_email(self):
		self.set_support_email("team@example.com")
		self.issue_ticket("opt@example.com")

		with self.set_user(self.owner):
			page = get_event_communications(self.event)

		self.assertEqual(page.support_email, "team@example.com")
		self.assertEqual(set(page.filter_fields), {"Guests", "Speakers", "Sponsors"})
		guest_keys = [field.key for field in page.filter_fields["Guests"]]
		self.assertIn("checked_in", guest_keys)
		statuses = next(field for field in page.filter_fields["Speakers"] if field.key == "status")
		self.assertIn("Accepted", [option.value for option in statuses.options])
		self.assertTrue(page.can_edit_settings)


class TestSenderName(CommunicationsTestCase):
	def test_a_middle_name_reads_the_same_on_send_and_list(self):
		sender = UserFactory.create_once("comms-middle-name@example.com")
		sender.update({"first_name": "Ada", "middle_name": "Byron", "last_name": "Lovelace"})
		sender.save(ignore_permissions=True)
		BuzzTeamMembershipFactory.create(team=self.team, user=sender.name, team_role="Manager")
		self.issue_ticket("middle@example.com")

		with self.set_user(sender.name):
			sent = send_communication(self.event, "Guests", "<p>Hi</p>")
			listed = get_event_communications(self.event).communications[0]

		self.assertEqual((sent.sent_by, listed.sent_by), ("Ada Byron Lovelace", "Ada Byron Lovelace"))


class TestUpdateSupportEmail(CommunicationsTestCase):
	def test_an_owner_sets_the_team_support_email(self):
		with self.set_user(self.owner):
			update_support_email(self.event, "reply@example.com")

		self.assertEqual(
			frappe.db.get_value("Buzz Team Settings", self.team, "support_email"), "reply@example.com"
		)

	def test_clearing_it_stops_showing_it_on_event_pages(self):
		BuzzTeamFactory.set_settings(
			self.team, {"support_email": "reply@example.com", "show_support_email": 1}
		)
		with self.set_user(self.owner):
			update_support_email(self.event, "")

		self.assertFalse(frappe.db.get_value("Buzz Team Settings", self.team, "show_support_email"))

	def test_a_manager_cannot(self):
		with self.set_user(self.manager), self.assertRaises(CannotEditTeam):
			update_support_email(self.event, "reply@example.com")

	def test_a_bad_address_is_refused(self):
		with self.set_user(self.owner), self.assertRaises(frappe.InvalidEmailAddressError):
			update_support_email(self.event, "not-an-email")


class TestCommunicationTemplate(CommunicationsTestCase):
	def test_wraps_the_message_in_the_event_header_and_footer(self):
		title, route = "Comms Template Night", f"comms-{frappe.generate_hash(length=6)}"
		html = self.sent_email_html(title=title, route=route)

		self.assertIn(title, html)
		self.assertIn("Bring a jacket.", html)
		self.assertIn("View event", html)
		self.assertIn(f"/events/{route}", html)
		self.assertIn("reply to this email", html)
		self.assertNotIn("Unsubscribe", html)

	def test_the_header_shows_the_weekday_and_date_beside_the_time(self):
		day = add_days(today(), 30)
		html = self.sent_email_html(start_date=day, end_date=day)

		self.assertIn(getdate(day).strftime("%a, %-d %b · "), html)

	def test_shows_the_banner_only_when_the_event_has_one(self):
		self.assertNotIn("data-banner", self.sent_email_html())

	def test_shows_the_banner_when_the_event_has_one(self):
		html = self.sent_email_html(banner_image="/files/banner.png")

		self.assertIn("/files/banner.png", html)

	def sent_email_html(self, **event_values) -> str:
		if event_values:
			frappe.db.set_value("Buzz Event", self.event, event_values)
			frappe.clear_document_cache("Buzz Event", self.event)
		self.issue_ticket("template@example.com")
		with self.set_user(self.manager):
			sent = send_communication(self.event, "Guests", "<p>Bring a jacket.</p>")
		return html_part(queued_emails(sent.name)[0].message)
