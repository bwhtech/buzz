import frappe

from buzz.events.doctype.event_check_in_zone.event_check_in_zone import create_default_zone


def execute():
	"""Give every event its default zone, and file existing check-ins under it."""
	events_with_zone = frappe.get_all("Event Check-in Zone", filters={"is_default": 1}, pluck="event")
	for event in frappe.get_all(
		"Buzz Event", filters={"name": ["not in", events_with_zone or [""]]}, pluck="name"
	):
		create_default_zone(event)

	checkin = frappe.qb.DocType("Event Check In")
	zone = frappe.qb.DocType("Event Check-in Zone")
	(
		frappe.qb.update(checkin)
		.join(zone)
		.on((zone.event == checkin.event) & (zone.is_default == 1))
		.set(checkin.zone, zone.name)
		.where(checkin.zone.isnull() | (checkin.zone == ""))
	).run()
