import hmac
from email import policy
from email.mime.text import MIMEText
from email.utils import make_msgid
from urllib.parse import urlparse

import frappe
from bs4 import BeautifulSoup
from frappe import _
from frappe.email.email_body import get_utf8_charset
from frappe.utils import escape_html, get_url, parse_addr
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
NON_WEB_URL_SCHEMES = ("cid", "data", "javascript", "mailto", "tel")

# Unmistakable TLD and freemail domain typos observed in real signups (e.g. drinksilt.con).
TYPO_TLDS = {
	"con": "com",
	"cmo": "com",
	"comm": "com",
	"coom": "com",
	"cm": "com",
	"cim": "com",
	"om": "com",
	"ocm": "com",
	"ogr": "org",
	"orgg": "org",
	"nte": "net",
	"ner": "net",
}
TYPO_DOMAINS = {
	"gamil.com": "gmail.com",
	"gmial.com": "gmail.com",
	"gmal.com": "gmail.com",
	"gnail.com": "gmail.com",
	"gmail.con": "gmail.com",
	"hotmial.com": "hotmail.com",
	"yaho.com": "yahoo.com",
	"outlok.com": "outlook.com",
	"outllok.com": "outlook.com",
}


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


def validate_deliverable_email(email: str) -> None:
	"""Reject unmistakable typo domains (like .con or gamil.com) before queueing/bouncing."""
	address = (email or "").strip().lower()
	if "@" not in address:
		return
	local, domain = address.rsplit("@", 1)
	if domain in TYPO_DOMAINS:
		frappe.throw(
			_("Did you mean {0}@{1}? Please check the email address.").format(local, TYPO_DOMAINS[domain])
		)
	if "." in domain:
		tld = domain.rsplit(".", 1)[1]
		if tld in TYPO_TLDS:
			base = domain.rsplit(".", 1)[0]
			frappe.throw(
				_("Did you mean {0}@{1}.{2}? Please check the email address.").format(
					local, base, TYPO_TLDS[tld]
				)
			)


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


def queue_bulk_emails(
	recipients: list[str],
	subject: str,
	html: str,
	sender: str | None = None,
	reply_to: str | None = None,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
	send_after=None,
	auto_submitted: str | None = None,
	unsubscribe_method: str | None = None,
	unsubscribe_params: dict | None = None,
) -> None:
	"""Queue one Email Queue row per recipient so each gets a unique Message-Id and RFC 8058 headers."""
	from frappe.email.queue import get_unsubcribed_url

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

		frappe.sendmail(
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
			delayed=True,
			add_unsubscribe_link=0,
			auto_submitted=auto_submitted,
			email_headers=headers,
		)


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
	auto_submitted: str | None = None,
	unsubscribe_method: str | None = None,
	unsubscribe_params: dict | None = None,
) -> int:
	"""Filter suppressed recipients and queue individualized bulk emails. Returns queued count."""
	from buzz.api.emails.services import suppressed_emails

	unique = _dedupe_recipients(recipients)
	suppressed = suppressed_emails(unique)
	deliverable = [email for email in unique if email.lower() not in suppressed]
	if not deliverable:
		return 0

	kwargs = {
		"recipients": deliverable,
		"subject": subject,
		"html": html,
		"sender": sender,
		"reply_to": reply_to,
		"reference_doctype": reference_doctype,
		"reference_name": reference_name,
		"send_after": send_after,
		"auto_submitted": auto_submitted,
		"unsubscribe_method": unsubscribe_method,
		"unsubscribe_params": unsubscribe_params,
	}
	if len(deliverable) > BULK_SYNC_QUEUE_LIMIT and not frappe.in_test:
		frappe.enqueue(
			"buzz.emails.queue_bulk_emails",
			queue="long",
			enqueue_after_commit=True,
			**kwargs,
		)
	else:
		queue_bulk_emails(**kwargs)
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
