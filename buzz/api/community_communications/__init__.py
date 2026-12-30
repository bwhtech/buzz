"""A community's emails to its followers: manual announcements, and the automations' settings."""

from datetime import datetime

import frappe

from buzz.api.communications.schemas import RecipientCount
from buzz.api.community_communications import services
from buzz.api.community_communications.schemas import (
	AutomationSettings,
	CommunityCommunicationItem,
	CommunityCommunicationsResponse,
)


@frappe.whitelist()
def get_community_communications(team: str) -> CommunityCommunicationsResponse:
	"""Every message the team sent or scheduled, newest first, with the automation settings."""
	return services.community_communications(team)


@frappe.whitelist()
def count_recipients(team: str, event: str | None = None, exclude_registered: bool = False) -> RecipientCount:
	"""Followers an announcement would reach right now."""
	return services.count_recipients(team, event, exclude_registered)


@frappe.whitelist(methods=["POST"])
def send_communication(
	team: str,
	subject: str,
	message: str,
	scheduled_at: datetime | None = None,
	event: str | None = None,
	exclude_registered: bool = False,
) -> CommunityCommunicationItem:
	"""Email the followers now, or at `scheduled_at`. Recipients are resolved when it goes out."""
	return services.send_communication(team, subject, message, scheduled_at, event, exclude_registered)


@frappe.whitelist(methods=["POST"])
def cancel_communication(name: str) -> CommunityCommunicationItem:
	return services.cancel_communication(name)


@frappe.whitelist(methods=["POST"])
def update_automation_settings(
	team: str,
	auto_notify_new_event: bool | None = None,
	auto_notify_approved_events: bool | None = None,
	auto_remind_before_days: int | None = None,
	event_digest_frequency: str | None = None,
	support_email: str | None = None,
	show_support_email: bool | None = None,
) -> AutomationSettings:
	"""Owner/Admin only. Fields left out keep their value."""
	return services.update_automation_settings(
		team,
		{
			"auto_notify_new_event": auto_notify_new_event,
			"auto_notify_approved_events": auto_notify_approved_events,
			"auto_remind_before_days": auto_remind_before_days,
			"event_digest_frequency": event_digest_frequency,
			"show_support_email": show_support_email,
		},
		support_email=support_email,
	)
