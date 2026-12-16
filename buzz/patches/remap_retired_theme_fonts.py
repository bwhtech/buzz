import frappe

from buzz.events.doctype.buzz_theme.buzz_theme import theme_css

RETIRED_FONTS = {"System": "Inter", "Monospace": "Inter", "Georgia": "Newsreader"}


def execute():
	"""Font tokens may name a system font Buzz no longer offers; move them to the nearest kept face."""
	for retired, kept in RETIRED_FONTS.items():
		frappe.db.set_value(
			"Buzz Theme Token", {"type": "Font", "value": retired}, "value", kept, update_modified=False
		)
	theme_css.clear_cache()
