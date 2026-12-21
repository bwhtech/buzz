import base64
import functools
import re
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import now_datetime

from buzz.events.doctype.event_venue.details import venue_details

# Categories whose events are run through Zoom. Keyed to the Zoom session doctype each
# one creates, so a lookup doubles as the "is this Zoom-backed?" check.
ZOOM_BACKED_CATEGORIES = {"Webinars": "webinar", "Zoom Meeting": "meeting"}


def is_app_installed(app_name: str) -> bool:
	"""Check if a specified app is installed."""
	return app_name in frappe.get_installed_apps()


def only_if_app_installed(app_name: str, raise_exception: bool = False) -> Callable:
	"""
	Decorator to check if a specified app is installed before running the function.

	:param app_name: The name of the app to check for installation.
	:param raise_exception: If True, raises an exception if the app is not installed.
	                        If False, the function silently returns None.
	:return: The decorated function.
	"""

	def decorator(func: Callable) -> Callable:
		@functools.wraps(func)
		def wrapper(*args, **kwargs):
			installed_apps = frappe.get_installed_apps()
			if app_name not in installed_apps:
				if raise_exception:
					frappe.throw(
						frappe._("This feature requires the <b>{0}</b> app to be installed.").format(app_name)
					)
				return None
			return func(*args, **kwargs)

		return wrapper

	return decorator


def add_buzz_user_role(doc, event=None):
	doc.add_roles("Buzz User")


# https://github.com/resilient-tech/india-compliance/blob/f259e9d1408a1cbb85c91146df3b5baa72e5fafb/india_compliance/utils/custom_fields.py
def make_custom_fields(custom_fields, module_name, *args, **kwargs):
	for _doctypes, fields in custom_fields.items():
		if isinstance(fields, dict):
			fields = (fields,)

		for field in fields:
			field["module"] = module_name

	return create_custom_fields(custom_fields, *args, **kwargs)


# https://github.com/resilient-tech/india-compliance/blob/f259e9d1408a1cbb85c91146df3b5baa72e5fafb/india_compliance/utils/custom_fields.py
def get_custom_fields_creator(module_name):
	return functools.partial(make_custom_fields, module_name=module_name)


# https://github.com/resilient-tech/india-compliance/blob/f259e9d1408a1cbb85c91146df3b5baa72e5fafb/india_compliance/utils/custom_fields.py#L54C1-L77C48
def delete_custom_fields(custom_fields):
	"""
	:param custom_fields: a dict like `{'Sales Invoice': [{fieldname: 'test', ...}]}`
	"""

	for doctypes, fields in custom_fields.items():
		if isinstance(fields, dict):
			# only one field
			fields = [fields]

		if isinstance(doctypes, str):
			# only one doctype
			doctypes = (doctypes,)

		for doctype in doctypes:
			frappe.db.delete(
				"Custom Field",
				{
					"fieldname": ("in", [field["fieldname"] for field in fields]),
					"dt": doctype,
				},
			)

			frappe.clear_cache(doctype=doctype)


def make_qr_image(data: str) -> bytes:
	"""
	Generate QR code image bytes from data string.

	:param data: The data to encode in the QR code
	:return: PNG image as bytes
	"""
	import io

	import qrcode
	from qrcode.image.styledpil import StyledPilImage
	from qrcode.image.styles.moduledrawers.pil import HorizontalBarsDrawer

	qr = qrcode.QRCode(
		version=1,
		error_correction=qrcode.constants.ERROR_CORRECT_H,
		box_size=10,
		border=4,
	)
	qr.add_data(data)
	qr.make(fit=True)

	img = qr.make_image(image_factory=StyledPilImage, module_drawer=HorizontalBarsDrawer())
	output = io.BytesIO()
	img.save(output, format="PNG")
	return output.getvalue()


@functools.lru_cache(maxsize=512)
def qr_data_uri(data: str) -> str:
	return "data:image/png;base64," + base64.b64encode(make_qr_image(data)).decode()


def generate_qr_code_file(
	doc, data: str, field_name: str = "qr_code", file_prefix: str = "qr-code", is_private: bool = False
) -> str:
	"""
	Generate QR code image and attach as File to a document.

	:param doc: The Frappe document to attach the QR code to
	:param data: The data to encode in the QR code
	:param field_name: The field name to attach the file to (default: "qr_code")
	:param file_prefix: Prefix for the file name (default: "qr-code")
	:param is_private: Store the file as private
	:return: The file URL of the created QR code image
	"""
	qr_data = make_qr_image(data)
	qr_code_file = frappe.get_doc(
		{
			"doctype": "File",
			"content": qr_data,
			"attached_to_doctype": doc.doctype,
			"attached_to_name": doc.name,
			"attached_to_field": field_name,
			"file_name": f"{file_prefix}-{doc.name}.png",
			"is_private": is_private,
		}
	).save(ignore_permissions=True)
	return qr_code_file.file_url


def build_event_datetimes(event_doc):
	from datetime import datetime, timedelta

	from frappe.utils import get_time, getdate

	start_date = getdate(event_doc.start_date)
	start_time = get_time(event_doc.start_time)

	start_datetime = datetime.combine(start_date, start_time)

	end_date = getdate(event_doc.end_date) if event_doc.end_date else start_date

	if event_doc.end_time:
		end_time = get_time(event_doc.end_time)
		end_datetime = datetime.combine(end_date, end_time)
	else:
		end_datetime = start_datetime + timedelta(hours=1)

	return start_datetime, end_datetime


def generate_ics_file(event_doc, attendee_email: str, meeting):
	from urllib.parse import urlparse
	from uuid import uuid4

	from frappe.utils import get_url, now_datetime

	event_url = get_url(f"/events/{event_doc.route}") if event_doc.is_published and event_doc.route else None

	start_dt, end_dt = build_event_datetimes(event_doc)
	organizer_name = frappe.db.get_value("Buzz Team", event_doc.team, "team_name") or event_doc.title
	organizer_email = frappe.db.get_value(
		"Email Account", {"default_outgoing": 1, "enable_outgoing": 1}, "email_id"
	)

	venue = venue_details(event_doc.venue)

	host = urlparse(get_url()).hostname or ""
	context = {
		"uid": uuid4(),
		"domain": host if "." in host else "buzz.events",
		"now": now_datetime().strftime("%Y%m%dT%H%M%S"),
		"timezone": event_doc.time_zone,
		"start": start_dt.strftime("%Y%m%dT%H%M%S"),
		"end": end_dt.strftime("%Y%m%dT%H%M%S"),
		"title": escape_ics_text(event_doc.title),
		"location": escape_ics_text(meeting.join_url or ics_location(venue)),
		"conference_url": meeting.join_url,
		"event_url": event_url,
		"attendee_email": attendee_email,
		"description": escape_ics_text(ics_description(event_doc, meeting, event_url, venue)),
		"organizer_name": organizer_name,
		"organizer_email": organizer_email,
	}

	# nosemgrep: frappe-ssti
	return frappe.render_template("templates/ics/ics.jinja2", context, is_path=True)


def ics_location(venue) -> str:
	"""iCalendar allows one LOCATION, and calendars ignore RFC 9073's VLOCATION, so a venue
	with several locations names them all in it."""
	if not venue:
		return ""
	if venue.has_multiple_locations:
		return " · ".join(location_label(location) for location in venue.locations)
	# A venue added from a map link may have no address; its name still says where.
	return venue.address or venue.venue_name


def location_label(location) -> str:
	return f"{location.label}: {location.venue_name}" if location.label else location.venue_name


def ics_description(event_doc, meeting, event_url: str | None, venue) -> str:
	lines = [f"Your ticket for {event_doc.title}", event_url]
	if meeting.join_url:
		platform_text = f"on {meeting.platform}" if meeting.platform else "online"
		lines.insert(0, f"Join {platform_text}: {meeting.join_url}\n")
	if venue and venue.has_multiple_locations:
		lines.extend(["", "Locations:", *ics_location_lines(venue.locations)])
	return "\n".join(line for line in lines if line is not None)


def ics_location_lines(locations) -> list[str]:
	return [
		" · ".join(
			part
			for part in [f"{number}. {location_label(location)}", location.address, location.map_link]
			if part
		)
		for number, location in enumerate(locations, 1)
	]


def escape_ics_text(value: str | None) -> str:
	"""Escape a TEXT value per RFC 5545, so commas and line breaks in it stay inside it."""
	value = (value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
	return value.replace("\r\n", "\\n").replace("\n", "\\n")


# Curated abbreviations for zones where tzdata only provides a numeric offset
# (tzdata dropped invented abbreviations in 2017). Zones with real tzdata
# abbreviations (IST, EST, CET, ...) never reach this map.
# DST-observing zones here (e.g. Chile) are pinned to their standard form; extend
# get_time_zone_label with per-date variants if that ever matters.
TIMEZONE_ABBREVIATIONS = {
	"America/Araguaina": "BRT",
	"America/Argentina/Buenos_Aires": "ART",
	"America/Bogota": "COT",
	"America/Caracas": "VET",
	"America/Godthab": "WGT",
	"America/Nuuk": "WGT",
	"America/Lima": "PET",
	"America/Montevideo": "UYT",
	"America/Santiago": "CLT",
	"America/Sao_Paulo": "BRT",
	"Asia/Aden": "AST",
	"Asia/Almaty": "ALMT",
	"Asia/Baghdad": "AST",
	"Asia/Bahrain": "AST",
	"Asia/Baku": "AZT",
	"Asia/Bangkok": "ICT",
	"Asia/Dacca": "BST",
	"Asia/Dhaka": "BST",
	"Asia/Dubai": "GST",
	"Asia/Ho_Chi_Minh": "ICT",
	"Asia/Irkutsk": "IRKT",
	"Asia/Kabul": "AFT",
	"Asia/Kathmandu": "NPT",
	"Asia/Krasnoyarsk": "KRAT",
	"Asia/Kuwait": "AST",
	"Asia/Muscat": "GST",
	"Asia/Novosibirsk": "NOVT",
	"Asia/Qatar": "AST",
	"Asia/Riyadh": "AST",
	"Asia/Saigon": "ICT",
	"Asia/Tashkent": "UZT",
	"Asia/Tehran": "IRST",
	"Asia/Yekaterinburg": "YEKT",
	"Atlantic/Azores": "AZOT",
	"Atlantic/Cape_Verde": "CVT",
	"Europe/Istanbul": "TRT",
}


def get_time_zone_label(time_zone: str | None, reference_datetime: datetime | None = None) -> str:
	"""Short display label for an IANA time zone, e.g. "IST", "GST", "GMT+5:45".

	Resolution order: tzdata abbreviation for the reference date (DST-aware),
	then the curated map, then a formatted GMT offset.
	"""
	local_datetime = datetime_in_time_zone(time_zone, reference_datetime)
	if not local_datetime:
		return ""

	abbreviation = local_datetime.tzname()
	if re.fullmatch(r"[A-Z]{2,5}", abbreviation):
		return abbreviation

	if time_zone in TIMEZONE_ABBREVIATIONS:
		return TIMEZONE_ABBREVIATIONS[time_zone]

	return format_gmt_offset(local_datetime)


def datetime_in_time_zone(time_zone: str | None, reference_datetime: datetime | None) -> datetime | None:
	if not time_zone:
		return None
	try:
		zone = ZoneInfo(time_zone)
	except (ZoneInfoNotFoundError, ValueError):
		return None
	reference = reference_datetime or now_datetime()
	return reference.astimezone(zone) if reference.tzinfo else reference.replace(tzinfo=zone)


def format_gmt_offset(local_datetime: datetime) -> str:
	total_minutes = int(local_datetime.utcoffset().total_seconds()) // 60
	sign = "+" if total_minutes >= 0 else "-"
	hours, minutes = divmod(abs(total_minutes), 60)
	label = f"GMT{sign}{hours}"
	if minutes:
		label += f":{minutes:02d}"
	return label


def render_email_template(template_name: str, args: dict) -> dict:
	"""Render an Email Template without a permission check.

	Frappe's get_email_template() is whitelisted and reads the template as the session
	user, which fails for the guest-facing booking and enquiry flows.
	"""
	return frappe.get_doc("Email Template", template_name).get_formatted_email(args)


def can_publish(file, user: str) -> bool:
	"""File's read check denies a guest even its own upload, so ownership decides here."""
	from buzz.permissions import is_unrestricted

	if is_unrestricted(user):
		return True
	# Every guest is "Guest": one already attached to a document is another visitor's.
	return file.owner == user and not (user == "Guest" and file.attached_to_name)


def make_file_public(file_url: str | None) -> str | None:
	"""Move a private file to public and return its new URL, so guests can load it."""
	if not (file_url or "").startswith("/private/"):
		return file_url
	name = frappe.db.get_value("File", {"file_url": file_url})
	if not name:
		return file_url
	file = frappe.get_doc("File", name)
	if not can_publish(file, frappe.session.user):
		frappe.throw(frappe._("You can only publish a file you uploaded."), frappe.PermissionError)
	file.is_private = 0
	try:
		file.save(ignore_permissions=True)
	except FileNotFoundError:
		# The file is gone from disk; a broken logo must not block saving its document.
		frappe.clear_last_message()
		return file_url
	return file.file_url
