# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

from datetime import datetime
from unittest.mock import patch

import frappe
from bwh_payments import api as payments
from bwh_payments import testing as payment_testing
from frappe.utils import get_datetime

from buzz.api.booking.event_data import build_event_booking_data
from buzz.api.booking.exceptions import PaymentsClosed, PayoutsRequiredToApprove
from buzz.api.booking.requests import approve_request, get_request_payment_link, resend_payment_link
from buzz.api.booking.services import get_booking_access_token
from buzz.api.discovery import services as discovery
from buzz.api.events import get_event_ticket_types
from buzz.api.payouts import (
	cancel_removal,
	get_payout_account,
	get_payout_removal,
	get_removal_preview,
	refresh_payout_account,
	remove_now,
	schedule_removal,
	submit_payout_account,
)
from buzz.api.payouts.exceptions import NotTeamOwner
from buzz.api.payouts.test_payouts import DETAILS, PayoutApiTestCase
from buzz.events.doctype.buzz_form.form_types import is_registration_closed
from buzz.events.doctype.buzz_team import team_page
from buzz.events.doctype.payout_account_removal.closing import settle_event
from buzz.events.doctype.payout_account_removal.exceptions import (
	NoPayoutAccountToRemove,
	RemovalAlreadyScheduled,
	RemovalBlocked,
	RemovalNotScheduled,
)
from buzz.events.doctype.payout_account_removal.payout_account_removal import (
	removal_time,
	remove_due_accounts,
)
from buzz.tasks import unpublish_ticket_types_after_last_date
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzFormFactory,
	BuzzTeamFactory,
	BuzzTeamMembershipFactory,
	EventBookingFactory,
	EventTicketTypeFactory,
	TicketAddOnFactory,
	TicketCancellationRequestFactory,
	UserFactory,
)

SCHEDULED_AT = "2026-12-25 15:00:00"
REMOVE_AT = "2027-01-02 01:00:00"


class RemovalTestCase(PayoutApiTestCase):
	"""A team with an Active account and one event selling paid tickets, on 25 December."""

	def setUp(self):
		super().setUp()
		self.enterContext(self.freeze_time(SCHEDULED_AT))
		self.account = self.active_account()
		self.paid_event = self.create_event()
		self.paid_ticket = self.sell(self.paid_event)

	def active_account(self) -> str:
		with self.set_user("Administrator"):
			return payment_testing.create_test_linked_account("Buzz Team", self.team, self.gateway)

	def create_event(self, **fields) -> str:
		with self.set_user("Administrator"):
			fields.setdefault("payment_gateways", [{"payment_gateway": self.gateway}])
			event = str(BuzzEventFactory.create(team=self.team, **fields).name)
			frappe.db.set_value(
				"Buzz Form", {"event": event, "form_doctype": "Event Booking"}, {"publish": 1}
			)
			return event

	def sell(self, event: str, price: int = 1000, **fields) -> str:
		with self.set_user("Administrator"):
			prices = [{"currency": "INR", "price": price}]
			return EventTicketTypeFactory.create(event=event, prices=prices, **fields).name

	def book(self) -> object:
		"""A paid booking, whose share is on hold."""
		with self.set_user("Administrator"):
			booking = EventBookingFactory.create(
				event=self.paid_event,
				buyer_email="asha@example.com",
				buyer_phone="9876543210",
				attendees=[{"ticket_type": self.paid_ticket, "first_name": "Asha", "email": "a@example.com"}],
			)
			self.pay_for_booking(booking)
			return booking

	def release_money(self, booking):
		with self.set_user("Administrator"), self.freeze_time("2026-12-29 12:00:00"):
			frappe.get_doc("Gateway Payment Request", self.last_request(booking).name).update_splits()

	def ask_to_cancel(self, booking) -> str:
		with self.set_user("Administrator"):
			return TicketCancellationRequestFactory.create(booking=booking.name, cancel_full_booking=1).name

	def run_nightly(self, at: str = REMOVE_AT):
		with self.set_user("Administrator"), self.freeze_time(at):
			remove_due_accounts()

	def closed_by(self, event: str) -> str | None:
		return frappe.db.get_value("Buzz Event", event, "payout_removal")

	def status_of(self, removal: str) -> str:
		return frappe.db.get_value("Payout Account Removal", removal, "status")

	def account_status(self, account: str) -> str:
		return frappe.db.get_value("Gateway Linked Account", account, "status")

	def subjects(self) -> list[str]:
		return [call.kwargs.get("subject") for call in self.sendmail.call_args_list]

	def submit_new_account(self) -> str:
		return submit_payout_account(self.team, DETAILS).name

	def activate(self, account: str):
		with self.set_user("Administrator"):
			doc = frappe.get_doc("Gateway Linked Account", account)
			doc.update({"status": "Active", "account_id": f"child_{account}"})
			doc.save(ignore_permissions=True)


class TestRemovalTime(RemovalTestCase):
	def test_first_one_am_at_least_seven_full_days_away(self):
		cases = (
			("2026-12-25 15:00:00", "2027-01-02 01:00:00"),
			("2026-12-25 00:59:59", "2027-01-01 01:00:00"),
			("2026-12-25 01:00:00", "2027-01-01 01:00:00"),
			("2026-12-25 01:00:01", "2027-01-02 01:00:00"),
			("2026-12-25 23:59:59", "2027-01-02 01:00:00"),
			("2026-12-26 00:00:00", "2027-01-02 01:00:00"),
		)
		for scheduled_at, removed_at in cases:
			with self.subTest(scheduled_at):
				self.assertEqual(removal_time(get_datetime(scheduled_at)), get_datetime(removed_at))


class TestScheduling(RemovalTestCase):
	def test_closes_registration_for_paid_events_only(self):
		free = self.create_event()
		draft = self.create_event(is_published=0)
		self.sell(draft)
		with_add_on = self.create_event()
		with self.set_user("Administrator"):
			TicketAddOnFactory.create(event=with_add_on, price=100, currency="INR", enabled=1)
		other_gateway = self.create_event(payment_gateways=[{"payment_gateway": self.other_gateway}])
		self.sell(other_gateway)
		opted_out = self.create_event()
		self.sell(opted_out)
		frappe.db.set_value("Buzz Event", opted_out, "disable_split_payments", 1)
		ended = self.create_event(start_date="2026-12-01", end_date="2026-12-01")
		self.sell(ended)

		removal = schedule_removal(self.team)

		closed = {event: self.closed_by(event) for event in (self.paid_event, draft, with_add_on)}
		self.assertEqual(set(closed.values()), {removal.name})
		for event in (free, other_gateway, opted_out, ended):
			self.assertIsNone(self.closed_by(event))
		self.assertEqual({row.name for row in removal.events}, set(closed))
		self.assertEqual((removal.status, removal.remove_at), ("Scheduled", get_datetime(REMOVE_AT)))
		self.assertEqual(self.account_status(self.account), "Active")

	def test_closing_and_reopening_leave_the_event_unmodified(self):
		modified = frappe.db.get_value("Buzz Event", self.paid_event, "modified")

		for call in (schedule_removal, cancel_removal):
			with self.subTest(call.__name__), self.freeze_time("2026-12-25 16:00:00"):
				call(self.team)

				self.assertEqual(frappe.db.get_value("Buzz Event", self.paid_event, "modified"), modified)

	def test_the_team_sees_the_removal_on_the_event(self):
		free = self.create_event()
		with self.set_user("Administrator"):
			manager = UserFactory.create_once("removal-viewer@example.com").name
			BuzzTeamMembershipFactory.create(team=self.team, user=manager, team_role="Manager")
		schedule_removal(self.team)

		for status in ("Scheduled", "Removed"):
			with self.subTest(status), self.set_user(manager):
				closed = get_event_ticket_types(self.paid_event).payouts.removal.model_dump()
				untouched = get_event_ticket_types(free).payouts.removal

				expected = {"status": status, "remove_at": get_datetime(REMOVE_AT), "closes_event": True}
				self.assertEqual(closed, expected)
				self.assertFalse(untouched.closes_event)
			self.run_nightly()

	def test_every_reader_sees_registration_closed(self):
		route = frappe.db.get_value("Buzz Event", self.paid_event, "route")
		self.assertFalse(build_event_booking_data(route).registrations_closed)

		schedule_removal(self.team)

		self.assertTrue(build_event_booking_data(route).registrations_closed)
		self.assertTrue(get_event_ticket_types(self.paid_event).registrations_closed)
		# The team page and discovery read event rows, not documents.
		form = frappe._dict(publish=1, auto_close_at=None)
		for fields in (team_page.EVENT_FIELDS, discovery.EVENT_FIELDS):
			(row,) = frappe.get_all("Buzz Event", {"name": self.paid_event}, fields)
			self.assertTrue(is_registration_closed(form, row))

	def test_an_open_checkout_still_confirms(self):
		with self.set_user("Administrator"):
			booking = EventBookingFactory.create(
				event=self.paid_event,
				buyer_email="asha@example.com",
				buyer_phone="9876543210",
				attendees=[{"ticket_type": self.paid_ticket, "first_name": "Asha", "email": "a@example.com"}],
			)
			self.check_out(booking)
		schedule_removal(self.team)

		with self.set_user("Administrator"):
			payment_testing.pay(self.last_request(booking).name)

		self.assertEqual(frappe.db.get_value("Event Booking", booking.name, "docstatus"), 1)

	def test_saving_an_event_cannot_reopen_it(self):
		removal = schedule_removal(self.team)

		with self.set_user("Administrator"):
			event = frappe.get_doc("Buzz Event", self.paid_event)
			event.payout_removal = None
			event.save()

		self.assertEqual(self.closed_by(self.paid_event), removal.name)

	def test_a_save_reads_the_closing_under_a_lock(self):
		"""So a save cannot write back what a schedule or cancel changed meanwhile."""
		event = frappe.get_doc("Buzz Event", self.paid_event)

		with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
			event.keep_payout_removal()

		self.assertIn("for update", str(sql.call_args_list).lower())

	def test_twice_is_refused(self):
		schedule_removal(self.team)

		with self.assertRaises(RemovalAlreadyScheduled):
			schedule_removal(self.team)
		self.assertEqual(frappe.db.count("Payout Account Removal", {"team": self.team}), 1)

	def test_needs_an_active_account(self):
		frappe.db.set_value("Gateway Linked Account", self.account, "status", "Pending")

		for call in (schedule_removal, get_removal_preview):
			with self.subTest(call.__name__), self.assertRaises(NoPayoutAccountToRemove):
				call(self.team)

	def test_tells_the_owners_with_the_date_and_the_team_escaped(self):
		frappe.db.set_value("Buzz Team", self.team, "team_name", "<b>Asha</b>")

		schedule_removal(self.team)

		self.assertEqual(self.subjects(), ["Payout account removal scheduled"])
		message = self.sendmail.call_args.kwargs["args"]["message"]
		for expected in ("&lt;b&gt;Asha&lt;/b&gt;", "2 January 2027, 1:00 AM", "Registration is now closed"):
			self.assertIn(expected, message)

	def test_only_an_owner_may(self):
		for team_role in ("Admin", "Manager", "Viewer", None):
			with self.set_user("Administrator"):
				user = UserFactory.create_once(f"removal-{team_role or 'outsider'}@example.com").name
				if team_role:
					BuzzTeamMembershipFactory.create(team=self.team, user=user, team_role=team_role)
			calls = (get_removal_preview, get_payout_removal, schedule_removal, cancel_removal, remove_now)
			for call in calls:
				with (
					self.subTest(f"{team_role} {call.__name__}"),
					self.set_user(user),
					self.assertRaises(NotTeamOwner),
				):
					call(self.team)


class TestRemovalFigures(RemovalTestCase):
	def test_preview_shows_what_closes_and_what_is_open(self):
		booking = self.book()
		self.ask_to_cancel(booking)

		preview = get_removal_preview(self.team)

		(event,) = preview.events
		self.assertEqual((event.name, event.tickets_sold, event.open_requests), (self.paid_event, 1, 1))
		self.assertEqual([(m.currency, m.amount) for m in event.money_on_hold], [("INR", 900)])
		self.assertEqual(event.hold_until, datetime(2026, 12, 27, 15))
		self.assertEqual(preview.money_on_hold, event.money_on_hold)
		self.assertEqual((preview.open_requests, preview.other_events), (1, []))
		self.assertEqual(preview.remove_at, get_datetime(REMOVE_AT))
		self.assertIsNone(self.closed_by(self.paid_event))

	def test_an_event_left_open_with_money_is_listed_apart(self):
		self.book()
		frappe.db.set_value("Event Ticket Type", self.paid_ticket, "is_published", 0)

		preview = get_removal_preview(self.team)

		self.assertEqual(preview.events, [])
		self.assertEqual([row.name for row in preview.other_events], [self.paid_event])

	def test_reading_makes_no_gateway_call_and_takes_no_lock(self):
		self.book()
		schedule_removal(self.team)

		with (
			patch("bwh_payments.api.sync_linked_account") as sync,
			patch("bwh_payments.api.get_linked_account_summary") as summary,
			patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql,
		):
			get_payout_removal(self.team)

		sync.assert_not_called()
		summary.assert_not_called()
		self.assertNotIn("for update", str(sql.call_args_list).lower())

	def test_queries_do_not_grow_with_events(self):
		schedule_removal(self.team)
		get_payout_removal(self.team)
		one = self.count_queries(lambda: get_payout_removal(self.team))
		for _number in range(3):
			event = self.create_event()
			frappe.db.set_value("Buzz Event", event, "payout_removal", get_payout_removal(self.team).name)

		self.assertEqual(self.count_queries(lambda: get_payout_removal(self.team)), one)

	def count_queries(self, call) -> int:
		with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
			call()
		return sql.call_count


class TestCancelling(RemovalTestCase):
	def test_reopens_only_what_the_removal_closed(self):
		closed_by_team = self.create_event()
		self.sell(closed_by_team)
		BuzzFormFactory.set_registration_cutoff(closed_by_team, "2026-12-01 00:00:00")
		schedule_removal(self.team)

		self.assertIsNone(cancel_removal(self.team))

		self.assertIsNone(self.closed_by(self.paid_event))
		self.assertTrue(get_event_ticket_types(closed_by_team).registrations_closed)
		self.assertFalse(get_event_ticket_types(self.paid_event).registrations_closed)
		self.assertIn("Payout account removal cancelled", self.subjects())

	def test_drops_the_new_account_in_review(self):
		removal = schedule_removal(self.team)
		new_account = self.submit_new_account()

		cancel_removal(self.team)

		self.assertEqual(self.account_status(new_account), "Removed")
		self.assertEqual(self.account_status(self.account), "Active")
		self.assertEqual(self.status_of(removal.name), "Cancelled")

	def test_without_a_scheduled_removal_is_refused(self):
		for call in (cancel_removal, remove_now):
			with self.subTest(call.__name__), self.assertRaises(RemovalNotScheduled):
				call(self.team)


class TestNightlyRemoval(RemovalTestCase):
	def test_not_before_it_is_due(self):
		removal = schedule_removal(self.team)

		self.run_nightly("2027-01-01 01:00:00")

		self.assertEqual(self.status_of(removal.name), "Scheduled")

	def test_removes_and_keeps_the_events_closed(self):
		removal = schedule_removal(self.team)

		self.run_nightly()

		self.assertEqual(self.status_of(removal.name), "Removed")
		self.assertEqual(self.account_status(self.account), "Removed")
		self.assertEqual(self.closed_by(self.paid_event), removal.name)
		self.assertIn("Payout account removed", self.subjects())
		shown = get_payout_removal(self.team)
		self.assertEqual((shown.status, [row.name for row in shown.events]), ("Removed", [self.paid_event]))

	def test_money_on_hold_is_retried_and_told_once(self):
		booking = self.book()
		removal = schedule_removal(self.team)

		self.run_nightly()
		self.run_nightly("2027-01-03 01:00:00")

		self.assertEqual(self.status_of(removal.name), "Scheduled")
		self.assertEqual(self.subjects().count("Payout account removal delayed"), 1)

		self.release_money(booking)
		self.run_nightly("2027-01-04 01:00:00")

		self.assertEqual(self.status_of(removal.name), "Removed")

	def test_waits_for_an_open_cancellation_request_on_any_event(self):
		booking = self.book()
		self.release_money(booking)
		request = self.ask_to_cancel(booking)
		# The event no longer sells anything paid, so the removal does not close it.
		frappe.db.set_value("Event Ticket Type", self.paid_ticket, "is_published", 0)
		removal = schedule_removal(self.team)

		self.run_nightly()
		self.assertEqual(self.status_of(removal.name), "Scheduled")

		frappe.db.set_value("Ticket Cancellation Request", request, "status", "Rejected")
		self.run_nightly()
		self.assertEqual(self.status_of(removal.name), "Removed")

	def test_one_failure_does_not_stop_the_rest(self):
		removal = schedule_removal(self.team)
		first_account = self.account
		self.team = self.make_team()
		self.account = self.active_account()
		other = schedule_removal(self.team)
		remove = payments.remove_linked_account

		def fail_the_first(account):
			if account == first_account:
				raise RuntimeError("boom")
			remove(account)

		with (
			patch("bwh_payments.api.remove_linked_account", side_effect=fail_the_first),
			patch("frappe.log_error") as log_error,
		):
			self.run_nightly()

		self.assertEqual(self.status_of(removal.name), "Scheduled")
		self.assertEqual(self.status_of(other.name), "Removed")
		log_error.assert_called_once()
		self.assertEqual(log_error.call_args.kwargs["reference_name"], removal.name)

	def make_team(self) -> str:
		with self.set_user("Administrator"):
			return BuzzTeamFactory.create_owned_by(self.owner).name

	def test_a_deadlock_does_not_stop_the_rest(self):
		removal = schedule_removal(self.team)
		first_account = self.account
		self.team = self.make_team()
		self.account = self.active_account()
		other = schedule_removal(self.team)
		remove = payments.remove_linked_account
		rollback = frappe.db.rollback

		def deadlock_on_the_first(account):
			if account == first_account:
				raise frappe.QueryDeadlockError("deadlock")
			remove(account)

		def rollback_after_a_deadlock(*args, **kwargs):
			# The deadlock ended the transaction, and its savepoints with it.
			if kwargs.get("save_point"):
				raise RuntimeError("SAVEPOINT does not exist")
			rollback(*args, **kwargs)

		with (
			patch("bwh_payments.api.remove_linked_account", side_effect=deadlock_on_the_first),
			patch.object(frappe.db, "rollback", side_effect=rollback_after_a_deadlock),
			patch("frappe.log_error"),
		):
			self.run_nightly()

		self.assertEqual(self.status_of(removal.name), "Scheduled")
		self.assertEqual(self.status_of(other.name), "Removed")

	def test_one_cancelled_meanwhile_is_left_alone(self):
		removal = schedule_removal(self.team)
		cancel_removal(self.team)

		with patch("frappe.get_all", return_value=[removal.name]):
			self.run_nightly()

		self.assertEqual(self.account_status(self.account), "Active")

	def test_remove_now_waits_for_nothing_but_what_is_open(self):
		booking = self.book()
		schedule_removal(self.team)

		with self.assertRaisesRegex(RemovalBlocked, "still to be paid out"):
			remove_now(self.team)
		self.release_money(booking)
		removed = remove_now(self.team)

		self.assertEqual((removed.status, self.account_status(self.account)), ("Removed", "Removed"))


class TestReplacing(RemovalTestCase):
	def test_the_new_account_is_shown_beside_the_old_one(self):
		schedule_removal(self.team)

		new_account = self.submit_new_account()

		removal = get_payout_removal(self.team)
		self.assertEqual((removal.account.name, removal.next_account.name), (self.account, new_account))
		self.assertEqual(get_payout_account(self.team).name, self.account)
		self.assertEqual(frappe.db.get_value("Gateway Linked Account", new_account, "replaces"), self.account)

	def test_refresh_follows_the_new_account_until_it_takes_over(self):
		removal = schedule_removal(self.team)
		new_account = self.submit_new_account()
		reference = frappe.db.get_value("Gateway Linked Account", new_account, "gateway_reference")
		payment_testing.StubPayUClient.set_sub_account(
			frappe.parse_json(reference)["mid"], True, "pg_key_new", []
		)

		current = refresh_payout_account(self.team)

		self.assertEqual((current.name, current.status), (new_account, "Active"))
		self.assertEqual(self.status_of(removal.name), "Replaced")
		self.assertEqual(self.account_status(self.account), "Removed")
		self.assertIsNone(self.closed_by(self.paid_event))
		self.assertIsNone(get_payout_removal(self.team))
		self.assertIn("Payout account replaced", self.subjects())

	def test_setting_up_again_after_removal_reopens_the_events(self):
		removal = schedule_removal(self.team)
		self.run_nightly()

		new_account = self.submit_new_account()
		self.assertEqual(get_payout_removal(self.team).next_account.name, new_account)
		self.assertEqual(self.closed_by(self.paid_event), removal.name)
		self.activate(new_account)

		self.assertIsNone(self.closed_by(self.paid_event))
		self.assertEqual(self.status_of(removal.name), "Removed")
		self.assertIsNone(get_payout_removal(self.team))

	def test_one_cancelled_meanwhile_is_not_marked_replaced(self):
		removal = schedule_removal(self.team)
		new_account = self.submit_new_account()
		stale = frappe._dict(name=removal.name, account=self.account)
		# The cancel commits between the first read and the lock.
		frappe.db.set_value("Payout Account Removal", removal.name, "status", "Cancelled")
		module = "buzz.events.doctype.payout_account_removal.payout_account_removal"

		with patch(f"{module}.scheduled_removal", return_value=stale):
			self.activate(new_account)

		self.assertEqual(self.status_of(removal.name), "Cancelled")
		self.assertNotIn("Payout account replaced", self.subjects())


class TestOffersAlreadyMade(RemovalTestCase):
	def request(self, price: int = 1000) -> str:
		"""A guest's request to join, waiting for the organiser."""
		ticket = self.sell(self.paid_event, price=price)
		with self.set_user("Administrator"):
			booking = EventBookingFactory.create(
				event=self.paid_event,
				buyer_email="asha@example.com",
				buyer_phone="9876543210",
				attendees=[{"ticket_type": ticket, "first_name": "Asha", "email": "a@example.com"}],
			)
			values = {"status": "Requested", "request_type": "Approval"}
			frappe.db.set_value("Event Booking", booking.name, values)
		return booking.name

	def pay_link(self, booking: str) -> str:
		with self.set_user("Guest"):
			return get_request_payment_link(booking, get_booking_access_token(booking)).payment_link

	def booking_status(self, booking: str) -> str:
		return frappe.db.get_value("Event Booking", booking, "status")

	def test_can_be_paid_while_the_removal_waits(self):
		booking = self.request()
		approve_request(booking)
		late = self.request()
		schedule_removal(self.team)

		resend_payment_link(booking)
		approve_request(late)

		self.assertTrue(self.pay_link(booking))
		self.assertEqual(self.booking_status(late), "Payment Pending")

	def test_cannot_be_paid_once_the_account_is_removed(self):
		booking = self.request()
		approve_request(booking)
		schedule_removal(self.team)
		self.run_nightly()
		self.sendmail.reset_mock()

		with self.assertRaises(PaymentsClosed):
			self.pay_link(booking)
		with self.assertRaises(PayoutsRequiredToApprove):
			resend_payment_link(booking)

		self.assertEqual(self.subjects(), [])

	def test_cannot_be_paid_after_the_event_stops_selling(self):
		booking = self.request()
		ticket_type = frappe.db.get_value("Event Booking Attendee", {"parent": booking}, "ticket_type")
		ticket = frappe.get_doc("Event Ticket Type", ticket_type)
		# Approving holds a limited ticket for the guest, even once it is off sale.
		ticket.max_tickets_available = 5
		ticket.save(ignore_permissions=True)
		approve_request(booking)
		schedule_removal(self.team)
		remove_now(self.team)
		paid_tickets = frappe.get_all("Event Ticket Type", {"event": self.paid_event}, pluck="name")
		self.sell(self.paid_event, price=0)
		for name in paid_tickets:
			ticket = frappe.get_doc("Event Ticket Type", name)
			ticket.is_published = 0
			ticket.save(ignore_permissions=True)

		self.assertIsNone(frappe.db.get_value("Buzz Event", self.paid_event, "payout_removal"))
		with self.assertRaises(PaymentsClosed):
			self.pay_link(booking)

	def test_cannot_be_approved_once_the_account_is_removed(self):
		booking = self.request()
		schedule_removal(self.team)
		self.run_nightly()
		self.sendmail.reset_mock()

		with self.assertRaises(PayoutsRequiredToApprove):
			approve_request(booking)

		self.assertEqual((self.booking_status(booking), self.subjects()), ("Requested", []))

	def test_a_free_request_is_still_approved(self):
		booking = self.request(price=0)
		schedule_removal(self.team)
		self.run_nightly()

		approve_request(booking)

		self.assertEqual(self.booking_status(booking), "Confirmed")


class TestEventsThatStopSelling(RemovalTestCase):
	def test_unpublishing_freeing_or_deleting_the_paid_ticket_reopens(self):
		def unpublish(ticket):
			ticket.is_published = 0
			ticket.save(ignore_permissions=True)

		def make_free(ticket):
			ticket.prices[0].price = 0
			ticket.save(ignore_permissions=True)

		def delete(ticket):
			ticket.delete(ignore_permissions=True)

		stops = (unpublish, make_free, delete)
		events = [self.create_event() for _stop in stops]
		tickets = [self.sell(event) for event in events]
		schedule_removal(self.team)

		for stop, event, ticket in zip(stops, events, tickets, strict=True):
			with self.subTest(stop.__name__):
				with self.set_user("Administrator"):
					stop(frappe.get_doc("Event Ticket Type", ticket))

				self.assertIsNone(self.closed_by(event))

	def test_an_event_moved_to_another_gateway_reopens(self):
		schedule_removal(self.team)

		self.save_event(payment_gateways=[{"payment_gateway": self.other_gateway}])

		self.assertIsNone(self.closed_by(self.paid_event))

	def test_an_event_opted_out_of_split_payments_reopens(self):
		schedule_removal(self.team)

		self.save_event(disable_split_payments=1)

		self.assertIsNone(self.closed_by(self.paid_event))

	def test_an_event_still_affected_stays_closed_when_saved(self):
		removal = schedule_removal(self.team)

		self.save_event(title="Renamed")

		self.assertEqual(self.closed_by(self.paid_event), removal.name)

	def test_switching_the_gateway_back_closes_again(self):
		removal = schedule_removal(self.team)
		self.save_event(payment_gateways=[{"payment_gateway": self.other_gateway}])

		self.save_event(payment_gateways=[{"payment_gateway": self.gateway}])

		self.assertEqual(self.closed_by(self.paid_event), removal.name)

	def test_opting_back_in_to_split_payments_closes_again(self):
		removal = schedule_removal(self.team)
		self.run_nightly()
		self.save_event(disable_split_payments=1)

		self.save_event(disable_split_payments=0)

		self.assertEqual(self.closed_by(self.paid_event), removal.name)

	def test_selling_something_paid_again_closes_again(self):
		removal = schedule_removal(self.team)
		frappe.db.set_value("Event Ticket Type", self.paid_ticket, "is_published", 0)
		settle_event(self.paid_event)

		with self.set_user("Administrator"):
			TicketAddOnFactory.create(event=self.paid_event, price=100, currency="INR", enabled=1)

		self.assertEqual(self.closed_by(self.paid_event), removal.name)

	def test_an_ended_event_is_not_closed(self):
		ended = self.create_event(start_date="2026-12-01", end_date="2026-12-01")
		self.sell(ended)
		schedule_removal(self.team)

		settle_event(ended)

		self.assertIsNone(self.closed_by(ended))

	def test_a_cancelled_or_replaced_removal_closes_nothing(self):
		schedule_removal(self.team)
		cancel_removal(self.team)

		self.save_event(title="Renamed")

		self.assertIsNone(self.closed_by(self.paid_event))

	def test_a_team_without_a_removal_costs_one_query(self):
		with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as sql:
			settle_event(self.paid_event)

		self.assertEqual(sql.call_count, 1)

	def test_cancelling_one_removal_keeps_what_another_carried_out_closed(self):
		with self.set_user("Administrator"):
			second_gateway = payment_testing.configure_split_test_gateway("Second Split Gateway")
			second = payment_testing.create_test_linked_account("Buzz Team", self.team, second_gateway)
		both = [{"payment_gateway": gateway} for gateway in (self.gateway, second_gateway)]
		self.save_event(payment_gateways=both)
		cancelled = schedule_removal(self.team, second_gateway)
		carried_out = schedule_removal(self.team, self.gateway)
		remove_now(self.team, self.gateway)
		self.assertEqual(self.closed_by(self.paid_event), cancelled.name)

		cancel_removal(self.team, second_gateway)

		self.assertEqual(self.closed_by(self.paid_event), carried_out.name)
		self.assertEqual(self.account_status(second), "Active")

	def save_event(self, **values):
		with self.set_user("Administrator"):
			event = frappe.get_doc("Buzz Event", self.paid_event)
			event.update(values)
			event.save()

	def test_a_ticket_type_unpublished_by_date_reopens(self):
		schedule_removal(self.team)
		frappe.db.set_value("Event Ticket Type", self.paid_ticket, "auto_unpublish_after", "2026-12-01")

		with self.set_user("Administrator"):
			unpublish_ticket_types_after_last_date()

		self.assertIsNone(self.closed_by(self.paid_event))
