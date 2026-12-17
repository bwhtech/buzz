import frappe

from buzz.api.notifications.schemas import Notification
from buzz.buzz.doctype.buzz_notification_rule.buzz_notification_rule import is_staff
from buzz.comments import RECORD_PREFIXES
from buzz.notifications.kinds import KINDS
from buzz.notifications.preferences import RULE, Preferences
from buzz.subscriptions import INBOX_TYPES, MENTION_TYPE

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
			# An update was caused by no note or email, so its subject is all there is to show.
			"snippet": log.email_content if log.source_doctype else log.subject,
			"creation": log.creation,
			"read": bool(log.read),
			"reference_doctype": log.document_type,
			"reference_name": log.document_name,
			"link": log.link,
		}

	def mark_as_read(self, filters: dict | None = None) -> None:
		filters = {**self.filters, **(filters or {}), "read": 0}
		frappe.db.set_value("Notification Log", filters, "read", 1, update_modified=False)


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
			"kind": kind_of(log),
			"actor": (user and user.full_name) or log.from_user or "",
			"actor_image": user and user.user_image,
		}


class Records:
	"""The title and event of each record the notifications are about, one query per doctype.
	Names are keyed as strings: some doctypes name rows with integers."""

	def __init__(self, logs: list):
		by_doctype: dict[str, set] = {}
		for log in logs:
			if log.document_type and log.document_name:
				by_doctype.setdefault(log.document_type, set()).add(str(log.document_name))
		self.rows, self.title_fields = {}, {}
		for doctype, names in by_doctype.items():
			self.load(doctype, names)
		self.events = self.event_titles()

	def load(self, doctype: str, names: set) -> None:
		try:
			meta = frappe.get_meta(doctype)
		except frappe.DoesNotExistError:  # A doctype since removed still has old notifications.
			frappe.clear_last_message()
			return
		title_field = None if doctype in RECORD_PREFIXES else meta.get_title_field()
		fields = [title_field] if title_field and title_field != "name" else []
		if meta.has_field("event"):
			fields.append("event")
		self.title_fields[doctype] = title_field
		self.rows[doctype] = rows_by_name(doctype, list(names), fields)

	def event_titles(self) -> dict[str, str]:
		events = self.rows.get("Buzz Event", {})
		titles = {name: row.get(self.title_fields["Buzz Event"]) for name, row in events.items()}
		referenced = {
			str(row.event) for rows in self.rows.values() for row in rows.values() if row.get("event")
		}
		missing = list(referenced - titles.keys())
		titles |= {name: row.title for name, row in rows_by_name("Buzz Event", missing, ["title"]).items()}
		return titles

	def of(self, log) -> dict:
		doctype, name = log.document_type, str(log.document_name)
		row = self.rows.get(doctype, {}).get(name)
		if not row:  # The record was deleted.
			return {"title": None, "event_title": None}
		event_id = name if doctype == "Buzz Event" else (str(row.event) if row.get("event") else None)
		event_title = self.events.get(event_id)
		if prefix := RECORD_PREFIXES.get(doctype):
			title = f"{prefix} {name} · {event_title}" if event_title else f"{prefix} {name}"
		else:
			title = row.get(self.title_fields[doctype])
		return {"title": title, "event_title": event_title}


def kind_of(log) -> str:
	if not log.source_doctype:
		return "update"
	return "mention" if log.type == MENTION_TYPE else "comment"


def rows_by_name(doctype: str, names: list[str], fields: list[str]) -> dict:
	if not names:
		return {}
	rows = frappe.get_all(doctype, filters={"name": ("in", names)}, fields=["name", *fields])
	return {str(row.name): row for row in rows}


class NotificationSettings:
	"""One user's notification rules on one scope: a team, an event, or everywhere."""

	def __init__(self, user: str, scope_doctype: str = "", scope_name: str = ""):
		if scope_doctype and not is_staff(user, scope_doctype, scope_name):
			frappe.throw(frappe._("You do not work on {0}.").format(scope_name), frappe.PermissionError)
		self.user, self.scope = user, (scope_doctype or "", str(scope_name or ""))

	def as_dict(self) -> dict:
		kinds = [kind for kind in KINDS.values() if self.shows(kind)]
		rules = self.rules()
		return {
			"kinds": [
				{"key": kind.key, "label": frappe._(kind.label), "group": frappe._(kind.group)}
				for kind in kinds
			],
			"rules": rules,
			"inherited": {kind.key: self.inherited(kind.key, rules) for kind in kinds},
		}

	def shows(self, kind) -> bool:
		if kind.key == "event_proposal":
			return not self.scope[0] and "System Manager" in frappe.get_roles(self.user)
		return True

	def rules(self) -> dict[str, str]:
		doctype, name = self.scope
		rows = frappe.get_all(
			RULE,
			filters={"user": self.user, "scope_doctype": doctype, "scope_name": name},
			fields=["kind", "delivery"],
		)
		return {row.kind: row.delivery for row in rows}

	def inherited(self, kind: str, rules: dict[str, str]) -> str:
		"""What `kind` gets here without its own rule: this scope's rule for every kind, or the
		wider scopes'."""
		doctype, name = self.scope
		if every_kind := rules.get(""):
			return every_kind
		if not doctype:
			return KINDS[kind].default
		scope = {"event": name} if doctype == "Buzz Event" else {"team": name}
		return Preferences(kind, **scope).delivery([self.user], inherited=True)[self.user]
