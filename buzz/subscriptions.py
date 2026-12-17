from urllib.parse import urlparse

import frappe
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.model.document import Document
from frappe.utils import get_url

from buzz.notifications.preferences import Preferences
from buzz.permissions import DOCTYPE_SECTION, WRITE_ROLES, event_users, team_members

DOCTYPE = "Buzz Notification Subscription"
NOTIFICATION_TYPE = "Buzz Activity"
UPDATE_TYPE = "Buzz Update"
# Frappe emails neither of these (`notification_skip_email_types`): an inbox-only row, or news
# Buzz already emailed in its own words.
INBOX_ONLY_TYPE = "Buzz Inbox"
MENTION_TYPE = "Buzz Mention"
INBOX_TYPES = (NOTIFICATION_TYPE, UPDATE_TYPE, INBOX_ONLY_TYPE, MENTION_TYPE)
DEFAULT_LINK = "/b/manage"


def dashboard_link(link: str | None) -> str:
	"""`link` with the host, never a Desk page. Frappe's email links a notification without one to
	the record's Desk form, so a missing link opens the dashboard instead."""
	link = link or DEFAULT_LINK
	path = urlparse(link).path
	if path == "/app" or path.startswith("/app/"):
		raise ValueError(f"Notification link must not point to Desk: {link}")
	return get_url(link)


class Subscriptions:
	"""Who hears about activity on one record. A row with `subscribed = 0` remembers an
	unsubscribe, so being mentioned does not re-subscribe the user."""

	def __init__(self, reference_doctype: str, reference_name: str):
		self.reference = {"reference_doctype": reference_doctype, "reference_name": reference_name}

	def row(self, user: str) -> str | None:
		return frappe.db.get_value(DOCTYPE, {**self.reference, "user": user})

	def subscribe(self, user: str) -> None:
		self.set(user, True)

	def unsubscribe(self, user: str) -> None:
		self.set(user, False)

	def follow(self, user: str) -> None:
		"""Subscribes the user unless they already chose."""
		if not self.row(user):
			self.subscribe(user)

	def follow_many(self, users: set[str]) -> None:
		"""Subscribes every user in `users` who has not already chosen."""
		if not users:
			return
		existing = set(
			frappe.get_all(
				DOCTYPE,
				filters={**self.reference, "user": ["in", list(users)]},
				pluck="user",
			)
		)
		for user in users - existing:
			frappe.get_doc({"doctype": DOCTYPE, **self.reference, "user": user, "subscribed": True}).insert(
				ignore_permissions=True
			)

	def set(self, user: str, subscribed: bool) -> None:
		if name := self.row(user):
			frappe.db.set_value(DOCTYPE, name, "subscribed", subscribed)
		else:
			frappe.get_doc(
				{"doctype": DOCTYPE, **self.reference, "user": user, "subscribed": subscribed}
			).insert(ignore_permissions=True)

	def is_subscribed(self, user: str) -> bool:
		return bool(frappe.db.get_value(DOCTYPE, {**self.reference, "user": user}, "subscribed"))

	def users(self) -> list[str]:
		return frappe.get_all(DOCTYPE, filters={**self.reference, "subscribed": 1}, pluck="user")

	def notify(
		self,
		source: Document,
		subject: str,
		from_user: str | None,
		link: str | None,
		content: str | None = None,
		skip: set[str] = frozenset(),
	) -> None:
		"""`source` is the note or email that caused it. Frappe drops `from_user` itself."""
		doctype, name = self.reference["reference_doctype"], self.reference["reference_name"]
		notify_users(
			"record_activity",
			[user for user in self.users() if user not in skip],
			subject,
			doctype,
			name,
			link,
			event=frappe.db.get_value(doctype, name, "event"),
			from_user=from_user,
			source_doctype=source.doctype,
			source_name=source.name,
			email_content=content,
		)


def notify_users(
	kind: str,
	users: list[str],
	subject: str,
	doctype: str,
	name: str,
	link: str | None = None,
	event: str | int | None = None,
	team: str | None = None,
	sends_email: bool = False,
	**fields,
) -> list[str]:
	"""Puts a `kind` notification in the Buzz inbox of each user whose rules let it through
	(`buzz.notifications.preferences`), and has Frappe email those who chose email. With
	`sends_email` the caller emails them itself: it gets them back, and Frappe sends none."""
	link = dashboard_link(link)
	if frappe.flags.seeding_playground or not users:  # Demo data is nobody's news.
		return []
	email_users, inbox_users = Preferences(kind, event, team).split(users)
	for recipients, delivery in ((email_users, "email"), (inbox_users, "inbox")):
		# Frappe v16 looks recipients up by email only, which is not always the user's name (e.g. Administrator).
		if emails := frappe.get_all("User", filters={"name": ("in", recipients)}, pluck="email"):
			enqueue_create_notification(
				emails,
				{
					"type": log_type(kind, delivery, sends_email),
					"subject": subject,
					"document_type": doctype,
					"document_name": name,
					# Frappe's email links to it as is, so it must carry the host.
					"link": link,
					# Frappe skips the sender, so a job or webhook run as Administrator must not be one.
					"from_user": None
					if frappe.session.user in frappe.STANDARD_USERS
					else frappe.session.user,
					**fields,
				},
			)
	return email_users


def log_type(kind: str, delivery: str, sends_email: bool) -> str:
	"""Frappe emails a log unless its type is in `notification_skip_email_types`."""
	if kind == "mention":
		return MENTION_TYPE
	if delivery == "inbox" or sends_email:
		return INBOX_ONLY_TYPE
	return NOTIFICATION_TYPE if kind == "record_activity" else UPDATE_TYPE


def notify_team(
	kind: str,
	team: str | None,
	subject: str,
	doctype: str,
	name: str,
	link: str | None = None,
	roles=WRITE_ROLES,
	event: str | int | None = None,
	sends_email: bool = False,
) -> list[str]:
	"""Tells the members of `team` who can act on it, Managers and up by default."""
	return notify_users(
		kind,
		team_members(team, roles),
		subject,
		doctype,
		name,
		link,
		event=event,
		team=team,
		sends_email=sends_email,
	)


def notify_event_team(
	kind: str,
	event: str,
	subject: str,
	doctype: str,
	name: str,
	link: str | None = None,
	section: str | None = None,
) -> None:
	"""Tells everyone on `event` who can act on `section`: its team, co-hosts and collaborators."""
	notify_users(
		kind,
		event_users(event, section=section or DOCTYPE_SECTION.get(doctype)),
		subject,
		doctype,
		name,
		link,
		event=event,
	)


def delete_record_subscriptions(doc, method=None):
	"""Frappe ignores these links on delete (`ignore_links_on_delete`), so the rows go afterwards."""
	frappe.enqueue(
		delete_subscriptions,
		filters={"reference_doctype": doc.doctype, "reference_name": doc.name},
		enqueue_after_commit=True,
		now=frappe.in_test,
	)


def delete_subscriptions(filters: dict) -> None:
	frappe.db.delete(DOCTYPE, filters)


def drop_team_subscriptions(team: str, user: str) -> None:
	"""Unsubscribes a member who left `team` from its records. Someone re-added before
	this runs keeps them."""
	from buzz.comments import team_of

	if frappe.db.exists("Buzz Team Membership", {"team": team, "user": user, "enabled": 1}):
		return
	rows = frappe.get_all(
		DOCTYPE, filters={"user": user}, fields=["name", "reference_doctype", "reference_name"]
	)
	names = [row.name for row in rows if team_of(row.reference_doctype, row.reference_name) == team]
	if names:
		delete_subscriptions({"name": ("in", names)})
