import json
from contextlib import contextmanager
from email import message_from_string
from unittest.mock import patch

import frappe
import requests
from frappe.database import get_db
from frappe.tests.classes.context_managers import set_user

from buzz.events.doctype.event_venue.map_link import MAP_LINK_CACHE_PREFIX


def hub_response(status_code: int, body: dict | None = None, text: str | None = None) -> requests.Response:
	"""What buzz.events answers over HTTP, for tests that patch `requests.Session.request`."""
	response = requests.Response()
	response.status_code = status_code
	response._content = (text if text is not None else json.dumps(body)).encode()
	return response


@contextmanager
def other_connection():
	"""A database session of its own, as a concurrent worker holds. It sees only committed rows.

	IntegrationTestCase.secondary_connection swaps frappe.local.db and the session user, so it is not used.
	"""
	conf = frappe.conf
	database = get_db(
		socket=conf.db_socket,
		host=conf.db_host,
		port=conf.db_port,
		user=conf.db_user,
		password=conf.db_password,
		cur_db_name=conf.db_name,
	)
	database.connect()
	try:
		yield database
	finally:
		database.rollback()
		database.close()


def clear_map_link_cache():
	frappe.cache.delete_keys(MAP_LINK_CACHE_PREFIX)


def forget_outgoing_account() -> None:
	if hasattr(frappe.local, "outgoing_email_account"):
		delattr(frappe.local, "outgoing_email_account")


def mute_outgoing_email(test_case) -> None:
	"""CI has no outgoing account. Muted, frappe queues against a dummy one and never sends;
	the dummy is cached on frappe.local, so it is dropped before the next module runs."""
	frappe.flags.mute_emails = True
	test_case.addCleanup(setattr, frappe.flags, "mute_emails", False)
	test_case.addCleanup(forget_outgoing_account)
	# CI never builds assets, and every email inlines email.bundle.css through this lookup.
	test_case.enterContext(patch("frappe.utils.get_assets_json", return_value={}))


def queued_emails(communication: str) -> list:
	return frappe.get_all(
		"Email Queue",
		filters={"reference_doctype": "Event Communication", "reference_name": communication},
		fields=["name", "send_after", "message"],
	)


def queued_recipients(communication: str) -> set[str]:
	queue_names = [row.name for row in queued_emails(communication)]
	if not queue_names:
		return set()
	return set(
		frappe.get_all("Email Queue Recipient", filters={"parent": ["in", queue_names]}, pluck="recipient")
	)


def html_part(raw_message: str) -> str:
	"""The HTML body, decoded: the queue stores it quoted-printable, wrapped at 76 columns."""
	for part in message_from_string(raw_message).walk():
		if part.get_content_type() == "text/html":
			return part.get_payload(decode=True).decode()
	return ""


@contextmanager
def capturing():
	"""Telemetry on, and whatever was captured sent as if the transaction committed."""
	with (
		patch("buzz.telemetry.is_enabled", return_value=True),
		patch("buzz.telemetry.frappe_capture") as mock_capture,
	):
		yield mock_capture
		frappe.db.after_commit.run()


def captured(mock_capture) -> list[tuple[str, dict]]:
	return [(call.args[0], call.kwargs.get("properties", {})) for call in mock_capture.call_args_list]


def captured_names(mock_capture) -> list[str]:
	return [name for name, _properties in captured(mock_capture)]


def properties_of(mock_capture, event: str) -> dict:
	matches = [properties for name, properties in captured(mock_capture) if name == event]
	if len(matches) != 1:
		raise AssertionError(f"expected one {event}, got {captured_names(mock_capture)}")
	return matches[0]


# Buzz Team Membership carries a team column but is scoped by its own pair of hooks.
# Playground Sandbox is System Manager only; visitors reach it through buzz.api.playground.
SELF_SCOPED_DOCTYPES = frozenset({"Buzz Team Membership", "Playground Sandbox"})


def readable_by(user: str, doctypes: set[str]) -> set[str]:
	"""A desk-only doctype the user cannot read at all, such as Hosted Payment, leaks nothing."""
	with set_user(user):
		return {doctype for doctype in doctypes if frappe.has_permission(doctype, "read")}


def linked_to(doctype: str) -> set[str]:
	"""Doctypes with a Link field named after `doctype`'s short name, e.g. `team` -> Buzz Team."""
	fieldname = doctype.replace("Buzz ", "").lower()
	parents = frappe.get_all(
		"DocField",
		filters={"fieldname": fieldname, "fieldtype": "Link", "options": doctype},
		pluck="parent",
	)
	return {parent for parent in parents if not frappe.get_meta(parent).istable}


def inbox(user: str) -> list[tuple[str, str | None]]:
	"""What the user's Buzz inbox shows, as (kind, snippet), newest first."""
	from buzz.api.notifications.services import NotificationInbox

	return [(entry.kind, entry.snippet) for entry in NotificationInbox(user).notifications()]


def subjects_sent_to(recipient: str) -> list[str]:
	"""Subjects of the emails queued for `recipient`, oldest first."""
	from email.header import decode_header, make_header

	queue = frappe.qb.DocType("Email Queue")
	to = frappe.qb.DocType("Email Queue Recipient")
	messages = (
		frappe.qb.from_(to)
		.join(queue)
		.on(queue.name == to.parent)
		.select(queue.message)
		.where(to.recipient == recipient)
		.orderby(queue.creation)
	).run(pluck=True)
	return [str(make_header(decode_header(message_from_string(m)["Subject"]))) for m in messages]
