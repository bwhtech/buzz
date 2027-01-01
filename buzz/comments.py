import frappe
from frappe import _
from frappe.desk.notifications import extract_mentions
from frappe.utils import flt, get_email_addresses, get_fullname, get_url, strip_html

from buzz.email_log import without_email_log
from buzz.permissions import has_team_access, team_members
from buzz.subscriptions import Subscriptions, notify_users

DASHBOARD_ROUTES = {
	"Talk Proposal": "/b/manage/events/{event}/talks?proposal={name}",
	"Event Ticket": "/b/manage/events/{event}/guests?guest={name}",
}


def is_commentable(doctype: str | None) -> bool:
	return doctype in frappe.get_hooks("commentable_doctypes")


def team_of(doctype: str, name: str) -> str | None:
	if frappe.get_meta(doctype).has_field("team"):
		return frappe.db.get_value(doctype, name, "team")
	event = frappe.db.get_value(doctype, name, "event")
	return frappe.db.get_value("Buzz Event", event, "team") if event else None


def is_team_note(comment) -> bool:
	return comment.comment_type == "Comment" and is_commentable(comment.reference_doctype)


def can_read_team_notes(team: str | None, user: str) -> bool:
	"""Notes stay with the record's team: a speaker reads their own proposal, not its notes."""
	return bool(team) and has_team_access(team, "read", user)


def team_note_has_permission(doc, ptype: str | None = None, user: str | None = None, **kwargs) -> bool:
	"""Frappe's form timeline and docinfo read comments through this hook, not the role check."""
	if not is_team_note(doc):
		return True
	team = team_of(doc.reference_doctype, doc.reference_name)
	return can_read_team_notes(team, user or frappe.session.user)


def publish_to_team(doctype: str, name: str, members: list[str] | None = None) -> None:
	"""Tells open drawers to refetch, without carrying the note itself."""
	message = {"reference_doctype": doctype, "reference_name": name}
	recipients = members if members is not None else team_members(team_of(doctype, name))
	for user in recipients:
		frappe.publish_realtime("buzz_comment_update", message, user=user, after_commit=True)


def notify_team_of_email(doc, method=None) -> None:
	if not (is_commentable(doc.reference_doctype) and doc.reference_name):
		return
	publish_to_team(doc.reference_doctype, doc.reference_name)
	if doc.communication_type == "Communication" and doc.sent_or_received == "Received":
		notify_subscribers(doc, _("{0} replied on {1}"), doc.sender_full_name or doc.sender, from_user=None)


def notify_subscribers(
	source, subject: str, author: str, from_user: str | None, skip: set[str] = frozenset()
) -> None:
	"""Tells everyone following the note's or email's record, with a plain-text preview of it."""
	doctype, name = source.reference_doctype, source.reference_name
	Subscriptions(doctype, name).notify(
		source,
		subject.format(author, record_title(doctype, name)),
		from_user,
		dashboard_url(doctype, name, activity=source.name),
		content=snippet_of(source),
		skip=skip,
	)


def snippet_of(source) -> str:
	# Imported here: buzz.api.comments imports this module.
	from buzz.api.comments.email_content import SNIPPET_LENGTH, EmailContent

	if source.doctype == "Communication":
		return EmailContent(source.content).snippet()
	return " ".join(strip_html(source.content or "").split())[:SNIPPET_LENGTH]


class TeamComment:
	"""Keeps notes on team records within the team.

	Frappe broadcasts a comment to the document's realtime room and caches it on the document
	row; a speaker reads both for their own proposal.
	"""

	def is_team_note(self) -> bool:
		return is_team_note(self)

	def after_insert(self):
		if not self.is_team_note():
			return super().after_insert()
		members = team_members(team_of(self.reference_doctype, self.reference_name))
		mentioned = notify_mentioned_members(self, members=members)
		self.subscribe_participants(mentioned)
		notify_subscribers(
			self, _("{0} commented on {1}"), get_fullname(self.owner), from_user=self.owner, skip=mentioned
		)
		publish_to_team(self.reference_doctype, self.reference_name, members=members)

	def subscribe_participants(self, mentioned: set[str]):
		subscriptions = Subscriptions(self.reference_doctype, self.reference_name)
		subscriptions.subscribe(self.owner)
		subscriptions.follow_many(mentioned)

	def on_update(self):
		if not self.is_team_note():
			return super().on_update()
		if not self.is_new():
			self.notify_change("update")

	def remove_comment_from_cache(self):
		if not self.is_team_note():
			super().remove_comment_from_cache()

	def notify_change(self, action: str):
		if not self.is_team_note():
			return super().notify_change(action)
		publish_to_team(self.reference_doctype, self.reference_name)


def notify_mentioned_members(comment, members: list[str] | None = None) -> set[str]:
	"""Emails the team members a note mentions, and returns them."""
	team_set = set(
		members
		if members is not None
		else team_members(team_of(comment.reference_doctype, comment.reference_name))
	)
	mentioned = (set(extract_mentions(comment.content)) & team_set) - {comment.owner}
	if not mentioned:
		return mentioned
	args = note_email_args(comment.reference_doctype, comment.reference_name, comment.owner, comment.content)
	subject = _("{0} mentioned you on {1}").format(args["author"], args["record_title"])
	link = dashboard_url(comment.reference_doctype, comment.reference_name, activity=comment.name)
	email_users = notify_users(
		"mention",
		list(mentioned),
		subject,
		comment.reference_doctype,
		comment.reference_name,
		link,
		event=frappe.db.get_value(comment.reference_doctype, comment.reference_name, "event"),
		sends_email=True,
		from_user=comment.owner,
		source_doctype=comment.doctype,
		source_name=comment.name,
		email_content=snippet_of(comment),
	)
	# Administrator is on teams too, but its address is a placeholder.
	if recipients := sorted(get_email_addresses(set(email_users) - set(frappe.STANDARD_USERS))):
		with without_email_log():
			frappe.sendmail(
				recipients=recipients,
				subject=subject,
				template="comment_mention",
				args={**args, "button_url": link, "button_label": _("Open in Buzz")},
				raw_html=True,
				add_css=False,
				reference_doctype=comment.reference_doctype,
				reference_name=comment.reference_name,
			)
	return mentioned


# Records named by their ID and event, since their title field is a person.
RECORD_PREFIXES = {"Event Booking": "Booking", "Event Ticket": "Ticket"}


def record_title(doctype: str, name: str) -> str:
	if prefix := RECORD_PREFIXES.get(doctype):
		event = frappe.db.get_value(doctype, name, "event")
		return f"{prefix} {name} · {frappe.get_cached_value('Buzz Event', str(event), 'title')}"
	return frappe.db.get_value(doctype, name, frappe.get_meta(doctype).get_title_field())


def note_email_args(doctype: str, name: str, author: str, note: str) -> dict:
	"""What the note emails render: the note, who wrote it, and the record and event it is on."""
	event = frappe.db.get_value(doctype, name, "event")
	event_doc = frappe.get_cached_doc("Buzz Event", str(event)) if event else None
	return {
		"author": get_fullname(author),
		"note": note,
		"reference_doctype": doctype,
		"record_title": record_title(doctype, name),
		"event_doc": event_doc,
	}


BOOKING_FIELDS = ("name", "event", "docstatus", "request_type", "total_amount", "payment_status")


def booking_dashboard_path(booking) -> str:
	"""The dashboard page that shows `booking`: the transactions page shows only paid bookings
	and offline payments still to verify."""
	event_url = f"/b/manage/events/{booking.event}"
	if booking.docstatus == 0 and booking.request_type == "Waitlist":
		return f"{event_url}/waitlist"
	if booking.docstatus == 0 and booking.request_type == "Approval":
		return f"{event_url}/approvals"
	if flt(booking.total_amount) > 0 and (
		booking.docstatus == 1 or booking.payment_status == "Verification Pending"
	):
		return f"{event_url}/transactions?booking={booking.name}"
	return f"{event_url}/guests"


def dashboard_url(doctype: str, name: str, activity: str | None = None) -> str | None:
	"""`activity` is the note or email the link scrolls the record's activity to."""
	if doctype == "Event Booking":
		url = booking_dashboard_path(frappe.db.get_value(doctype, name, BOOKING_FIELDS, as_dict=True))
	elif route := DASHBOARD_ROUTES.get(doctype):
		url = route.format(event=frappe.db.get_value(doctype, name, "event"), name=name)
	else:
		return None
	if activity:
		url += f"{'&' if '?' in url else '?'}activity={activity}"
	return get_url(url)
