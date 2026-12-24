from datetime import datetime

from buzz.api.schemas import APIResponse


class EmailStats(APIResponse):
	total: int
	queued: int
	# Every email that left, whatever happened to it next.
	sent: int
	delivered: int
	opened: int
	bounced: int
	spam: int
	failed: int


class EmailLogItem(APIResponse):
	recipient: str
	subject: str
	reference_doctype: str
	reference_name: str
	status: str
	error: str | None
	opened_at: datetime | None
	creation: datetime


class AnnouncementEmails(APIResponse):
	stats: EmailStats
	# Empty once the logs are deleted; the stats stay.
	emails: list[EmailLogItem]
