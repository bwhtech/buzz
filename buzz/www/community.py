import frappe
from frappe import _
from frappe.utils import add_days, get_url, today

from buzz.events.default_og_image import static_og_image
from buzz.events.doctype.buzz_team.team_map import TeamMap
from buzz.events.doctype.buzz_team.team_page import group_by_day
from buzz.www.site_header import apply_site_context
from buzz.www.structured_data import faq_page

no_cache = 1

PRICING_URL = "https://buzz.events/pricing"

# Day offset from today, time, title, venue, city, country, latitude, longitude.
PREVIEW_EVENTS = [
	(-13, "18:30", "Zine Swap", "Stardio Studio", "Berlin", "Germany", 52.5, 13.4),
	(-6, "19:00", "Claude Meetup BLR", "Samagata Foundation", "Bengaluru", "India", 12.97, 77.59),
	(3, "20:00", "Coffee @ Subko", "The Craftery by Subko", "Bengaluru", "India", 12.97, 77.59),
	(5, "18:00", "Night Market", "Markthalle Neun", "Berlin", "Germany", 52.5, 13.4),
	(12, "19:30", "Rust & Ramen", "Shibuya Stream", "Tokyo", "Japan", 35.66, 139.7),
]


def get_context(context):
	if not frappe.db.get_single_value("Buzz Settings", "enable_communities"):
		raise frappe.PageDoesNotExistError
	# Old "create a community" links, from before it moved into the dashboard.
	if "create" in frappe.form_dict:
		frappe.local.flags.redirect_location = "/b/communities/new"
		raise frappe.Redirect(302)
	apply_site_context(context)
	context.update(CommunityLanding().as_context())
	questions = [
		(item["question"], item["answer"].replace("{pro}", "Pro"))
		for group in context.faq_groups
		for item in group["questions"]
	]
	context.structured_data = faq_page(questions)


class CommunityLanding:
	"""The /community landing page. Its community page preview runs on made-up events."""

	def as_context(self) -> dict:
		cards = [self.card(*event) for event in PREVIEW_EVENTS]
		upcoming = [card for card in cards if card["date"] >= today()]
		past = [card for card in reversed(cards) if card["date"] < today()]
		team_map = TeamMap(upcoming, past).as_context()
		# Opens on every event: a visitor's own country would filter the preview down to one or two.
		team_map["page_data"]["time_zone_countries"] = {}
		description = _("Host events, gather your people and grow together. One page, free to start.")
		return {
			"title": _("Communities"),
			"meta": frappe._dict(
				description=description, url=get_url("/community"), **static_og_image("community")
			),
			"features": self.features(),
			"faq_groups": self.faq(),
			"upcoming_days": group_by_day(upcoming),
			"past_days": group_by_day(past),
			**team_map,
		}

	def card(self, offset, time, title, place, city, country, latitude, longitude) -> dict:
		return {
			"route": frappe.scrub(title),
			"date": str(add_days(today(), offset)),
			"title": title,
			"url": "#",
			"time": time,
			"host_names": "Stardio",
			"place": place,
			"is_attending": offset == 3,
			"city": city,
			"country": country,
			"latitude": latitude,
			"longitude": longitude,
		}

	def features(self) -> list[dict]:
		"""The "Built on Buzz" cards. Each key picks its little screen in community_why_buzz.html."""
		features = [
			(
				"tickets",
				_("Tickets and sponsors"),
				_("Free passes, paid tickets, coupons and sponsor tiers."),
			),
			("checkin", _("QR check-in"), _("Scan QR tickets at the door with any phone.")),
			("payments", _("Payments"), _("Accept UPI, cards and international payments.")),
			(
				"forms",
				_("Forms and feedback"),
				_("Ask questions at sign-up and collect feedback afterwards."),
			),
			("mail", _("Announcements"), _("Email everyone on the guest list at once.")),
			("assistant", _("AI assistant"), _("Create and run events from your AI tool over MCP.")),
			("talks", _("Talk proposals"), _("Collect speaker pitches and choose your line-up.")),
			("reports", _("Reports"), _("Watch ticket sales, sign-ups and check-ins live.")),
			("code", _("Open source"), _("Host Buzz on your own server with the same code we run.")),
		]
		return [{"key": key, "title": title, "hint": hint} for key, title, hint in features]

	def faq(self) -> list[dict]:
		"""Grouped questions. {pro} in an answer renders as the Pro badge."""
		return [
			self.faq_group(
				_("Getting started"),
				(
					_("Is it free to start?"),
					_("Yes. Creating a community, listing events and free tickets cost nothing."),
				),
				(
					_("Can I list events hosted on other sites?"),
					_(
						"Yes. Anyone can submit a Buzz event or a link from another site. You decide what appears on your page."
					),
				),
			),
			self.faq_group(
				_("Payments"),
				(
					_("Can I host paid events?"),
					_(
						"Yes. On the free plan, Buzz takes a small cut of each ticket sold. On {pro}, there's no cut when you bring your own payment provider."
					),
					PRICING_URL,
				),
				(
					_("Can Buzz collect sponsor payments for me?"),
					_("Yes. Sponsors pay through Buzz on your behalf, at the same rates as tickets."),
					PRICING_URL,
				),
			),
			self.faq_group(
				_("Your brand and hosting"),
				(
					_("Can I use my own domain?"),
					_(
						"Yes, on {pro}. Your community can live at a domain like events.yourgroup.com, with your own logo and colours."
					),
				),
				(
					_("Can I host it myself?"),
					_("Yes. Buzz is open source, so you can run the same code on your own server."),
				),
			),
		]

	def faq_group(self, label: str, *questions: tuple) -> dict:
		keys = ("question", "answer", "link")
		return {
			"label": label,
			"questions": [dict(zip(keys, question, strict=False)) for question in questions],
		}
