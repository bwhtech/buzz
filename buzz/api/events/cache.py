from collections.abc import Callable

import frappe

EVENT_META_KEY_PREFIX = "buzz:guest_meta:v1:"
EVENT_META_VER_PREFIX = "buzz:guest_meta_ver:v1:"
TEAM_TAGS_KEY_PREFIX = "buzz:team_tags:v1:"
TEAM_TAGS_VER_PREFIX = "buzz:team_tags_ver:v1:"
GUEST_META_TTL_SECONDS = 15 * 60


class EventGuestMetadataCache:
	"""Transaction-safe, write-invalidated Redis cache for per-event guest list and team tag metadata."""

	@staticmethod
	def _read_version(version_key: str) -> int:
		key = frappe.cache.make_key(version_key)
		# Tenant-scoped via make_key; raw get reads the unpickled integer written by atomic incr.
		raw = frappe.cache.get(key)  # nosemgrep: frappe-cache-breaks-multitenancy
		return int(raw) if raw is not None else 0

	@staticmethod
	def _bump_version(version_key: str) -> None:
		frappe.cache.incr(frappe.cache.make_key(version_key))

	@staticmethod
	def _dirty_set(attr: str) -> set[str]:
		dirty = getattr(frappe.local, attr, None)
		if dirty is None:
			dirty = set()
			setattr(frappe.local, attr, dirty)
		return dirty

	@classmethod
	def _dirty_events(cls) -> set[str]:
		return cls._dirty_set("_guest_meta_dirty_events")

	@classmethod
	def _dirty_teams(cls) -> set[str]:
		return cls._dirty_set("_guest_meta_dirty_teams")

	@classmethod
	def _schedule_cleanup(cls) -> None:
		if getattr(frappe.local, "_guest_meta_cleanup_scheduled", False):
			return
		frappe.local._guest_meta_cleanup_scheduled = True
		frappe.db.after_commit.add(cls._flush_transaction_state)
		frappe.db.after_rollback.add(cls._flush_transaction_state)

	@classmethod
	def _flush_transaction_state(cls) -> None:
		dirty_events = list(cls._dirty_events())
		dirty_teams = list(cls._dirty_teams())
		cls._dirty_events().clear()
		cls._dirty_teams().clear()
		frappe.local._guest_meta_cleanup_scheduled = False
		for event_id in dirty_events:
			cls._bump_version(f"{EVENT_META_VER_PREFIX}{event_id}")
		for team_key in dirty_teams:
			cls._bump_version(f"{TEAM_TAGS_VER_PREFIX}{team_key}")

	@classmethod
	def get_event_metadata(cls, event_id: str | int, loader: Callable[[str], dict]) -> dict:
		key_id = str(event_id)
		if frappe.flags.in_patch or key_id in cls._dirty_events():
			return loader(key_id)
		ver = cls._read_version(f"{EVENT_META_VER_PREFIX}{key_id}")
		cache_key = f"{EVENT_META_KEY_PREFIX}{key_id}:v{ver}"
		cached = frappe.cache.get_value(cache_key)
		if cached is not None:
			return cached
		data = loader(key_id)
		frappe.cache.set_value(cache_key, data, expires_in_sec=GUEST_META_TTL_SECONDS)
		return data

	@classmethod
	def get_team_tags(cls, team: str, document_type: str, loader: Callable[[], list]) -> list:
		if not team:
			return loader()
		team_key = f"{team}:{document_type}"
		if frappe.flags.in_patch or team_key in cls._dirty_teams():
			return loader()
		ver = cls._read_version(f"{TEAM_TAGS_VER_PREFIX}{team_key}")
		cache_key = f"{TEAM_TAGS_KEY_PREFIX}{team_key}:v{ver}"
		cached = frappe.cache.get_value(cache_key)
		if cached is not None:
			return cached
		data = loader()
		frappe.cache.set_value(cache_key, data, expires_in_sec=GUEST_META_TTL_SECONDS)
		return data

	@classmethod
	def invalidate_event(cls, event_id: str | int | None) -> None:
		if not event_id:
			return
		key_id = str(event_id)
		cls._dirty_events().add(key_id)
		cls._bump_version(f"{EVENT_META_VER_PREFIX}{key_id}")
		cls._schedule_cleanup()

	@classmethod
	def invalidate_team_tags(cls, team: str | None, document_type: str | None) -> None:
		if not team or not document_type:
			return
		team_key = f"{team}:{document_type}"
		cls._dirty_teams().add(team_key)
		cls._bump_version(f"{TEAM_TAGS_VER_PREFIX}{team_key}")
		cls._schedule_cleanup()


def invalidate_for_event_guest_metadata(doc, method=None, *args, **kwargs) -> None:
	before = doc.get_doc_before_save() if hasattr(doc, "get_doc_before_save") else None
	event_ids = {doc.get("event")}
	if before:
		event_ids.add(before.get("event"))
	for event_id in event_ids:
		EventGuestMetadataCache.invalidate_event(event_id)


def invalidate_for_buzz_tag(doc, method=None, *args, **kwargs) -> None:
	before = doc.get_doc_before_save() if hasattr(doc, "get_doc_before_save") else None
	EventGuestMetadataCache.invalidate_team_tags(doc.get("team"), doc.get("document_type"))
	if before:
		EventGuestMetadataCache.invalidate_team_tags(before.get("team"), before.get("document_type"))
