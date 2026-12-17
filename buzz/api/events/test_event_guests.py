import json

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from buzz.api.checkin import checkin_ticket, undo_checkin
from buzz.api.events import get_event, get_event_guests, services
from buzz.api.events.exceptions import CannotManageEvent, EventNotFound, ZoneNotFound
from buzz.api.events.guest_zones import zone_checkin_counts
from buzz.events.doctype.event_check_in_zone.event_check_in_zone import enabled_zones
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzFormFactory,
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	EventBookingFactory,
	EventCheckInFactory,
	EventCheckinZoneFactory,
	EventTicketFactory,
	EventTicketTypeFactory,
	TicketAddOnFactory,
	UserFactory,
)


class GuestsTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner = UserFactory.create_once("guests-owner@example.com").name
		cls.team = BuzzTeamFactory.create_owned_by(cls.owner).name

	def setUp(self):
		self.event = str(BuzzEventFactory.create(team=self.team, title="Guest List Event").name)

	def guests_as(self, user: str, **arguments):
		with self.set_user(user):
			return get_event_guests(self.event, **arguments)


class TestGetEventGuests(GuestsTestCase):
	def test_counts_and_lists_the_submitted_tickets(self):
		for email in ("guest-one@example.com", "guest-two@example.com"):
			EventTicketFactory.create("submitted", event=self.event, attendee_email=email)

		guests = self.guests_as(self.owner).__json__()

		self.assertEqual(guests["total"], 2)
		emails = {guest["attendee_email"] for guest in guests["guests"]}
		self.assertEqual(emails, {"guest-one@example.com", "guest-two@example.com"})

	def test_leaves_out_a_ticket_that_was_never_submitted(self):
		EventTicketFactory.create(event=self.event)

		self.assertEqual(self.guests_as(self.owner).total, 0)

	def test_carries_the_add_ons_a_ticket_holds(self):
		add_on = TicketAddOnFactory.create(event=self.event, title="T-Shirt").name
		add_ons = [{"add_on": add_on, "value": "Large"}]
		EventTicketFactory.create("submitted", event=self.event, add_ons=add_ons)

		guest = self.guests_as(self.owner).guests[0]

		self.assertEqual([(row.title, row.value) for row in guest.add_ons], [("T-Shirt", "Large")])

	def test_carries_the_answers_on_the_ticket_and_skips_blank_ones(self):
		answers = [
			{"label": "Company", "fieldname": "company", "value": "Razorpay"},
			{"label": "Role", "fieldname": "role", "value": ""},
		]
		EventTicketFactory.create("submitted", event=self.event, additional_fields=answers)

		guest = self.guests_as(self.owner).guests[0]

		self.assertEqual([(row.label, row.value) for row in guest.answers], [("Company", "Razorpay")])

	def test_names_the_ticket_type_rather_than_its_docname(self):
		ticket_type = EventTicketTypeFactory.create(event=self.event, title="Early Bird").name
		EventTicketFactory.create("submitted", event=self.event, ticket_type=ticket_type)

		self.assertEqual(self.guests_as(self.owner).guests[0].ticket_type, "Early Bird")

	def test_name_narrows_the_page_to_that_ticket(self):
		wanted = EventTicketFactory.create("submitted", event=self.event).name
		EventTicketFactory.create("submitted", event=self.event)

		guests = self.guests_as(self.owner, name=wanted).guests

		self.assertEqual([guest.name for guest in guests], [wanted])

	def test_an_event_with_no_guests_is_empty_rather_than_an_error(self):
		guests = self.guests_as(self.owner)

		self.assertEqual(guests.total, 0)
		self.assertEqual(guests.guests, [])

	def test_names_the_event_for_a_member_who_cannot_edit_it(self):
		"""The header labels the page off this payload, so read access has to be enough."""
		viewer = UserFactory.create_once("guests-viewer@example.com").name
		BuzzTeamMembershipFactory.create(team=self.team, user=viewer, team_role="Viewer")

		self.assertEqual(self.guests_as(viewer).title, "Guest List Event")
		with self.set_user(viewer):
			self.assertFalse(get_event(self.event).can_write)

	def test_a_non_member_cannot_read_the_guest_list(self):
		outsider = UserFactory.create_once("guests-stranger@example.com").name
		EventTicketFactory.create("submitted", event=self.event)

		with self.assertRaises(CannotManageEvent):
			self.guests_as(outsider)

	def test_an_unknown_event_is_not_found(self):
		with self.set_user(self.owner), self.assertRaises(EventNotFound):
			get_event_guests("999999999")


class TestGetEventGuestsTicketTypeFilter(GuestsTestCase):
	def setUp(self):
		super().setUp()
		self.first = self.submit_ticket_on_new_type("early@example.com")
		self.second = self.submit_ticket_on_new_type("late@example.com")

	def test_lists_the_types_the_event_sells(self):
		"""Every type, not only the ones someone has bought — an empty tier is still a filter."""
		unsold = str(EventTicketTypeFactory.create(event=self.event).name)

		filter_fields = self.guests_as(self.owner).filter_fields
		ticket_type = next(field for field in filter_fields if field.key == "ticket_type")

		self.assertLessEqual(
			{self.first, self.second, unsold}, {option.value for option in ticket_type.options}
		)

	def test_narrows_the_list_to_the_chosen_type(self):
		guests = self.guests_as(self.owner, filters=types_filter(self.first))

		self.assertEqual([guest.attendee_email for guest in guests.guests], ["early@example.com"])
		self.assertEqual(guests.matched, 1)
		self.assertEqual(guests.total, 2)

	def test_several_types_are_read_as_any_of_them(self):
		self.assertEqual(self.guests_as(self.owner, filters=types_filter(self.first, self.second)).matched, 2)

	def test_no_chosen_type_is_not_a_filter(self):
		self.assertEqual(len(self.guests_as(self.owner, filters=types_filter()).guests), 2)

	def test_search_and_type_narrow_together(self):
		late = self.guests_as(self.owner, search="late@", filters=types_filter(self.first))
		early = self.guests_as(self.owner, search="early@", filters=types_filter(self.first))

		self.assertEqual((late.matched, early.matched), (0, 1))

	def submit_ticket_on_new_type(self, email: str) -> str:
		"""Each ticket comes on a ticket type of its own."""
		return str(EventTicketFactory.create("submitted", event=self.event, attendee_email=email).ticket_type)


def types_filter(*types: str) -> str:
	return json.dumps([["ticket_type", "in", list(types)]])


class TestGuestZones(GuestsTestCase):
	def setUp(self):
		super().setUp()
		self.vip = str(EventTicketTypeFactory.create(event=self.event).name)
		self.lounge = EventCheckinZoneFactory.create(
			event=self.event, ticket_types=[{"ticket_type": self.vip}]
		).name
		self.general = EventTicketFactory.create("submitted", event=self.event).name
		self.vip_ticket = EventTicketFactory.create("submitted", event=self.event, ticket_type=self.vip).name
		checkin_ticket(self.vip_ticket, zone=self.lounge)

	def test_counts_check_ins_against_the_tickets_each_zone_lets_in(self):
		guests = self.guests_as(self.owner)

		zones = {zone.name: (zone.checked_in, zone.eligible) for zone in guests.zones}
		self.assertEqual(zones[self.lounge], (1, 1))
		self.assertEqual(guests.zones[0].checked_in, 0)
		self.assertEqual(guests.zones[0].eligible, 2)
		self.assertEqual(guests.checked_in_any_zone, 1)

	def test_each_zone_carries_its_colour(self):
		frappe.db.set_value("Event Check-in Zone", self.lounge, "color", "purple")

		colours = {zone.name: zone.color for zone in self.guests_as(self.owner).zones}

		self.assertEqual(colours[self.lounge], "purple")
		self.assertEqual(self.guests_as(self.owner).zones[0].color, "gray")

	def test_gives_each_guest_a_status_per_zone(self):
		guests = {guest.name: guest for guest in self.guests_as(self.owner).guests}

		general = {zone.name: zone for zone in guests[self.general].zones}
		self.assertFalse(general[self.lounge].allowed)
		vip = {zone.name: zone for zone in guests[self.vip_ticket].zones}
		self.assertIsNotNone(vip[self.lounge].checked_in_at)

	def test_a_zone_narrows_the_list_to_the_tickets_it_lets_in(self):
		guests = self.guests_as(self.owner, zone=self.lounge)

		self.assertEqual([guest.name for guest in guests.guests], [self.vip_ticket])

	def test_a_disabled_zone_cannot_narrow_the_list(self):
		frappe.db.set_value("Event Check-in Zone", self.lounge, "enabled", 0)

		with self.assertRaises(ZoneNotFound):
			self.guests_as(self.owner, zone=self.lounge)


class TestZoneCheckinCounts(GuestsTestCase):
	def setUp(self):
		super().setUp()
		self.entrance = frappe.db.get_value("Event Check-in Zone", {"event": self.event, "is_default": 1})
		self.badge = EventCheckinZoneFactory.create("once_per_event", event=self.event).name
		self.ana, self.bo, self.cy = (
			EventTicketFactory.create("submitted", event=self.event).name for _ in range(3)
		)

	def counts(self, zones=None) -> tuple[dict, int]:
		return zone_checkin_counts(self.event, enabled_zones(self.event) if zones is None else zones)

	def scan(self, ticket: str, zone: str, date: str | None = None, **values):
		return EventCheckInFactory.create(
			event=self.event, ticket=ticket, zone=zone, date=date or today(), **values
		)

	def test_a_daily_zone_counts_today_and_a_once_zone_counts_any_day(self):
		yesterday = add_days(today(), -1)
		self.scan(self.ana, self.entrance, yesterday)
		self.scan(self.bo, self.entrance)
		self.scan(self.ana, self.badge, yesterday)
		self.scan(self.cy, self.badge)

		self.assertEqual(self.counts(), ({self.entrance: 1, self.badge: 2}, 3))

	def test_a_guest_in_several_zones_counts_once_in_the_total(self):
		self.scan(self.ana, self.entrance)
		self.scan(self.ana, self.badge)
		self.scan(self.ana, self.entrance)

		self.assertEqual(self.counts(), ({self.entrance: 1, self.badge: 1}, 1))

	def test_cancelled_check_ins_and_tickets_do_not_count(self):
		self.scan(self.ana, self.entrance, docstatus=0)
		self.scan(self.bo, self.badge).cancel()
		self.scan(self.cy, self.entrance)
		frappe.db.set_value("Event Ticket", self.cy, "docstatus", 2)

		self.assertEqual(self.counts(), ({}, 0))

	def test_a_zone_without_check_ins_is_left_out(self):
		self.scan(self.ana, self.badge)

		self.assertEqual(self.counts(), ({self.badge: 1}, 1))

	def test_counts_only_the_zones_asked_for(self):
		self.scan(self.ana, self.entrance)
		self.scan(self.bo, self.badge)
		daily_only = [zone for zone in enabled_zones(self.event) if zone.name == self.entrance]
		once_only = [zone for zone in enabled_zones(self.event) if zone.name == self.badge]

		self.assertEqual(self.counts(daily_only), ({self.entrance: 1}, 1))
		self.assertEqual(self.counts(once_only), ({self.badge: 1}, 1))

	def test_no_zones_count_nothing(self):
		self.scan(self.ana, self.entrance)

		self.assertEqual(self.counts([]), ({}, 0))


class TestGuestCustomFiltersAndCheckIn(GuestsTestCase):
	def setUp(self):
		super().setUp()
		BuzzFormFactory.add_question(
			self.event,
			form_doctype="Event Booking Attendee",
			label="Shirt Size",
			fieldname="shirt_size",
			fieldtype="Select",
			options="S\nM\nL",
		)
		BuzzFormFactory.add_question(
			self.event,
			form_doctype="Event Booking",
			label="Company",
			fieldname="company_name",
			fieldtype="Data",
		)
		self.acme_booking = EventBookingFactory.create(
			event=self.event,
			additional_fields=[{"fieldname": "company_name", "label": "Company", "value": "Acme Corp"}],
		).name
		self.beta_booking = EventBookingFactory.create(
			event=self.event,
			additional_fields=[{"fieldname": "company_name", "label": "Company", "value": "Beta Labs"}],
		).name
		self.alice = EventTicketFactory.create(
			"submitted",
			event=self.event,
			booking=self.acme_booking,
			first_name="Alice",
			attendee_email="alice@acme.test",
			additional_fields=[{"fieldname": "shirt_size", "label": "Shirt Size", "value": "L"}],
		).name
		self.bob = EventTicketFactory.create(
			"submitted",
			event=self.event,
			booking=self.beta_booking,
			first_name="Bob",
			attendee_email="bob@beta.test",
			additional_fields=[{"fieldname": "shirt_size", "label": "Shirt Size", "value": "M"}],
		).name
		self.carol = EventTicketFactory.create(
			"submitted",
			event=self.event,
			first_name="Carol",
			attendee_email="carol@solo.test",
		).name
		checkin_ticket(self.alice)

	def names(self, **arguments) -> set[str]:
		with self.set_user(self.owner):
			return {guest.name for guest in services.event_guests(self.event, **arguments).guests}

	def test_filters_by_ticket_and_booking_custom_questions(self):
		self.assertEqual(self.names(filters=json.dumps([["shirt_size", "in", ["L"]]])), {self.alice})
		self.assertEqual(
			self.names(filters=json.dumps([["shirt_size", "not in", ["L"]]])), {self.bob, self.carol}
		)
		self.assertEqual(self.names(filters=json.dumps([["company_name", "like", "acme"]])), {self.alice})
		self.assertEqual(
			self.names(filters=json.dumps([["company_name", "not like", "acme"]])), {self.bob, self.carol}
		)
		self.assertEqual(self.names(filters=json.dumps([["shirt_size", "is", "not set"]])), {self.carol})

	def test_filters_by_checked_in_and_combines_with_custom_filters_and_paging(self):
		self.assertEqual(self.names(checked_in="1"), {self.alice})
		self.assertEqual(self.names(checked_in="0"), {self.bob, self.carol})
		with self.set_user(self.owner):
			page = services.event_guests(self.event, checked_in="0", limit=1)
			combined = services.event_guests(
				self.event,
				checked_in="0",
				filters=json.dumps([["company_name", "like", "beta"]]),
				search="bob@",
			)
		self.assertEqual(page.matched, 2)
		self.assertTrue(page.has_next_page)
		self.assertEqual([guest.name for guest in combined.guests], [self.bob])
		self.assertEqual(combined.matched, 1)


class TestGuestAttendanceFilter(GuestsTestCase):
	def setUp(self):
		super().setUp()
		self.vip = str(EventTicketTypeFactory.create(event=self.event, title="VIP").name)
		self.lounge = EventCheckinZoneFactory.create(event=self.event, title="Lounge").name
		self.attended_past_day = EventTicketFactory.create(
			"submitted", event=self.event, ticket_type=self.vip, attendee_email="past@example.com"
		).name
		self.attended_other_zone = EventTicketFactory.create(
			"submitted", event=self.event, attendee_email="lounge@example.com"
		).name
		self.undone = EventTicketFactory.create(
			"submitted", event=self.event, attendee_email="undone@example.com"
		).name
		self.absent = EventTicketFactory.create(
			"submitted", event=self.event, ticket_type=self.vip, attendee_email="absent@example.com"
		).name

		EventCheckInFactory.create(
			event=self.event, ticket=self.attended_past_day, date=add_days(today(), -2)
		)
		EventCheckInFactory.create(event=self.event, ticket=self.attended_other_zone, zone=self.lounge)
		checkin_ticket(self.undone)
		undo_checkin(self.undone)

	def filtered(self, *conditions, **arguments):
		return self.guests_as(self.owner, filters=json.dumps(list(conditions)), **arguments)

	def test_exposes_checked_in_filter_field(self):
		field = next(field for field in self.guests_as(self.owner).filter_fields if field.key == "checked_in")
		self.assertEqual([(opt.value, opt.label) for opt in field.options], [("1", "Yes"), ("0", "No")])

	def test_filters_attended_guests_across_dates_and_zones_ignoring_cancelled_checkins(self):
		yes = self.filtered(["checked_in", "in", ["1"]])
		not_no = self.filtered(["checked_in", "not in", ["0"]])
		no = self.filtered(["checked_in", "in", ["0"]])
		not_yes = self.filtered(["checked_in", "not in", ["1"]])

		self.assertEqual(
			{guest.name for guest in yes.guests}, {self.attended_past_day, self.attended_other_zone}
		)
		self.assertEqual({guest.name for guest in not_no.guests}, {guest.name for guest in yes.guests})
		self.assertEqual({guest.name for guest in no.guests}, {self.undone, self.absent})
		self.assertEqual({guest.name for guest in not_yes.guests}, {guest.name for guest in no.guests})
		self.assertEqual((yes.matched, no.matched, yes.total), (2, 2, 4))

	def test_both_or_neither_selection_and_blank_value(self):
		both = self.filtered(["checked_in", "in", ["1", "0"]])
		neither = self.filtered(["checked_in", "not in", ["1", "0"]])
		blank = self.filtered(["checked_in", "in", []])

		self.assertEqual(both.matched, 4)
		self.assertEqual((neither.matched, neither.guests), (0, []))
		self.assertEqual(blank.matched, 4)

	def test_combines_with_ticket_type_and_paging(self):
		page = self.filtered(["checked_in", "in", ["1"]], ["ticket_type", "in", [self.vip]])
		paged = self.filtered(["checked_in", "in", ["1"]], limit=1)

		self.assertEqual([guest.name for guest in page.guests], [self.attended_past_day])
		self.assertEqual(page.matched, 1)
		self.assertEqual(paged.matched, 2)
		self.assertTrue(paged.has_next_page)
