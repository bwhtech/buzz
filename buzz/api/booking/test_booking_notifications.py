import frappe
from frappe.utils import add_to_date, now_datetime

from buzz.api.booking.requests import approve_request, decline_request, reopen_request, revoke_request
from buzz.api.booking.test_requests import RequestTestCase
from buzz.tests.factories import (
	BuzzTeamMembershipFactory,
	EventBookingRefundFactory,
	OfflinePaymentMethodFactory,
	TicketCancellationRequestFactory,
	UserFactory,
)
from buzz.tests.utils import inbox, subjects_sent_to
from buzz.ticketing.doctype.ticket_hold.ticket_hold import delete_expired_holds


class TestOrganizerHearsAboutBookings(RequestTestCase):
	def assertOrganizerHears(self, subject: str):
		self.assertIn(("update", subject), inbox(self.organizer))

	def test_a_request_to_join(self):
		name = self.request_to_join()
		self.assertOrganizerHears(f"New request to join {self.event.title}: booking {name}")

	def test_a_waitlist_entry(self):
		ticket_type = self.waitlist_ticket_type()
		self.sell_out(ticket_type)
		name = self.request_to_join(ticket_type.name)
		self.assertOrganizerHears(f"New waitlist entry for {self.event.title}: booking {name}")

	def test_a_confirmed_booking(self):
		name = self.process_as_booker(self.booking_request()).booking_name
		self.assertOrganizerHears(f"New booking for {self.event.title}: booking {name}")

	def test_a_booking_the_team_made_itself_is_not_announced(self):
		colleague = UserFactory.create_once("booking-colleague@example.com").name
		BuzzTeamMembershipFactory.create(team=self.event.team, user=colleague, team_role="Manager")
		name = self.request_to_join()
		with self.set_user(self.organizer):
			approve_request(name)
		self.assertEqual(frappe.db.get_value("Event Booking", name, "docstatus"), 1)
		self.assertNotIn(("update", f"New booking for {self.event.title}: booking {name}"), inbox(colleague))

	def test_an_offline_payment_to_verify(self):
		OfflinePaymentMethodFactory.create(event=self.event.name)
		paid = self.paid_ticket_type()
		frappe.db.set_value("Event Ticket Type", paid.name, "requires_approval", 0)
		attendees = [{"first_name": "Booker", "email": "booker@example.com", "ticket_type": str(paid.name)}]
		request = self.booking_request(attendees=attendees, is_offline=True)
		name = self.process_as_booker(request).booking_name
		self.assertOrganizerHears(f"Payment to verify for {self.event.title}: booking {name}")

	def test_an_approved_request_whose_payment_window_lapsed(self):
		name = self.request_to_join(self.paid_ticket_type().name)
		approve_request(name)

		with self.freeze_time(add_to_date(now_datetime(), hours=49)):
			delete_expired_holds()
			delete_expired_holds()

		subject = f"Payment window lapsed for {self.event.title}: booking {name}"
		self.assertEqual(inbox(self.organizer).count(("update", subject)), 1)

	def test_a_processed_and_a_failed_refund(self):
		name = self.process_as_booker(self.booking_request()).booking_name
		for status in ("Processed", "Failed"):
			refund = EventBookingRefundFactory.create(booking=name)
			refund.status = status
			refund.save()
			self.assertOrganizerHears(f"Refund {status.lower()} for {self.event.title}: booking {name}")


class TestBookerHearsBack(RequestTestCase):
	def assertBookerHears(self, subject: str):
		self.assertIn(subject, subjects_sent_to(self.booker))

	def free_booking(self) -> str:
		return self.process_as_booker(self.booking_request()).booking_name

	def test_a_declined_cancellation_request(self):
		request = TicketCancellationRequestFactory.create(booking=self.free_booking())
		request.status = "Rejected"
		request.save()
		self.assertBookerHears(f"Your cancellation request for {self.event.title} was declined")

	def test_a_processed_refund(self):
		refund = EventBookingRefundFactory.create(booking=self.free_booking())
		refund.status = "Processed"
		refund.save()
		self.assertBookerHears(f"Your refund for {self.event.title} was processed")

	def test_a_revoked_approval(self):
		name = self.request_to_join(self.paid_ticket_type().name)
		approve_request(name)
		revoke_request(name)
		self.assertBookerHears(f"Your approval for {self.event.title} was withdrawn")

	def test_a_reopened_request(self):
		name = self.request_to_join()
		decline_request(name)
		reopen_request(name)
		self.assertBookerHears(f"Your request to join {self.event.title} is back under review")
