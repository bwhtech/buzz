from datetime import date

import frappe
from frappe.translate import get_all_translations
from frappe.utils.caching import redis_cache

from buzz.api.account.exceptions import InvalidWhatsNewRelease, UnknownLanguage, UnknownTimezone
from buzz.api.account.schemas import GuestInfoResponse, LanguageOption, UserInfoResponse
from buzz.api.account.services import accepted_timezones, get_request_language
from buzz.api.onboarding.services import needs_onboarding
from buzz.www.site_header import SiteHeader


@redis_cache(ttl=86400)
def _cached_enabled_languages() -> list[dict]:
	return frappe.get_all(
		"Language",
		filters={"enabled": 1},
		fields=["name", "language_name", "language_code"],
		order_by="language_name",
	)


def clear_enabled_languages_cache(*args, **kwargs) -> None:
	_cached_enabled_languages.clear_cache()


@frappe.whitelist(allow_guest=True, methods=["GET"], rate_limit=None)  # nosemgrep: guest-whitelisted-method
def get_user_info() -> UserInfoResponse | GuestInfoResponse:
	header = SiteHeader()
	if frappe.session.user == "Guest":
		return GuestInfoResponse(
			is_logged_in=False,
			brand=header.brand(),
			navbar=header.navbar(),
			language=get_request_language(),
		)

	user = frappe.get_cached_doc("User", frappe.session.user)

	return UserInfoResponse(
		name=user.name,
		is_logged_in=True,
		first_name=user.first_name,
		last_name=user.last_name,
		full_name=user.full_name,
		email=user.email,
		username=user.username,
		user_image=user.user_image,
		bio=user.bio,
		roles=user.roles,
		brand=header.brand(),
		navbar=header.navbar(),
		language=user.language,
		time_zone=user.time_zone,
		needs_onboarding=needs_onboarding(user.name, user_doc=user),
		whats_new_seen=user.get("buzz_whats_new_seen") or None,
	)


@frappe.whitelist(allow_guest=True, methods=["GET"], rate_limit=None)  # nosemgrep: guest-whitelisted-method
def get_enabled_languages() -> list[LanguageOption]:
	return [LanguageOption(**language) for language in _cached_enabled_languages()]


# Deliberately not guest-whitelisted: every guest shares the one `Guest` User, so
# a write here would set the language for every visitor. Guests use the
# `preferred_language` cookie instead.
@frappe.whitelist(methods=["POST"])
def update_user_language(language_code: str) -> None:
	if not frappe.db.exists("Language", {"language_code": language_code}):
		UnknownLanguage.throw(language_code=language_code)

	frappe.db.set_value("User", frappe.session.user, "language", language_code)


# Deliberately not guest-whitelisted, for the same reason as update_user_language:
# every guest shares the one `Guest` User.
@frappe.whitelist(methods=["POST"])
def update_user_timezone(time_zone: str) -> None:
	if time_zone not in accepted_timezones():
		UnknownTimezone.throw(time_zone=time_zone)

	frappe.db.set_value("User", frappe.session.user, "time_zone", time_zone)


# Not guest-whitelisted: every guest shares the one `Guest` User.
@frappe.whitelist(methods=["POST"])
def mark_whats_new_seen(release: str) -> None:
	# Round-trip so only YYYY-MM-DD passes: fromisoformat also takes week dates like 2026-W01-1.
	try:
		valid = date.fromisoformat(release).isoformat() == release
	except (TypeError, ValueError):
		valid = False
	if not valid:
		InvalidWhatsNewRelease.throw(release=release)

	# Only moves forward, so a tab left open on an older build cannot bring back a seen release.
	seen = frappe.db.get_value("User", frappe.session.user, "buzz_whats_new_seen") or ""
	if release > seen:
		frappe.db.set_value("User", frappe.session.user, "buzz_whats_new_seen", release)


@frappe.whitelist(allow_guest=True, methods=["GET"], rate_limit=None)  # nosemgrep: guest-whitelisted-method
def get_translations() -> dict:
	return get_all_translations(get_request_language())


def has_app_permission() -> bool:
	return True
