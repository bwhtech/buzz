from typing import Any

import frappe
from frappe_factory_bot.frappe_factory_bot.base_factory import BaseFactory

from buzz.events.doctype.event_check_in.event_check_in import EventCheckIn


class EventCheckInFactory(BaseFactory[EventCheckIn]):
	"""A submitted scan of a submitted ticket, at the event's default zone today."""

	doctype = "Event Check In"

	@property
	def default_attributes(self) -> dict[str, Any]:
		from buzz.tests.factories import EventTicketFactory

		ticket = self.overrides.get("ticket") or EventTicketFactory.create("submitted").name
		return {
			"ticket": ticket,
			"event": self.overrides.get("event") or frappe.db.get_value("Event Ticket", ticket, "event"),
			"docstatus": 1,
		}
