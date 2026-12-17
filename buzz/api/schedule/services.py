import frappe
from frappe import _
from frappe.utils import cstr, to_timedelta

from buzz.api.events.exceptions import CannotManageEvent
from buzz.api.events.services import get_event_doc, manageable_event
from buzz.api.schedule.schemas import (
	EventSchedule,
	ScheduleDay,
	ScheduleItemDetail,
	ScheduleItemTypeInfo,
	ScheduleTalk,
	ScheduleTrackItem,
)
from buzz.events.doctype.buzz_schedule.buzz_schedule import event_days
from buzz.permissions import event_section_permissions

TRACK_FIELDS = ("name", "title", "color", "capacity", "sequence", "is_standard")
ITEM_TYPE_FIELDS = ("name", "title", "color", "default_duration", "spans_all_tracks", "is_standard")
ITEM_FIELDS = (
	"name",
	"idx",
	"date",
	"type",
	"title",
	"start_time",
	"end_time",
	"duration",
	"all_tracks",
	"track",
	"reference_doctype",
	"reference_document",
)
TRACK_EDITABLE_FIELDS = ("title", "color", "capacity", "sequence")


def get_or_create_schedule(event: int | str) -> str:
	return frappe.db.get_value("Buzz Schedule", {"event": event}) or create_schedule(event)


def create_schedule(event: int | str) -> str:
	return frappe.get_doc({"doctype": "Buzz Schedule", "event": event}).insert().name


def fork_standard_track(schedule: str, track: str) -> str:
	"""Gives the schedule its own copy of a standard track and moves the schedule's items onto it."""
	standard = frappe.get_doc("Buzz Schedule Track", track)
	if not standard.is_standard:
		frappe.throw(_("Only a standard track can be copied"))
	copy = frappe.get_doc(
		{
			"doctype": "Buzz Schedule Track",
			"schedule": schedule,
			"title": standard.title,
			"color": standard.color,
			"capacity": standard.capacity,
			"sequence": standard.sequence,
		}
	).insert()
	frappe.db.set_value(
		"Buzz Schedule Item",
		{"parenttype": "Buzz Schedule", "parent": schedule, "track": track},
		"track",
		copy.name,
	)
	return copy.name


def event_talks(event: int | str) -> list[ScheduleTalk]:
	talks = frappe.get_list(
		"Event Talk", filters={"event": event}, fields=["name", "title"], order_by="title"
	)
	return build_schedule_talks(talks)


def build_schedule_talks(talks: list) -> list[ScheduleTalk]:
	speakers = speaker_names([str(talk.name) for talk in talks])
	return [
		ScheduleTalk(name=str(talk.name), title=cstr(talk.title), speakers=speakers.get(str(talk.name), []))
		for talk in talks
	]


def speaker_names(talks: list[str]) -> dict[str, list[str]]:
	return {
		talk: [profile.display_name for profile in profiles]
		for talk, profiles in speaker_profiles(talks).items()
	}


def speaker_profiles(talks: list[str], fields: list[str] | None = None) -> dict[str, list]:
	"""Speaker Profile rows of each talk, in speaker order."""
	if not talks:
		return {}
	rows = frappe.get_all(
		"Talk Speaker",
		filters={"parenttype": "Event Talk", "parent": ["in", talks]},
		fields=["parent", "speaker"],
		order_by="idx",
	)
	if not rows:
		return {}
	speaker_ids = list({row.speaker for row in rows if row.speaker})
	if not speaker_ids:
		return {}
	profiles = {
		str(profile.name): profile
		for profile in frappe.get_all(
			"Speaker Profile",
			filters={"name": ["in", speaker_ids]},
			fields=["name", "display_name", *(fields or [])],
		)
	}
	by_talk: dict[str, list] = {}
	for row in rows:
		if row.speaker in profiles:
			by_talk.setdefault(str(row.parent), []).append(profiles[row.speaker])
	return by_talk


def get_event_schedule(event: str) -> EventSchedule:
	"""Read the event's schedule, tracks, item types, sessions and accepted talks without mutating DB."""
	doc = get_event_doc(event)
	event_id = str(doc.name)
	perms = event_section_permissions(event_id, "talks", team=doc.team or "")
	if not perms["can_read"]:
		CannotManageEvent.throw()

	schedule_row = frappe.db.get_value(
		"Buzz Schedule", {"event": event_id}, ["name", "is_published", "days"], as_dict=True
	)
	if schedule_row:
		schedule_name = str(schedule_row.name)
		is_published = bool(schedule_row.is_published)
		raw_days = frappe.parse_json(schedule_row.days or "[]")
		raw_items = frappe.get_all(
			"Buzz Schedule Item",
			filters={"parenttype": "Buzz Schedule", "parent": schedule_name},
			fields=list(ITEM_FIELDS),
			order_by="idx asc",
		)
	else:
		schedule_name = None
		is_published = False
		raw_days = frappe.parse_json(event_days(event_id))
		raw_items = []

	used_tracks = {str(row.track) for row in raw_items if row.track}
	tracks = schedule_tracks_for(schedule_name, used_tracks)
	track_titles = {track.name: track.title for track in tracks}
	talk_rows = frappe.get_all(
		"Event Talk", filters={"event": event_id}, fields=["name", "title"], order_by="title"
	)
	talks = build_schedule_talks(talk_rows)
	talks_by_name = {talk.name: talk for talk in talks}

	sorted_items = sorted(
		raw_items, key=lambda row: (str(row.date), to_timedelta(row.start_time), row.idx or 0)
	)
	items = [schedule_item_detail(row, track_titles, talks_by_name) for row in sorted_items]
	days = [ScheduleDay(date=str(day["date"]), label=cstr(day.get("label"))) for day in raw_days]
	return EventSchedule(
		schedule=schedule_name,
		event=event_id,
		event_title=cstr(doc.title),
		is_published=is_published,
		can_write=perms["can_write"],
		days=days,
		tracks=tracks,
		item_types=schedule_item_types_for(doc.team),
		items=items,
		talks=talks,
	)


def schedule_tracks_for(schedule_name: str | None, used_tracks: set[str]) -> list[ScheduleTrackItem]:
	custom = (
		frappe.get_all(
			"Buzz Schedule Track",
			filters={"schedule": schedule_name},
			fields=list(TRACK_FIELDS),
			order_by="sequence asc, creation asc",
		)
		if schedule_name
		else []
	)
	standard = frappe.get_all(
		"Buzz Schedule Track",
		filters={"is_standard": 1},
		fields=list(TRACK_FIELDS),
		order_by="sequence asc",
	)
	kept_standard = [row for row in standard if not custom or str(row.name) in used_tracks]
	items = [
		ScheduleTrackItem(
			name=str(row.name),
			title=cstr(row.title),
			color=row.color,
			capacity=int(row.capacity or 0),
			sequence=int(row.sequence or 0),
			is_standard=bool(row.is_standard),
		)
		for row in [*kept_standard, *custom]
	]
	return sorted(items, key=lambda track: (track.sequence, track.name))


def schedule_item_types_for(team: str | None) -> list[ScheduleItemTypeInfo]:
	query_args = (
		{"or_filters": [["is_standard", "=", 1], ["team", "=", team]]}
		if team
		else {"filters": {"is_standard": 1}}
	)
	rows = frappe.get_all(
		"Buzz Schedule Item Type",
		fields=list(ITEM_TYPE_FIELDS),
		order_by="is_standard desc, creation asc",
		**query_args,
	)
	return [
		ScheduleItemTypeInfo(
			name=str(row.name),
			title=cstr(row.title),
			color=row.color,
			default_duration=int(row.default_duration or 30),
			spans_all_tracks=bool(row.spans_all_tracks),
			is_standard=bool(row.is_standard),
		)
		for row in rows
	]


def format_schedule_time(value) -> str:
	if value is None or value == "":
		return "00:00:00"
	total = int(to_timedelta(value).total_seconds())
	hours, rem = divmod(total, 3600)
	minutes, seconds = divmod(rem, 60)
	return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def schedule_item_detail(
	row, track_titles: dict[str, str], talks_by_name: dict[str, ScheduleTalk]
) -> ScheduleItemDetail:
	talk_id = (
		str(row.reference_document)
		if row.reference_doctype == "Event Talk" and row.reference_document
		else None
	)
	track_name = None if row.all_tracks or not row.track else str(row.track)
	return ScheduleItemDetail(
		name=str(row.name),
		date=str(row.date),
		type=str(row.type),
		title=cstr(row.title),
		start_time=format_schedule_time(row.start_time),
		end_time=format_schedule_time(row.end_time),
		duration_minutes=int(round((row.duration or 0) / 60)),
		all_tracks=bool(row.all_tracks),
		track=track_name,
		track_title=track_titles.get(track_name) if track_name else None,
		talk=talk_id,
		speakers=talks_by_name[talk_id].speakers if talk_id and talk_id in talks_by_name else [],
	)


def resolve_schedule_track(tracks: list[ScheduleTrackItem], ref: str) -> ScheduleTrackItem:
	by_name = [track for track in tracks if track.name == ref]
	if by_name:
		return by_name[0]
	by_title = [track for track in tracks if track.title == ref]
	if len(by_title) > 1:
		frappe.throw(_("Multiple tracks are titled {0}; pass the track name instead.").format(ref))
	if by_title:
		return by_title[0]
	frappe.throw(_("Track {0} does not belong to this schedule.").format(ref))


def update_event_schedule(
	event: str,
	*,
	is_published: bool | None = None,
	days: list[dict] | None = None,
	add_tracks: list[dict] | None = None,
	update_tracks: list[dict] | None = None,
	remove_tracks: list[str] | None = None,
	add_items: list[dict] | None = None,
	update_items: list[dict] | None = None,
	remove_items: list[str] | None = None,
) -> EventSchedule:
	"""Create the event schedule if needed and apply track, day, item and publish changes."""
	event_doc = manageable_event(event, "talks")
	event_id = str(event_doc.name)
	schedule_name = get_or_create_schedule(event_id)

	if update_tracks:
		apply_track_updates(schedule_name, update_tracks)
	if add_tracks:
		apply_track_additions(schedule_name, add_tracks)

	schedule_doc = frappe.get_doc("Buzz Schedule", schedule_name)
	used_tracks = {str(row.track) for row in schedule_doc.items if row.track}
	current_tracks = schedule_tracks_for(schedule_name, used_tracks)

	removed_names: set[str] = set()
	tracks_to_delete: list[str] = []
	for ref in remove_tracks or []:
		target = resolve_schedule_track(current_tracks, ref)
		if target.is_standard:
			frappe.throw(
				_("{0} is a default track and cannot be removed. Remove its items instead.").format(
					target.title
				)
			)
		schedule_doc.set("items", [row for row in schedule_doc.items if row.track != target.name])
		removed_names.add(target.name)
		if target.name not in tracks_to_delete:
			tracks_to_delete.append(target.name)

	active_tracks = [track for track in current_tracks if track.name not in removed_names]

	if days is not None:
		schedule_doc.days = frappe.as_json(days)

	for item_name in remove_items or []:
		row = find_schedule_item(schedule_doc, item_name)
		schedule_doc.remove(row)

	for patch in update_items or []:
		apply_item_update(schedule_doc, patch, active_tracks)

	if add_items:
		item_types_by_name = {
			item_type.name: item_type for item_type in schedule_item_types_for(event_doc.team)
		}
		for spec in add_items:
			schedule_doc.append("items", build_schedule_item_row(spec, active_tracks, item_types_by_name))

	if is_published is not None:
		schedule_doc.is_published = int(is_published)

	schedule_doc.save()
	for track_name in tracks_to_delete:
		# Authorized above via manageable_event(..., "talks"); track belongs to schedule_name and items are cleared.
		frappe.delete_doc("Buzz Schedule Track", track_name, ignore_permissions=True)

	return get_event_schedule(event_id)


def apply_track_updates(schedule_name: str, patches: list[dict]) -> None:
	used_tracks = set(
		frappe.get_all(
			"Buzz Schedule Item",
			filters={"parenttype": "Buzz Schedule", "parent": schedule_name, "track": ["is", "set"]},
			pluck="track",
		)
	)
	for patch in patches:
		tracks = schedule_tracks_for(schedule_name, used_tracks)
		target = resolve_schedule_track(tracks, patch["track"])
		track_name = target.name
		if target.is_standard:
			track_name = fork_standard_track(schedule_name, target.name)
			# Its items moved to the copy, so the standard track is no longer in use here.
			used_tracks.discard(target.name)
			used_tracks.add(track_name)
		track_doc = frappe.get_doc("Buzz Schedule Track", track_name)
		track_doc.update(
			{field: patch[field] for field in TRACK_EDITABLE_FIELDS if patch.get(field) is not None}
		)
		track_doc.save()


def apply_track_additions(schedule_name: str, specs: list[dict]) -> None:
	if not frappe.db.exists("Buzz Schedule Track", {"schedule": schedule_name}):
		for standard_name in frappe.get_all(
			"Buzz Schedule Track", filters={"is_standard": 1}, pluck="name", order_by="sequence asc"
		):
			fork_standard_track(schedule_name, str(standard_name))
	next_seq = frappe.db.count("Buzz Schedule Track", {"schedule": schedule_name})
	for spec in specs:
		sequence = spec["sequence"] if spec.get("sequence") is not None else next_seq
		frappe.get_doc(
			{
				"doctype": "Buzz Schedule Track",
				"schedule": schedule_name,
				"title": spec["title"],
				"color": spec.get("color"),
				"capacity": spec.get("capacity") or 0,
				"sequence": sequence,
			}
		).insert()
		next_seq += 1


def find_schedule_item(schedule_doc, item_name: str):
	row = next((entry for entry in schedule_doc.items if str(entry.name) == str(item_name)), None)
	if not row:
		frappe.throw(_("Schedule has no item {0}.").format(item_name))
	return row


def apply_item_update(schedule_doc, patch: dict, active_tracks: list[ScheduleTrackItem]) -> None:
	row = find_schedule_item(schedule_doc, patch["name"])
	for field in ("date", "type", "title"):
		if patch.get(field) is not None:
			row.set(field, patch[field])

	if patch.get("start_time") is not None:
		row.start_time = patch["start_time"]
	if patch.get("end_time") is not None:
		row.end_time = patch["end_time"]
	elif patch.get("duration_minutes") is not None:
		row.duration = patch["duration_minutes"] * 60
		row.end_time = None
	elif patch.get("start_time") is not None:
		row.end_time = None

	if patch.get("all_tracks") is True:
		row.all_tracks = 1
		row.track = None
	elif patch.get("track") is not None:
		row.all_tracks = 0
		row.track = resolve_schedule_track(active_tracks, patch["track"]).name
	elif patch.get("all_tracks") is False:
		row.all_tracks = 0
		if not row.track and active_tracks:
			row.track = active_tracks[0].name

	if patch.get("talk") is not None:
		if patch["talk"] == "":
			row.reference_doctype = None
			row.reference_document = None
		else:
			row.reference_doctype = "Event Talk"
			row.reference_document = str(patch["talk"])


def build_schedule_item_row(
	spec: dict,
	active_tracks: list[ScheduleTrackItem],
	item_types_by_name: dict[str, ScheduleItemTypeInfo],
) -> dict:
	talk = spec.get("talk")
	type_name = spec.get("type") or ("Talk" if talk else "Custom")
	item_type = item_types_by_name.get(type_name)
	row: dict = {"date": spec["date"], "type": type_name, "start_time": spec["start_time"]}
	if spec.get("title") is not None:
		row["title"] = spec["title"]
	if spec.get("end_time") is not None:
		row["end_time"] = spec["end_time"]
	elif spec.get("duration_minutes") is not None:
		row["duration"] = spec["duration_minutes"] * 60
	else:
		default_minutes = item_type.default_duration if item_type and item_type.default_duration else 30
		row["duration"] = default_minutes * 60

	if spec.get("all_tracks") is True:
		row["all_tracks"] = 1
	elif spec.get("track") is not None:
		row["all_tracks"] = 0
		row["track"] = resolve_schedule_track(active_tracks, spec["track"]).name
	elif item_type and item_type.spans_all_tracks:
		row["all_tracks"] = 1
	else:
		row["all_tracks"] = 0
		row["track"] = active_tracks[0].name if active_tracks else None

	if talk:
		row["reference_doctype"] = "Event Talk"
		row["reference_document"] = str(talk)
	return row
