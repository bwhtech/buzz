from datetime import datetime

from buzz.api.schemas import APIResponse


class CommunityCommunicationItem(APIResponse):
	name: str
	event: str | None
	trigger_type: str
	status: str
	subject: str
	message: str
	exclude_registered: bool
	recipient_count: int
	scheduled_at: datetime | None
	sent_at: datetime | None
	sent_by: str
	creation: datetime


class AutomationSettings(APIResponse):
	auto_notify_new_event: bool
	auto_notify_approved_events: bool
	auto_remind_before_days: int
	event_digest_frequency: str
	show_support_email: bool


class CommunityCommunicationsResponse(APIResponse):
	can_write: bool
	# Owner/Admin only: automations and the support email are team settings.
	can_edit_settings: bool
	support_email: str | None
	emailable_followers: int
	automations: AutomationSettings
	communications: list[CommunityCommunicationItem]
