import frappe

from buzz.api.notifications.schemas import Notification
from buzz.comments import record_title
from buzz.subscriptions import INBOX_TYPES, MENTION_TYPE, UPDATE_TYPE

LIMIT = 50
LOG_FIELDS = [
	"name",
	"read",
	"creation",
	"from_user",
	"link",
	"document_type",
	"document_name",
	"source_doctype",
	"source_name",
	"email_content",
	"subject",
	"type",
]


class NotificationInbox:
	"""One user's Buzz notifications."""

	def __init__(self, user: str):
		self.user = user
		self.filters = {"for_user": user, "type": ("in", INBOX_TYPES)}

	def notifications(self) -> list[Notification]:
		logs = frappe.get_all(
			"Notification Log", filters=self.filters, fields=LOG_FIELDS, order_by="creation desc", limit=LIMIT
		)
		actors, records = Actors(logs), Records(logs)
		return [Notification(**actors.of(log), **records.of(log), **self.basics(log)) for log in logs]

	@staticmethod
	def basics(log) -> dict:
		return {
			"name": log.name,
			"snippet": log.subject if log.type == UPDATE_TYPE else log.email_content,
			"creation": log.creation,
			"read": bool(log.read),
			"reference_doctype": log.document_type,
			"reference_name": log.document_name,
			"link": log.link,
		}

	def mark_as_read(self, filters: dict | None = None) -> None:
		filters = {**self.filters, **(filters or {}), "read": 0}
		frappe.db.set_value("Notification Log", filters, "read", 1, update_modified=False)


KINDS = {MENTION_TYPE: "mention", UPDATE_TYPE: "update"}


class Actors:
	"""Who wrote each note or email, looked up once for the whole list. A reply's sender
	is a speaker, who may have no user account."""

	def __init__(self, logs: list):
		users = list({log.from_user for log in logs if log.from_user})
		emails = list(
			{log.source_name for log in logs if log.source_doctype == "Communication" and log.source_name}
		)
		self.users = rows_by_name("User", users, ["full_name", "user_image"])
		self.emails = rows_by_name("Communication", emails, ["sender", "sender_full_name"])

	def of(self, log) -> dict:
		if email := self.emails.get(log.source_name):
			return {"kind": "reply", "actor": email.sender_full_name or email.sender}
		user = self.users.get(log.from_user)
		return {
			"kind": KINDS.get(log.type, "comment"),
			"actor": (user and user.full_name) or log.from_user or "",
			"actor_image": user and user.user_image,
		}


class Records:
	"""The title and event of each record the notifications are about."""

	def __init__(self, logs: list):
		self.cache = {}

	def of(self, log) -> dict:
		key = (log.document_type, log.document_name)
		if key not in self.cache:
			self.cache[key] = describe(*key)
		return self.cache[key]


def describe(doctype: str, name: str) -> dict:
	# ponytail: two queries per distinct record, at most LIMIT of them; batch if the inbox grows.
	if not (doctype and name and frappe.db.exists(doctype, name)):
		return {"title": None, "event_title": None}
	event = name if doctype == "Buzz Event" else None
	if frappe.get_meta(doctype).has_field("event"):
		event = frappe.db.get_value(doctype, name, "event")
	return {
		"title": record_title(doctype, name),
		"event_title": event and frappe.get_cached_value("Buzz Event", str(event), "title"),
	}


def rows_by_name(doctype: str, names: list[str], fields: list[str]) -> dict:
	if not names:
		return {}
	rows = frappe.get_all(doctype, filters={"name": ("in", names)}, fields=["name", *fields])
	return {row.name: row for row in rows}
