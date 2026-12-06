import frappe
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.model.document import Document
from frappe.utils import get_url

from buzz.permissions import HUMAN_MEMBER_FILTERS, WRITE_ROLES

DOCTYPE = "Buzz Notification Subscription"
NOTIFICATION_TYPE = "Buzz Activity"
UPDATE_TYPE = "Buzz Update"
# For news Buzz already emails in its own words, so Frappe sends none (`notification_skip_email_types`).
INBOX_ONLY_TYPE = "Buzz Inbox"
INBOX_TYPES = (NOTIFICATION_TYPE, UPDATE_TYPE, INBOX_ONLY_TYPE)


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
		"""`source` is the note or email that caused it. Frappe drops `from_user` itself and
		emails each user unless they turned this type off."""
		notify_users(
			[user for user in self.users() if user not in skip],
			subject,
			self.reference["reference_doctype"],
			self.reference["reference_name"],
			link,
			type=NOTIFICATION_TYPE,
			from_user=from_user,
			source_doctype=source.doctype,
			source_name=source.name,
			email_content=content,
		)


def notify_users(
	users: list[str],
	subject: str,
	doctype: str,
	name: str,
	link: str | None = None,
	email: bool = True,
	**fields,
) -> None:
	"""Puts a notification in each user's Buzz inbox. With `email`, Frappe also emails it
	unless they turned this type off; leave it off when Buzz already emailed them."""
	if frappe.flags.seeding_playground:  # Demo data is nobody's news.
		return
	# Frappe looks recipients up by email, which is not always the user's name.
	emails = frappe.get_all("User", filters={"name": ("in", users)}, pluck="email") if users else []
	if not emails:
		return
	enqueue_create_notification(
		emails,
		{
			"type": UPDATE_TYPE if email else INBOX_ONLY_TYPE,
			"subject": subject,
			"document_type": doctype,
			"document_name": name,
			# Frappe's email links to it as is, so it must carry the host.
			"link": link and get_url(link),
			"from_user": frappe.session.user,
			**fields,
		},
	)


def notify_team(
	team: str | None,
	subject: str,
	doctype: str,
	name: str,
	link: str | None = None,
	roles=WRITE_ROLES,
	email: bool = True,
) -> None:
	"""Tells the members of `team` who can act on it, Managers and up by default."""
	if not team:
		return
	filters = {**HUMAN_MEMBER_FILTERS, "team": team, "team_role": ("in", list(roles))}
	users = frappe.get_all("Buzz Team Membership", filters=filters, pluck="user")
	notify_users(users, subject, doctype, name, link, email=email)


def notify_event_team(event: str, subject: str, doctype: str, name: str, link: str | None = None) -> None:
	notify_team(frappe.db.get_value("Buzz Event", event, "team"), subject, doctype, name, link)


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
