import json

import frappe

from buzz.mcp.registry import tools_for_user
from buzz.mcp.tools.sponsors import CREATE_SPONSORSHIP_PAYMENT_LINK
from buzz.tests.base_test_cases import make_payment_gateway
from buzz.tests.factories import (
	BuzzEventFactory,
	BuzzFormFactory,
	EventBookingFactory,
	EventTicketTypeFactory,
	SponsorshipEnquiryFactory,
	SponsorshipTierFactory,
	UserFactory,
)
from buzz.tests.mcp_test_case import McpToolTestCase


class TestRegistrationBreakdown(McpToolTestCase):
	def setUp(self):
		super().setUp()
		self.event = str(BuzzEventFactory.create(team=self.team_a).name)
		self.tier = EventTicketTypeFactory.create(event=self.event).name
		# Submitting a booking copies attendee answers onto tickets only for the form's questions.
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

		result = self.call(self.alice, "get_registration_breakdown", event=self.event, question="company")

		counts = {group["answer"]: group["count"] for group in result["groups"]}
		self.assertEqual(counts, {"Frappe": 2, "Acme": 1, "Not answered": 1})
		self.assertEqual(result["total"], 4)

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

		result = self.call(self.alice, "get_registration_breakdown", event=self.event, question="company")

		counts = {group["answer"]: group["count"] for group in result["groups"]}
		self.assertEqual(counts, {"Frappe": 1, "Not answered": 1})
		self.assertEqual(result["total"], 2)

	def test_sorts_most_common_first_ties_alphabetically_and_unanswered_last(self):
		EventBookingFactory.create(
			event=self.event,
			attendees=[
				self.attendee(),
				self.attendee(),
				self.attendee(),
				self.attendee("Zeta"),
				self.attendee("Beta"),
				self.attendee("Alpha"),
				self.attendee("Alpha"),
			],
		).submit()

		result = self.call(self.alice, "get_registration_breakdown", event=self.event, question="company")

		self.assertEqual(
			[(group["answer"], group["count"]) for group in result["groups"]],
			[("Alpha", 2), ("Beta", 1), ("Zeta", 1), ("Not answered", 3)],
		)


class TestSponsorshipTools(McpToolTestCase):
	def setUp(self):
		super().setUp()
		self.sponsor_tier = SponsorshipTierFactory.create(
			event=self.event_a, title="Gold", prices=[{"currency": "INR", "price": 5000}]
		)
		self.enquiry = SponsorshipEnquiryFactory.create(
			event=self.event_a, tier=self.sponsor_tier.name, company_name="Acme Corp"
		)

	def make_applicant(self) -> str:
		applicant = UserFactory.create_once("mcp-sponsor@example.com").name
		frappe.db.set_value("Sponsorship Enquiry", self.enquiry.name, "owner", applicant)
		frappe.clear_document_cache("Sponsorship Enquiry", self.enquiry.name)
		return applicant

	def test_organizer_lists_enquiries(self):
		page = self.call(self.alice, "list_sponsorship_enquiries", event=str(self.event_a))
		self.assertIn("Acme Corp", [enquiry["company_name"] for enquiry in page["enquiries"]])
		self.assertEqual(page["event"], str(self.event_a))

	def test_applicant_gets_the_payment_tool(self):
		with self.set_user(self.make_applicant()):
			self.assertIn(CREATE_SPONSORSHIP_PAYMENT_LINK, tools_for_user())

	def test_applicant_gets_a_link_with_its_amount(self):
		event = frappe.get_doc("Buzz Event", self.event_a)
		event.set("payment_gateways", [{"payment_gateway": make_payment_gateway()}])
		event.save(ignore_permissions=True)
		link = self.call(
			self.make_applicant(),
			"create_sponsorship_payment_link",
			enquiry=self.enquiry.name,
			tier=self.sponsor_tier.name,
		)
		self.assertEqual(
			(link["company_name"], link["tier_title"], link["amount"], link["currency"]),
			("Acme Corp", "Gold", 5000, "INR"),
		)
		self.assertTrue(link["url"])
