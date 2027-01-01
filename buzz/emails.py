import hmac
from contextlib import suppress
from email import policy
from email.mime.text import MIMEText
from email.utils import make_msgid
from urllib.parse import urlparse

import frappe
from bs4 import BeautifulSoup
from frappe import _
from frappe.email.email_body import get_utf8_charset
from frappe.utils import cint, escape_html, get_url, parse_addr
from frappe.utils.verified_command import _sign_message

from buzz.events.doctype.event_venue.details import venue_details
from buzz.events.doctype.event_venue.map_image import LocationsMapImage
from buzz.events.online_meeting import OnlineMeeting
from buzz.utils import build_event_datetimes, get_time_zone_label

WORDMARK = "/assets/buzz/images/buzz-wordmark-dark.png"

# Staged with X-Buzz-* because Frappe's EMail.add_headers() forces an X- prefix on every custom header.
PROMOTED_HEADERS = {
	"X-Buzz-List-Unsubscribe": "List-Unsubscribe",
	"X-Buzz-List-Unsubscribe-Post": "List-Unsubscribe-Post",
	"X-Buzz-Precedence": "Precedence",
}
BULK_SYNC_QUEUE_LIMIT = 50
BULK_DELIVERY_BATCH_SIZE = 500
BULK_FAILURE_THRESHOLD_PERCENT = 0.33
BULK_FAILURE_THRESHOLD_COUNT = 10
NON_WEB_URL_SCHEMES = ("cid", "data", "javascript", "mailto", "tel")


def sender_domain(sender: str | None) -> str:
	"""FQDN from a formatted From address, falling back to the public site hostname."""
	_, addr = parse_addr(sender or "")
	if "@" in addr:
		domain = addr.rsplit("@", 1)[1].strip().lower()
		if "." in domain:
			return domain
	host = (urlparse(get_url()).hostname or "").strip().lower()
	return host if "." in host else ""


def html_to_clean_plain_text(html: str) -> str:
	"""Convert HTML to clean plain text without dumping decorative/banner <img> URLs."""
	if not html:
		return ""
	soup = BeautifulSoup(html, "html.parser")
	for element in soup(["head", "script", "style", "img"]):
		element.decompose()

	for link in soup.find_all("a", href=True):
		href = str(link["href"]).strip()
		label = link.get_text(" ", strip=True)
		if href.startswith("<!--"):
			link.replace_with(f"{label} ({href})" if label else href)
		elif href and not href.startswith("#") and urlparse(href).scheme not in NON_WEB_URL_SCHEMES:
			link.replace_with(f"{label} ({href})" if label and label != href else href)
		else:
			link.replace_with(label)

	soup.smooth()
	for br in soup.find_all("br"):
		br.replace_with("\n")
	for block in soup.find_all(["p", "div", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6"]):
		block.append("\n")

	lines = [line.strip() for line in soup.get_text(separator=" ").splitlines()]
	cleaned: list[str] = []
	previous_blank = False
	for line in lines:
		if line:
			cleaned.append(line)
			previous_blank = False
		elif not previous_blank:
			cleaned.append("")
			previous_blank = True
	return "\n".join(cleaned).strip()


def _is_buzz_html(html: str) -> bool:
	return "Sent by Buzz" in html or "/assets/buzz/images/" in html


def _find_alternative_parts(msg) -> tuple[object | None, int | None, str | None]:
	"""Locate the direct text/plain index inside msg_alternative and the decoded text/html body."""
	if not msg.is_multipart():
		return None, None, None
	payloads = msg.get_payload()
	plain_idx = None
	html_body = None
	for idx, part in enumerate(payloads):
		ct = part.get_content_type()
		if ct == "text/plain" and plain_idx is None:
			plain_idx = idx
		elif ct == "text/html" and html_body is None:
			raw = part.get_payload(decode=True)
			html_body = raw.decode("utf-8", errors="replace") if raw else ""
		elif ct == "multipart/related" and html_body is None:
			for sub in part.get_payload():
				if sub.get_content_type() == "text/html":
					raw = sub.get_payload(decode=True)
					html_body = raw.decode("utf-8", errors="replace") if raw else ""
					break
	return payloads, plain_idx, html_body


def prepare_email_headers(mail) -> None:
	"""Frappe `make_email_body_message` hook: promote RFC headers, align Message-Id, clean text/plain."""
	for staged, target in PROMOTED_HEADERS.items():
		if staged in mail.msg_root:
			value = str(mail.msg_root[staged])
			del mail.msg_root[staged]
			mail.set_header(target, value)

	# Only rewrite Message-Id on system/app notifications; leave Communication thread IDs intact.
	if "isnotification" in mail.msg_root:
		domain = sender_domain(mail.sender)
		if domain:
			mail.set_header("Message-Id", make_msgid(domain=domain))
		del mail.msg_root["isnotification"]

	msg_alt = getattr(mail, "msg_alternative", None)
	if msg_alt is not None:
		payloads, plain_idx, html_body = _find_alternative_parts(msg_alt)
		if payloads is not None and plain_idx is not None and html_body and _is_buzz_html(html_body):
			clean_text = html_to_clean_plain_text(html_body)
			payloads[plain_idx] = MIMEText(clean_text, "plain", get_utf8_charset(), policy=policy.SMTP)


def unsubscribe_headers(url: str) -> dict[str, str]:
	"""Staged RFC 8058 headers promoted by `prepare_email_headers` without Frappe's X- prefix."""
	return {
		"X-Buzz-List-Unsubscribe": f"<{url}>",
		"X-Buzz-List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
	}


def verify_signed_query(allow_post: bool = True) -> bool:
	"""Verify an HMAC-SHA512 signed query string, allowing RFC 8058 POST one-click requests."""
	request = getattr(frappe.local, "request", None)
	method = getattr(request, "method", "GET")
	raw_query = frappe.local.flags.signed_query_string
	if raw_query is None:
		raw_query = getattr(request, "query_string", b"")
	query_string = frappe.safe_decode(raw_query)

	signature_marker = "&_signature="
	if query_string.count(signature_marker) == 1:
		params, given_signature = query_string.split(signature_marker, 1)
		computed_signature = _sign_message(params)
		valid_signature = hmac.compare_digest(given_signature, computed_signature)
		if method == "GET":
			valid_request = not (getattr(request, "form", None) or getattr(request, "data", None))
		elif allow_post and method == "POST":
			valid_request = True
		else:
			valid_request = False
		if valid_signature and valid_request:
			return True

	if method == "POST":
		frappe.local.response["http_status_code"] = 403
	else:
		frappe.respond_as_web_page(
			_("Invalid Link"),
			_("This link is invalid or expired. Please make sure you have pasted correctly."),
		)
	return False


def bulk_email_sender() -> str | None:
	"""Formatted sender from Buzz Settings.bulk_email_account, or None to use site default."""
	account_name = frappe.get_cached_value("Buzz Settings", "Buzz Settings", "bulk_email_account")
	if not account_name:
		return None
	account = frappe.get_cached_doc("Email Account", account_name)
	if not account.enable_outgoing:
		return None
	return account.default_sender


def _dedupe_recipients(recipients: list[str]) -> list[str]:
	seen: set[str] = set()
	unique: list[str] = []
	for email in recipients:
		cleaned = (email or "").strip()
		key = cleaned.lower()
		if cleaned and key not in seen:
			seen.add(key)
			unique.append(cleaned)
	return unique


def deliver_queued_batch(queue_names: list[str]) -> int:
	"""Send queued rows reusing one SMTPServer or FrappeMail client across the batch."""
	if (
		not queue_names
		or frappe.are_emails_muted()
		or cint(frappe.db.get_default("suspend_email_queue")) == 1
	):
		return 0

	sent = 0
	failed = 0
	smtp_server_instance = None
	frappe_mail_client = None
	try:
		for name in queue_names:
			q = frappe.get_doc("Email Queue", name)
			if not q.can_send_now():
				continue
			if smtp_server_instance is None and frappe_mail_client is None:
				email_account = q.get_email_account(raise_error=True)
				if email_account.service == "Frappe Mail":
					frappe_mail_client = email_account.get_frappe_mail_client()
				else:
					smtp_server_instance = email_account.get_smtp_server()
			try:
				q.send(
					smtp_server_instance=smtp_server_instance,
					frappe_mail_client=frappe_mail_client,
				)
				sent += 1
			except Exception:
				q.log_error()
				failed += 1
				if (
					failed >= BULK_FAILURE_THRESHOLD_COUNT
					and failed / (sent + failed) > BULK_FAILURE_THRESHOLD_PERCENT
				):
					break
	finally:
		if smtp_server_instance:
			with suppress(Exception):
				smtp_server_instance.quit()
	return sent


def queue_bulk_emails(
	recipients: list[str],
	subject: str,
	html: str,
	sender: str | None = None,
	reply_to: str | None = None,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
	send_after=None,
	send_priority: int = 0,
	auto_submitted: str | None = None,
	unsubscribe_method: str | None = None,
	unsubscribe_params: dict | None = None,
	log_event: str | None = None,
	deliver_now: bool = False,
) -> None:
	"""Queue one Email Queue row per recipient so each gets a unique Message-Id and RFC 8058 headers.

	`log_event` logs emails that must go out without a reference as being about that event.
	"""
	from frappe.email.queue import get_unsubcribed_url

	from buzz.email_log import log_email

	queue_names: list[str] = []
	for email in recipients:
		unsub_url = None
		body = html
		headers = None
		if unsubscribe_method and reference_doctype:
			unsub_url = get_unsubcribed_url(
				reference_doctype, reference_name or "", email, unsubscribe_method, unsubscribe_params or {}
			)
			headers = unsubscribe_headers(unsub_url)
			escaped = escape_html(unsub_url)
			body = body.replace(" <!--unsubscribe_url-->", escaped).replace("<!--unsubscribe_url-->", escaped)

		queued = frappe.sendmail(
			recipients=[email],
			subject=subject,
			message=body,
			raw_html=True,
			add_css=False,
			sender=sender,
			reply_to=reply_to,
			reference_doctype=reference_doctype,
			reference_name=reference_name,
			send_after=send_after,
			send_priority=send_priority,
			delayed=True,
			add_unsubscribe_link=0,
			auto_submitted=auto_submitted,
			email_headers=headers,
			# Every recipient's row holds the whole body, and the sent email needs it no more.
			redact_message_after_send=True,
		)
		if queued and log_event:
			log_email(queued, "Buzz Event", log_event)
		if queued and getattr(queued, "name", None):
			queue_names.append(queued.name)

	if deliver_now and queue_names and not send_after and not frappe.in_test:
		frappe.db.commit()  # nosemgrep: frappe-manual-commit
		deliver_queued_batch(queue_names)


def send_bulk_emails(
	recipients: list[str],
	subject: str,
	html: str,
	*,
	sender: str | None = None,
	reply_to: str | None = None,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
	send_after=None,
	send_priority: int = 0,
	auto_submitted: str | None = None,
	unsubscribe_method: str | None = None,
	unsubscribe_params: dict | None = None,
	log_event: str | None = None,
) -> int:
	"""Deduplicate recipients and queue individualized bulk emails. Returns queued count."""
	deliverable = _dedupe_recipients(recipients)
	if not deliverable:
		return 0

	common_kwargs = {
		"subject": subject,
		"html": html,
		"sender": sender,
		"reply_to": reply_to,
		"reference_doctype": reference_doctype,
		"reference_name": reference_name,
		"send_after": send_after,
		"send_priority": send_priority,
		"auto_submitted": auto_submitted,
		"unsubscribe_method": unsubscribe_method,
		"unsubscribe_params": unsubscribe_params,
		"log_event": log_event,
	}
	if frappe.in_test:
		queue_bulk_emails(recipients=deliverable, deliver_now=False, **common_kwargs)
	elif send_after is None:
		for start in range(0, len(deliverable), BULK_DELIVERY_BATCH_SIZE):
			frappe.enqueue(
				"buzz.emails.queue_bulk_emails",
				queue="long",
				enqueue_after_commit=True,
				recipients=deliverable[start : start + BULK_DELIVERY_BATCH_SIZE],
				deliver_now=True,
				**common_kwargs,
			)
	elif len(deliverable) > BULK_SYNC_QUEUE_LIMIT:
		for start in range(0, len(deliverable), BULK_DELIVERY_BATCH_SIZE):
			frappe.enqueue(
				"buzz.emails.queue_bulk_emails",
				queue="long",
				enqueue_after_commit=True,
				recipients=deliverable[start : start + BULK_DELIVERY_BATCH_SIZE],
				deliver_now=False,
				**common_kwargs,
			)
	else:
		queue_bulk_emails(recipients=deliverable, deliver_now=False, **common_kwargs)
	return len(deliverable)


def email_event_header(event) -> dict:
	start, _ = build_event_datetimes(event)
	label = get_time_zone_label(event.time_zone, start)
	details = venue_details(event.venue)
	url = get_url(f"/events/{event.route}") if event.is_published and event.route else None
	return frappe._dict(
		month=start.strftime("%b").upper(),
		day=start.day,
		date=start.strftime("%a, %-d %b"),
		title=event.title,
		start_time=f"{start.strftime('%-I:%M %p')} {label}".strip(),
		venue=event.get_venue_name() or OnlineMeeting(event).label,
		venue_map_url=details and details.map_link,
		url=url,
		banner_url=get_url(event.banner_image) if event.banner_image else None,
		**email_locations(details, url),
	)


def email_locations(details, event_url: str | None) -> dict:
	"""A grouped venue's places, and the event page link that opens them on its map."""
	if not (details and details.has_multiple_locations):
		return {}
	map_url = LocationsMapImage(details.name, details.locations).url()
	return {
		"locations": details.locations,
		"locations_url": event_url and f"{event_url}#locations",
		"locations_map_url": map_url and get_url(map_url),
	}


def email_brand() -> dict:
	settings = frappe.get_cached_doc("Website Settings")
	site_logo = settings.banner_image or settings.app_logo
	return frappe._dict(
		logo=get_url(site_logo or WORDMARK),
		name=(settings.app_name if site_logo else None) or "Buzz",
	)


def is_full_document(html: str | None) -> bool:
	return bool(html) and html.lstrip().lower().startswith("<!doctype")


def send_message_email(title: str, message: str, event=None, **sendmail_kwargs) -> None:
	frappe.sendmail(
		template="message",
		args={"title": title, "message": message, "event_doc": event},
		raw_html=True,
		add_css=False,
		**sendmail_kwargs,
	)


def notify_by_email(title: str, message: str, event=None, **sendmail_kwargs) -> None:
	"""For news sent as a side effect: an email that fails must not undo the action, such as
	a refund the gateway already made. A plain-text `message` becomes one paragraph, and the
	subject defaults to `title`."""
	if not message.lstrip().startswith("<"):
		message = f"<p>{message}</p>"
	sendmail_kwargs.setdefault("subject", title)
	try:
		send_message_email(title, message, event, **sendmail_kwargs)
	except Exception:
		frappe.log_error(title=f"Could not email: {title}")
