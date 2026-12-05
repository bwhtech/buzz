from datetime import datetime

import frappe
from frappe.utils import get_fullname, today

from buzz.api.communications.exceptions import NoRecipients
from buzz.api.communications.schemas import RecipientCount
from buzz.api.communications.services import update_team_support_email
from buzz.api.community_communications.exceptions import (
	CannotSendCommunityCommunication,
	DailyLimitReached,
	InvalidDigestFrequency,
	NotCancellable,
)
from buzz.api.community_communications.schemas import (
	AutomationSettings,
	CommunityCommunicationItem,
	CommunityCommunicationsResponse,
)
from buzz.api.exceptions import ResourceNotFound
from buzz.api.followers.exceptions import CannotViewFollowers
from buzz.api.followers.services import count_emailable_followers
from buzz.api.teams.exceptions import CannotEditTeam
from buzz.events.doctype.buzz_team_settings.buzz_team_settings import get_team_settings
from buzz.permissions import can_manage_members, has_team_access

DOCTYPE = "Community Communication"
DAILY_MANUAL_LIMIT = 5
DIGEST_FREQUENCIES = ("Off", "Weekly", "Monthly")
ITEM_FIELDS = [
	"name",
	"event",
	"trigger_type",
	"status",
	"subject",
	"message",
	"exclude_registered",
	"recipient_count",
	"scheduled_at",
	"sent_at",
	"owner",
	"creation",
]


def ensure_team_access(team: str, ptype: str) -> None:
	if not frappe.db.exists("Buzz Team", team):
		ResourceNotFound.throw()
	if not has_team_access(team, ptype, frappe.session.user):
		(CannotViewFollowers if ptype == "read" else CannotSendCommunityCommunication).throw()


def ensure_team_admin(team: str) -> None:
	ensure_team_access(team, "read")
	if not can_manage_members(team):
		CannotEditTeam.throw()


def item_of(row) -> CommunityCommunicationItem:
	return CommunityCommunicationItem(
		**{
			field: row.get(field)
			for field in ("name", "event", "trigger_type", "status", "scheduled_at", "sent_at", "creation")
		},
		subject=row.subject or "",
		message=row.message or "",
		exclude_registered=bool(row.exclude_registered),
		recipient_count=row.recipient_count or 0,
		sent_by=get_fullname(row.owner),
	)


def automation_settings(team: str) -> AutomationSettings:
	settings = get_team_settings(team)
	return AutomationSettings(
		auto_notify_new_event=bool(settings.auto_notify_new_event),
		auto_notify_approved_events=bool(settings.auto_notify_approved_events),
		auto_remind_before_days=settings.auto_remind_before_days or 0,
		event_digest_frequency=settings.event_digest_frequency or "Off",
	)


def community_communications(team: str) -> CommunityCommunicationsResponse:
	ensure_team_access(team, "read")
	rows = frappe.get_all(
		DOCTYPE,
		filters={"team": team},
		fields=ITEM_FIELDS,
		order_by="creation desc, name desc",
		ignore_permissions=True,
	)
	return CommunityCommunicationsResponse(
		can_write=has_team_access(team, "write", frappe.session.user),
		can_edit_settings=can_manage_members(team),
		support_email=get_team_settings(team).support_email or None,
		emailable_followers=count_emailable_followers(team, "announcements"),
		automations=automation_settings(team),
		communications=[item_of(row) for row in rows],
	)


def count_recipients(team: str, event: str | None, exclude_registered: bool) -> RecipientCount:
	ensure_team_access(team, "read")
	exclude_event = event if event and exclude_registered else None
	return RecipientCount(count=count_emailable_followers(team, "announcements", exclude_event=exclude_event))


def check_daily_limit(team: str) -> None:
	if frappe.in_test or frappe.conf.developer_mode:
		return
	sent_today = frappe.db.count(
		DOCTYPE,
		{
			"team": team,
			"trigger_type": "Manual",
			"status": ["!=", "Cancelled"],
			"creation": [">=", today()],
		},
	)
	if sent_today >= DAILY_MANUAL_LIMIT:
		DailyLimitReached.throw(limit=DAILY_MANUAL_LIMIT)


def send_communication(
	team: str,
	subject: str,
	message: str,
	scheduled_at: datetime | None,
	event: str | None,
	exclude_registered: bool,
) -> CommunityCommunicationItem:
	ensure_team_access(team, "write")
	check_daily_limit(team)
	if not count_recipients(team, event, exclude_registered).count:
		NoRecipients.throw()
	doc = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"team": team,
			"trigger_type": "Manual",
			"subject": subject,
			"message": message,
			"scheduled_at": scheduled_at,
			"event": event,
			"exclude_registered": int(bool(event and exclude_registered)),
		}
	).insert(ignore_permissions=True)
	return item_of(doc.reload())


def cancel_communication(name: str) -> CommunityCommunicationItem:
	team = frappe.db.get_value(DOCTYPE, name, "team")
	if not team:
		ResourceNotFound.throw()
	ensure_team_access(team, "write")
	# Conditional, so a dispatcher that already claimed the row wins.
	frappe.db.sql(
		"update `tabCommunity Communication` set status='Cancelled', modified=now() where name=%s and status='Scheduled'",
		name,
	)
	if frappe.db._cursor.rowcount != 1:
		NotCancellable.throw()
	return item_of(frappe.get_doc(DOCTYPE, name))


def update_automation_settings(
	team: str, values: dict, support_email: str | None = None
) -> AutomationSettings:
	ensure_team_admin(team)
	frequency = values.get("event_digest_frequency")
	if frequency is not None and frequency not in DIGEST_FREQUENCIES:
		InvalidDigestFrequency.throw(value=frequency)
	# Validate & update support_email first so an invalid address never leaves a partial save.
	if support_email is not None:
		update_team_support_email(team, support_email)
	doc = frappe.get_doc("Buzz Team Settings", team)
	for field, value in values.items():
		if value is None:
			continue
		if isinstance(value, bool):
			doc.set(field, int(value))
		elif isinstance(value, str):
			doc.set(field, value or None)
		else:
			doc.set(field, value)
	doc.save(ignore_permissions=True)
	return automation_settings(team)
