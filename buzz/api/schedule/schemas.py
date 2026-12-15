from pydantic import Field

from buzz.api.schemas import APIResponse


class ScheduleTalk(APIResponse):
	name: str
	title: str
	speakers: list[str]


class ScheduleDay(APIResponse):
	date: str
	label: str


class ScheduleTrackItem(APIResponse):
	name: str
	title: str
	color: str | None = None
	capacity: int = 0
	sequence: int = 0
	is_standard: bool = False


class ScheduleItemTypeInfo(APIResponse):
	name: str
	title: str
	color: str | None = None
	default_duration: int = 30
	spans_all_tracks: bool = False
	is_standard: bool = False


class ScheduleItemDetail(APIResponse):
	name: str
	date: str
	type: str
	title: str
	start_time: str
	end_time: str
	duration_minutes: int
	all_tracks: bool
	track: str | None = None
	track_title: str | None = None
	talk: str | None = None
	speakers: list[str] = Field(default_factory=list)


class EventSchedule(APIResponse):
	schedule: str | None
	event: str
	event_title: str
	is_published: bool
	can_write: bool
	days: list[ScheduleDay]
	tracks: list[ScheduleTrackItem]
	item_types: list[ScheduleItemTypeInfo]
	items: list[ScheduleItemDetail]
	talks: list[ScheduleTalk]
