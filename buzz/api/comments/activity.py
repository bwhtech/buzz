from urllib.parse import quote

import frappe
from frappe.desk.form.load import get_comments
from frappe.utils import parse_addr, split_emails

from buzz.api.comments.email_content import EmailContent
from buzz.api.comments.schemas import ActivityEntry, EmailAttachment

# Field changes worth a line in the timeline, read from the record's Version history.
TRACKED_FIELDS = {"Talk Proposal": ["status"], "Event Booking": ["status"]}
# Edits listed by field name only, since long text reads badly as a diff.
EDIT_SUMMARY_FIELDS = {"Talk Proposal": ["title", "description", "phone"]}


class ActivityFeed:
	"""A record's notes, emails, tracked field changes and creation, oldest first."""

	def __init__(self, reference_doctype: str, reference_name: str):
		self.reference_doctype = reference_doctype
		self.reference_name = reference_name

	def entries(self) -> list[ActivityEntry]:
		rows = [*self.created(), *self.comments(), *self.emails(), *self.changes()]
		people = user_details({row["owner"] for row in rows})
		entries = [with_person(row, people.get(row["owner"])) for row in rows]
		return sorted(entries, key=lambda entry: entry.creation)

	def created(self) -> list[dict]:
		row = frappe.db.get_value(
			self.reference_doctype, self.reference_name, ["owner", "creation"], as_dict=True
		)
		return [{"name": str(self.reference_name), "kind": "created", **row}]

	def comments(self) -> list[dict]:
		return [
			{
				"name": row.name,
				"kind": "comment",
				"owner": row.owner,
				"creation": row.creation,
				"content": row.content,
			}
			for row in get_comments(self.reference_doctype, self.reference_name)
		]

	def emails(self) -> list[dict]:
		rows = frappe.get_all(
			"Communication",
			filters=self.reference_filters(
				"reference_doctype", "reference_name", communication_medium="Email"
			),
			fields=[
				"name",
				"creation",
				"content",
				"sender",
				"sender_full_name",
				"recipients",
				"cc",
				"sent_or_received",
			],
		)
		files = attached_files([row.name for row in rows])
		return [email_row(row, files.get(row.name, [])) for row in rows]

	def changes(self) -> list[dict]:
		rows = frappe.get_all(
			"Version",
			filters=self.reference_filters("ref_doctype", "docname"),
			fields=["name", "owner", "creation", "data"],
		)
		return [entry for row in rows for entry in self.version_entries(row)]

	def version_entries(self, version) -> list[dict]:
		changed_values = frappe.parse_json(version.data).get("changed") or []
		tracked_fields = TRACKED_FIELDS.get(self.reference_doctype, [])
		return [
			*field_changes(version, changed_values, tracked_fields),
			*self.edit_summary(version, changed_values),
		]

	def edit_summary(self, version, changed_values: list) -> list[dict]:
		changed_fields = {field for field, *_ in changed_values}
		summary_fields = EDIT_SUMMARY_FIELDS.get(self.reference_doctype, [])
		edited_fields = [field for field in summary_fields if field in changed_fields]
		if not edited_fields:
			return []
		meta = frappe.get_meta(self.reference_doctype)
		return [
			{
				"name": f"{version.name}-edit",
				"kind": "edit",
				"owner": version.owner,
				"creation": version.creation,
				"fields": [meta.get_label(field) for field in edited_fields],
			}
		]

	def reference_filters(self, doctype_field: str, name_field: str, **extra) -> dict:
		return {doctype_field: self.reference_doctype, name_field: str(self.reference_name), **extra}


def email_row(row, files: list) -> dict:
	sender_name, sender_email = parse_addr(row.sender)
	received = row.sent_or_received == "Received"
	# A reply carries the thread, a signature and the sender's styling; a sent note is our own.
	email = EmailContent(row.content)
	return {
		"name": row.name,
		"kind": "email",
		"owner": sender_email,
		"display_name": row.sender_full_name or sender_name,
		"creation": row.creation,
		"content": email.body() if received else row.content,
		"quoted_content": email.quoted_body() if received else None,
		"snippet": email.snippet(),
		"attachments": email_attachments(files, row.content or "", email.body_image_sources()),
		"recipients": split_emails(row.recipients or ""),
		"cc": split_emails(row.cc or ""),
		"received": received,
	}


def attached_files(communications: list[str]) -> dict[str, list]:
	if not communications:
		return {}
	rows = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Communication", "attached_to_name": ("in", communications)},
		fields=["name", "attached_to_name", "file_name", "file_url", "file_size"],
		order_by="creation asc",
	)
	files: dict[str, list] = {}
	for row in rows:
		files.setdefault(row.attached_to_name, []).append(row)
	return files


def email_attachments(files: list, content: str, body_images: list[str]) -> list[EmailAttachment]:
	"""Attached files, plus images placed in the message; logos and banners in the signature or
	the quoted thread are left out."""
	return [
		EmailAttachment(name=file.file_name, url=attachment_url(file.name), size=file.file_size or 0)
		for file in files
		if file.file_url
		and (file.file_url not in content or any(source.startswith(file.file_url) for source in body_images))
	]


def attachment_url(file: str) -> str:
	# Served through the comments API: team roles cannot open a Communication's private files directly.
	return f"/api/v2/method/buzz.api.comments.get_email_attachment?name={quote(file)}"


def field_changes(version, changed_values: list, fields: list[str]) -> list[dict]:
	return [
		{
			"name": f"{version.name}-{field}",
			"kind": "change",
			"owner": version.owner,
			"creation": version.creation,
			"field": field,
			"old_value": old,
			"new_value": new,
		}
		for field, old, new in changed_values
		if field in fields
	]


def user_details(users: set[str]) -> dict:
	wanted = [user for user in users if user]
	if not wanted:
		return {}
	# Notes and changes name their author by user ID, emails by the sender's address.
	rows = frappe.get_all(
		"User",
		or_filters={"name": ("in", wanted), "email": ("in", wanted)},
		fields=["name", "email", "full_name", "user_image"],
	)
	return {key: row for row in rows for key in (row.name, row.email) if key in wanted}


def with_person(row: dict, user) -> ActivityEntry:
	fallback = row.pop("display_name", None) or row["owner"]
	return ActivityEntry(
		**row,
		owner_name=(user and user.full_name) or fallback,
		owner_image=user and user.user_image,
	)
