# Copyright (c) 2025, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html, get_url, validate_email_address

from buzz import telemetry
from buzz.emails import is_full_document, notify_by_email, send_message_email
from buzz.events.doctype.buzz_team_settings.buzz_team_settings import get_event_team_settings
from buzz.payments import mark_payment_as_received
from buzz.subscriptions import notify_event_team
from buzz.utils import make_file_public, render_email_template


class SponsorshipEnquiry(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		company_logo: DF.AttachImage
		company_name: DF.Data
		country: DF.Link | None
		event: DF.Link
		phone: DF.Phone | None
		status: DF.Literal["Approval Pending", "Payment Pending", "Paid", "Cancelled", "Withdrawn"]
		tier: DF.Link | None
		website: DF.Data | None
	# end: auto-generated types

	def before_save(self):
		if self.contact_email and self.has_value_changed("contact_email"):
			self.contact_email = self.contact_email.strip().lower()

	def validate(self):
		self.company_logo = make_file_public(self.company_logo)
		if self.is_new() and self.enquiry_form and not self.contact_email:
			frappe.throw(frappe._("Contact Email is required."), frappe.MandatoryError)
		if self.enquiry_form:
			self.validate_enquiry_form_belongs_to_event()

	def validate_enquiry_form_belongs_to_event(self):
		form_event = frappe.db.get_value("Buzz Form", self.enquiry_form, "event")
		if str(form_event) != str(self.event):
			frappe.throw(frappe._("The enquiry form must belong to this event."))

	@property
	def contact_recipient(self):
		return self.contact_email or (self.owner if self.owner != "Guest" else None)

	def is_applicant(self, user=None):
		# `contact_email` is unverified, so it addresses mail and nothing more.
		user = user or frappe.session.user
		return user != "Guest" and self.owner == user

	def on_update(self):
		if self.has_value_changed("status") and self.status == "Payment Pending":
			try:
				self.send_approval_notification()
			except Exception:
				frappe.log_error("Error sending Sponsorship Approval Notification")
		if self.has_value_changed("status") and self.status == "Cancelled":
			self.send_cancellation_notification()

	def send_cancellation_notification(self):
		if not self.contact_recipient:
			return
		event = frappe.get_cached_doc("Buzz Event", self.event)
		subject = _("Update on your sponsorship enquiry for {0}").format(event.title)
		notify_by_email(
			title=subject,
			message="<p>{0}</p>".format(
				_("Your sponsorship enquiry for {0} was cancelled by the organizers.").format(
					frappe.bold(escape_html(event.title))
				)
			),
			event=event,
			recipients=[self.contact_recipient],
			subject=subject,
			reference_doctype=self.doctype,
			reference_name=self.name,
		)

	def on_payment_authorized(self, payment_status: str):
		if payment_status in ("Authorized", "Completed"):
			mark_payment_as_received(self.doctype, self.name)
			self.insert_sponsor()
			self.db_set("status", "Paid")
			telemetry.capture("sponsorship_paid")

	@frappe.whitelist()
	def create_sponsor(self):
		frappe.only_for("Event Manager")

		if not self.tier:
			frappe.throw(frappe._("Please select a sponsorship tier!"))

		self.insert_sponsor()

	def insert_sponsor(self):
		# A manual "Paid" and a late gateway callback both land here.
		if frappe.db.exists("Event Sponsor", {"enquiry": self.name}):
			return
		frappe.get_doc(
			{
				"doctype": "Event Sponsor",
				"company_name": self.company_name,
				"company_logo": self.company_logo,
				"event": self.event,
				"tier": self.tier,
				"enquiry": self.name,
				"website": self.website,
				"country": self.country,
				# The owner fallback can be a non-email user such as Administrator.
				"contact_email": validate_email_address(self.contact_recipient or ""),
			}
		).insert(ignore_permissions=True)

	def after_insert(self):
		notify_event_team(
			self.event,
			_("{0} enquired about sponsoring {1}").format(
				self.company_name, frappe.get_cached_value("Buzz Event", self.event, "title")
			),
			self.doctype,
			self.name,
			f"/b/manage/events/{self.event}/sponsorships",
		)
		try:
			self.send_pitch_deck()
		except Exception:
			frappe.log_error("Error sending Sponsor Pitch Deck")

		telemetry.capture("sponsorship_enquiry_created", {"tier_selected": bool(self.tier)})

	def send_pitch_deck(self, now=False):
		if not self.contact_recipient:
			return
		event = frappe.get_cached_doc("Buzz Event", self.event)
		settings = get_event_team_settings(self.event)

		# Check event-level toggle first, then fall back to the team default
		if not event.auto_send_pitch_deck and not settings.auto_send_pitch_deck:
			return

		# Get template: event-level takes precedence, fall back to the team default
		template_name = event.sponsor_deck_email_template or settings.default_sponsor_deck_email_template
		if not template_name:
			frappe.log_error("No sponsor deck email template configured", "Sponsorship Enquiry")
			return

		email_template = render_email_template(
			template_name, {"doc": self, "event": event, "event_doc": event}
		)

		subject = email_template.get("subject")
		content = email_template.get("message")

		# Get CC and Reply-To: event-level takes precedence
		cc = event.sponsor_deck_cc or settings.default_sponsor_deck_cc
		reply_to = event.sponsor_deck_reply_to or settings.default_sponsor_deck_reply_to

		frappe.sendmail(
			recipients=[self.contact_recipient],
			subject=subject,
			cc=cc,
			reply_to=reply_to,
			content=content,
			raw_html=is_full_document(content),
			add_css=not is_full_document(content),
			reference_doctype=self.doctype,
			reference_name=self.name,
			now=now,
			attachments=[{"file_url": attachment.file} for attachment in event.sponsor_deck_attachments],
		)

	def approval_next_step(self) -> str:
		"""What the applicant does next, which depends on whether they have an account.

		A guest enquiry is owned by `Guest`, so no account satisfies `is_applicant` and the
		dashboard would refuse whoever followed the link. Do not send them to a dead page.
		"""
		if self.owner == "Guest":
			return "We will be in touch shortly to confirm your sponsorship tier and arrange payment."
		dashboard_link = get_url(f"/b/manage/sponsorship?enquiry={self.name}")
		return (
			"You can now proceed to select a sponsorship tier and complete the payment "
			f'by visiting your dashboard <a href="{dashboard_link}">here</a>.'
		)

	def send_approval_notification(self):
		if not self.contact_recipient:
			return
		event = frappe.get_cached_doc("Buzz Event", self.event)
		host_name = frappe.db.get_value("Buzz Team", event.team, "team_name") or "The Event Team"

		send_message_email(
			title="Sponsorship approved",
			message=f"""
			<p>Dear {escape_html(self.company_name)},</p>
			<p>We are pleased to inform you that your sponsorship enquiry for <strong>{event.title}</strong> has been approved.</p>
			<p>{self.approval_next_step()}</p>
			<p>{host_name}</p>
			""",
			event=event,
			recipients=[self.contact_recipient],
			subject=f"[Payment Pending] Your Sponsorship for {event.title} has been Approved!",
			reference_doctype=self.doctype,
			reference_name=self.name,
		)
