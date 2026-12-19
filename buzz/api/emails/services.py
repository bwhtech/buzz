"""Email suppression list and Resend/Svix webhook handling."""

import base64
import hashlib
import hmac
import time
from collections.abc import Iterable

import frappe
from frappe.utils import get_user_by_email, now_datetime

DOCTYPE = "Buzz Suppressed Email"
SVIX_TOLERANCE_SECONDS = 300
SOFT_BOUNCE_TYPES = frozenset({"transient", "soft", "undetermined"})


def normalize_email(email: str) -> str:
	return (email or "").strip().lower()


def suppressed_emails(emails: Iterable[str]) -> set[str]:
	"""Return the lowercased subset of `emails` present in Buzz Suppressed Email."""
	normalized = sorted({normalize_email(e) for e in emails if normalize_email(e)})
	if not normalized:
		return set()
	rows = frappe.get_all(
		DOCTYPE,
		filters={"email": ["in", normalized]},
		pluck="email",
		ignore_permissions=True,
	)
	return {normalize_email(row) for row in rows if row}


def suppress_email(
	email: str,
	reason: str,
	source: str = "Manual",
	detail: str | None = None,
) -> bool:
	"""Idempotently add or update a suppressed address. Returns True if newly inserted."""
	address = normalize_email(email)
	if not address:
		return False
	created = False
	if frappe.db.exists(DOCTYPE, address):
		# Keep Spam Complaint if already recorded — it is strictly stronger than bounce.
		existing_reason = frappe.db.get_value(DOCTYPE, address, "reason")
		updates: dict = {"suppressed_at": now_datetime()}
		if existing_reason != "Spam Complaint":
			updates["reason"] = reason
		if source:
			updates["source"] = source
		if detail:
			updates["detail"] = detail[:500]
		frappe.db.set_value(DOCTYPE, address, updates)
	else:
		frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"email": address,
				"reason": reason,
				"source": source,
				"detail": (detail or "")[:500] or None,
				"suppressed_at": now_datetime(),
			}
		).insert(ignore_permissions=True)
		created = True

	if reason == "Spam Complaint":
		_opt_out_complainer(address)
	return created


def _opt_out_complainer(email: str) -> None:
	"""A spam complaint permanently mutes community mail and adds a global unsubscribe row."""
	if user := get_user_by_email(email):
		frappe.db.set_value("Community Follower", {"user": user}, "is_muted", 1)
	if not frappe.db.exists("Email Unsubscribe", {"email": email, "global_unsubscribe": 1}):
		frappe.get_doc(
			{
				"doctype": "Email Unsubscribe",
				"email": email,
				"global_unsubscribe": 1,
			}
		).insert(ignore_permissions=True)


def verify_svix_signature(payload: bytes, headers: dict, secret: str) -> bool:
	"""Verify a Resend/Svix webhook HMAC-SHA256 signature with replay-window check."""
	if not secret:
		return False
	lowered = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
	svix_id = lowered.get("svix-id") or lowered.get("webhook-id")
	svix_ts = lowered.get("svix-timestamp") or lowered.get("webhook-timestamp")
	svix_sig = lowered.get("svix-signature") or lowered.get("webhook-signature")
	if not (svix_id and svix_ts and svix_sig):
		return False
	try:
		ts_int = int(svix_ts)
	except ValueError:
		return False
	if abs(time.time() - ts_int) > SVIX_TOLERANCE_SECONDS:
		return False

	raw_secret = secret.removeprefix("whsec_")
	try:
		key = base64.b64decode(raw_secret)
	except Exception:
		return False

	signed_content = f"{svix_id}.{svix_ts}.".encode() + payload
	expected = base64.b64encode(hmac.new(key, signed_content, hashlib.sha256).digest()).decode()
	for part in svix_sig.split():
		version, sep, sig = part.partition(",")
		if sep and version == "v1" and hmac.compare_digest(sig, expected):
			return True
	return False


def _bounce_is_soft(data: dict) -> bool:
	bounce = data.get("bounce")
	if not isinstance(bounce, dict):
		return False
	bounce_type = str(bounce.get("type") or "").strip().lower()
	return bounce_type in SOFT_BOUNCE_TYPES


def _bounce_detail(data: dict) -> str | None:
	bounce = data.get("bounce")
	if not isinstance(bounce, dict):
		return None
	parts = [str(bounce.get(k)).strip() for k in ("type", "subType", "message") if bounce.get(k)]
	return " · ".join(parts) or None


def handle_resend_webhook() -> dict:
	"""Validate and process Resend `email.bounced` and `email.complained` webhook events."""
	request = getattr(frappe.local, "request", None)
	payload = (
		request.get_data() if request and hasattr(request, "get_data") else (request.data if request else b"")
	)
	if isinstance(payload, str):
		payload = payload.encode("utf-8")
	headers = dict(request.headers) if request and hasattr(request, "headers") else {}

	settings = frappe.get_cached_doc("Buzz Settings")
	secret = settings.get_password("resend_webhook_secret", raise_exception=False)
	if not secret or not verify_svix_signature(payload, headers, secret):
		frappe.local.response["http_status_code"] = 401
		return {"status": "unauthorized"}

	event = frappe.parse_json(payload.decode("utf-8"))
	if not isinstance(event, dict):
		return {"status": "ignored", "suppressed": []}

	event_type = str(event.get("type") or "")
	data = event.get("data") or {}
	recipients = data.get("to") or []
	if isinstance(recipients, str):
		recipients = [recipients]

	suppressed: list[str] = []
	if event_type == "email.bounced":
		if not _bounce_is_soft(data):
			detail = _bounce_detail(data)
			for email in recipients:
				suppress_email(email, "Hard Bounce", "Resend Webhook", detail)
				suppressed.append(normalize_email(email))
	elif event_type == "email.complained":
		for email in recipients:
			suppress_email(email, "Spam Complaint", "Resend Webhook", "Recipient marked email as spam")
			suppressed.append(normalize_email(email))

	if suppressed and not frappe.in_test:
		frappe.db.commit()  # nosemgrep: frappe-manual-commit
	return {"status": "ok", "suppressed": suppressed}
