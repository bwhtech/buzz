# Copyright (c) 2025, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from bwh_payments import api as payments
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html

from buzz.emails import notify_by_email

LISTING_FIELDS = ("list_on_buzz_events", "buzz_events_url", "buzz_events_api_key", "buzz_events_api_secret")
SPLIT_FIELDS = ("enable_split_payments", "platform_fee_percent", "payout_hold_days")


class BuzzSettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from buzz.hosted_payments.doctype.hosted_payment_rate.hosted_payment_rate import HostedPaymentRate

		accept_event_proposals: DF.Check
		allow_add_ons_change_before_event_start_days: DF.Int
		allow_guest_event_proposals: DF.Check
		allow_ticket_cancellation_request_before_event_start_days: DF.Int
		allow_transfer_ticket_before_event_start_days: DF.Int
		app_icon: DF.AttachImage | None
		app_logo: DF.AttachImage | None
		app_logo_dark: DF.AttachImage | None
		auto_send_pitch_deck: DF.Check
		bulk_email_account: DF.Link | None
		buzz_events_api_key: DF.Data | None
		buzz_events_api_secret: DF.Password | None
		buzz_events_url: DF.Data | None
		create_personal_team_on_signup: DF.Check
		default_booking_confirmation_email_template: DF.Link | None
		default_payment_gateway: DF.Link | None
		default_sponsor_deck_cc: DF.SmallText | None
		default_sponsor_deck_email_template: DF.Link | None
		default_sponsor_deck_reply_to: DF.Data | None
		default_ticket_email_template: DF.Link | None
		enable_communities: DF.Check
		enable_onboarding: DF.Check
		enable_personal_teams: DF.Check
		enable_split_payments: DF.Check
		event_page_theme: DF.Link | None
		event_proposal_banner_title: DF.Data | None
		event_proposal_success_message: DF.MarkdownEditor | None
		event_proposal_success_title: DF.Data | None
		google_maps_embed_api_key: DF.Data | None
		google_maps_enabled: DF.Check
		google_places_api_key: DF.Password | None
		hosted_payment_currencies: DF.Data | None
		hosted_payment_fallback_rate: DF.Percent
		hosted_payment_gateway: DF.Link | None
		hosted_payment_rates: DF.Table[HostedPaymentRate]
		list_on_buzz_events: DF.Check
		login_banner: DF.MarkdownEditor | None
		mcp_calls_per_day: DF.Int
		mcp_calls_per_hour: DF.Int
		mcp_requests_per_minute: DF.Int
		payout_hold_days: DF.Int
		platform_fee_percent: DF.Percent
		privacy_policy_url: DF.Data | None
		show_hosting_banner: DF.Check
		support_email: DF.Data | None
	# end: auto-generated types

	def validate(self):
		"""Validate the settings."""
		self.validate_transfer_days()
		self.validate_app_logos()
		self.validate_buzz_events_url()
		self.validate_split_payments()
		self.validate_bulk_email_account()

	def validate_bulk_email_account(self):
		if not self.bulk_email_account:
			return
		if not frappe.db.get_value("Email Account", self.bulk_email_account, "enable_outgoing"):
			frappe.throw(_("Bulk Email Account must have Outgoing enabled."))

	def on_update(self):
		self.alert_split_settings_change()
		listing_changed = any(self.has_value_changed(field) for field in LISTING_FIELDS)
		if self.list_on_buzz_events and listing_changed:
			self.enqueue_sync()

	@frappe.whitelist()
	def sync_events(self):
		frappe.only_for("System Manager")
		if not self.list_on_buzz_events:
			frappe.throw(_("Turn on listing on buzz.events first."))
		self.enqueue_sync()

	def enqueue_sync(self):
		frappe.enqueue(
			"buzz.events.buzz_events_listing.sync_all_events",
			queue="long",
			job_id="buzz_events_sync_all",
			deduplicate=True,
			enqueue_after_commit=True,
		)

	def validate_buzz_events_url(self):
		# The API secret travels in a header, so it must not go over plain HTTP.
		if self.list_on_buzz_events and not (self.buzz_events_url or "").startswith("https://"):
			frappe.throw(_("The buzz.events URL must start with https://."))

	def validate_split_payments(self):
		if not self.enable_split_payments:
			return
		if not payments.get_split_gateways():
			frappe.throw(_("Enable a payment gateway that can split payments first."))
		# `mandatory_depends_on` only runs in the browser.
		if self.platform_fee_percent is None or not 0 <= self.platform_fee_percent <= 100:
			frappe.throw(_("The platform fee must be between 0 and 100 percent."))
		if self.payout_hold_days is None:
			frappe.throw(_("Set the payout hold in days."))

	def alert_split_settings_change(self):
		"""Money moves by these settings, so every System User hears about a change."""
		before = self.get_doc_before_save() or frappe._dict()
		# Fee and hold move no money while the switch stays off, as on sites that never use splits.
		if not (before.get("enable_split_payments") or self.enable_split_payments):
			return
		changes = [
			(field, before.get(field), self.get(field))
			for field in SPLIT_FIELDS
			if self.has_value_changed(field)
		]
		if not changes:
			return
		recipients = frappe.get_all(
			"User",
			{"enabled": 1, "user_type": "System User", "name": ("!=", "Guest"), "email": ("is", "set")},
			pluck="email",
		)

		meta = frappe.get_meta(self.doctype)
		rows = "".join(
			f"<tr><td>{escape_html(meta.get_label(field))}</td><td>{old}</td><td>{new}</td></tr>"
			for field, old, new in changes
		)
		notify_by_email(
			_("Split payment settings changed"),
			f"<p>{escape_html(frappe.session.user)} changed the split payment settings at {self.modified}.</p>"
			f"<table><tr><th>Setting</th><th>Old</th><th>New</th></tr>{rows}</table>",
			recipients=recipients,
		)

	def validate_app_logos(self):
		if bool(self.app_logo) != bool(self.app_logo_dark):
			frappe.throw(_("Upload both the light and dark App Logo, or neither."))

	def validate_transfer_days(self):
		"""Validate that transfer days is a reasonable value."""
		if self.allow_transfer_ticket_before_event_start_days is not None:
			if self.allow_transfer_ticket_before_event_start_days < 0:
				frappe.throw(_("Allow Transfer Ticket Before Event Start Days cannot be negative."))
			elif self.allow_transfer_ticket_before_event_start_days > 365:
				frappe.throw(_("Allow Transfer Ticket Before Event Start Days cannot be more than 365 days."))
