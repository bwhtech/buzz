"""Who's going, on the page's ticket card: a count and a few initials, never a name or an address."""

import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.query_builder.functions import Coalesce, Count
from frappe.utils import get_abbr
from markupsafe import Markup, escape
from pypika.functions import Lower, NullIf, Trim

from buzz.events.countdown import event_countdown
from buzz.users import email_of

FACES = 4
# With fewer guests, initials can give away who is coming.
MINIMUM_GUESTS = 5
# Newest tickets read first; enough for four different people unless one buyer holds dozens
RECENT_TICKETS = 50


def guest_summary(event) -> dict | None:
	# Sold elsewhere means Buzz has no guests to count
	if not event.show_guest_count or event.external_registration_page:
		return None
	guests = Guests(str(event.name))
	total = guests.count()
	if total < MINIMUM_GUESTS:
		return None

	email = (email_of(frappe.session.user) or "").lower()
	your_name = guests.name_of(email) if email else None
	includes_you = your_name is not None
	over = bool(event.start_date) and not event_countdown(event)

	names = [your_name] if includes_you else []
	names += guests.newest_names(FACES - len(names), excluding=email if includes_you else None)

	line = escape(_("{0} went") if over else _("{0} going"))
	return {
		"initials": [initials_of(name) for name in names],
		"label": line.format(Markup("<strong>{0}</strong>").format(f"{total:,}")),
	}


def initials_of(name: str | None) -> str:
	"""Up to two initials, or "" when the name has no letter or digit to take one from."""
	words = []
	for word in (name or "").split():
		# Emoji and punctuation are skipped: cut in half, an emoji renders as a broken box
		start = next((index for index, char in enumerate(word) if char.isalnum()), None)
		if start is not None:
			words.append(word[start:])
	return get_abbr(" ".join(words)).upper() if words else ""


class Guests:
	"""People holding a confirmed ticket: one per email, and one per ticket without it."""

	def __init__(self, event: str):
		self.event = event
		self.ticket = frappe.qb.DocType("Event Ticket")
		email = Lower(Trim(self.ticket.attendee_email))
		self.key = Coalesce(NullIf(email, ""), self.ticket.name)

	def tickets(self):
		# Both columns lead the (event, docstatus, creation) index
		return frappe.qb.from_(self.ticket).where(
			(self.ticket.event == self.event) & (self.ticket.docstatus == 1)
		)

	def count(self) -> int:
		return self.tickets().select(Count(self.key).distinct()).run()[0][0]

	def name_of(self, email: str) -> str | None:
		"""The name on this person's newest ticket, or None when they hold none."""
		# The plain column, whose collation ignores case, so its own index is used
		query = self.tickets().select(self.ticket.attendee_name).where(self.ticket.attendee_email == email)
		rows = query.orderby(self.ticket.creation, order=Order.desc).limit(1).run()
		return (rows[0][0] or "") if rows else None

	def newest_names(self, limit: int, excluding: str | None = None) -> list[str]:
		"""The latest guests' names, in index order so a big event costs no more than a small one."""
		query = self.tickets().select(self.key, self.ticket.attendee_name)
		query = query.orderby(self.ticket.creation, order=Order.desc)
		recent = query.limit(RECENT_TICKETS).run()
		names = first_names(recent, excluding)
		if len(names) < limit and len(recent) == RECENT_TICKETS:
			names = first_names(query.run(), excluding)
		return names[:limit]


def first_names(tickets, excluding: str | None) -> list[str]:
	"""Each guest's name on their first ticket in the list."""
	names = {}
	for guest, name in tickets:
		if guest != excluding:
			names.setdefault(guest, name or "")
	return list(names.values())
