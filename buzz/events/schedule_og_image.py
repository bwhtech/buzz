import frappe
from frappe import _

from buzz.events.og_image import EventOgImage, clear, render_if_stale
from buzz.www.event.index import EventPage


class ScheduleOgImage(EventOgImage):
	"""A schedule's share image: the event's banner and theme, with schedule title and summary."""

	def __init__(self, schedule):
		self.schedule = schedule
		super().__init__(frappe.get_doc("Buzz Event", schedule.event), schedule)

	def build_title(self) -> str:
		return f"{_('Schedule')} · {self.event.title}"

	def build_meta_line(self) -> str:
		if not (self.event.is_published and self.event.route):
			return ""
		summary = EventPage(self.event.route).schedule_summary()
		return " · ".join(part for part in [summary, super().build_meta_line()] if part)

	def can_render(self) -> bool:
		return (
			bool(
				self.schedule.is_published
				and self.event.is_published
				and self.event.route
				and self.schedule.items
			)
			and super().can_render()
		)


def generate(schedule_name: str):
	if not frappe.db.exists("Buzz Schedule", schedule_name):
		return
	schedule = frappe.get_doc("Buzz Schedule", schedule_name)
	if not (schedule.is_published and schedule.items):
		clear(schedule)
		return
	render_if_stale(ScheduleOgImage(schedule))


def enqueue_generate(schedule_name: str):
	if frappe.in_test:
		return
	frappe.enqueue(
		"buzz.events.schedule_og_image.generate",
		schedule_name=schedule_name,
		job_id=f"og-image-schedule-{schedule_name}",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def enqueue_for_event(event_name: str):
	if frappe.in_test or not event_name:
		return
	row = frappe.db.get_value(
		"Buzz Schedule", {"event": event_name}, ["name", "is_published", "og_image"], as_dict=True
	)
	if row and (row.is_published or row.og_image):
		enqueue_generate(str(row.name))
