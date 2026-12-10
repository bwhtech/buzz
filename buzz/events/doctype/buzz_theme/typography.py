import re
from urllib.parse import quote_plus

from frappe import _

from buzz.events.doctype.buzz_theme.tokens import FONT_STACKS, GOOGLE_FONT_FAMILIES

ROLES = ("Title", "Display", "Body", "Highlight")
FONT_WEIGHTS = ("", "300", "400", "500", "600", "700", "800")
FONT_STYLES = ("normal", "italic")
TEXT_TRANSFORMS = ("none", "uppercase", "lowercase", "capitalize")

MEASURE = re.compile(r"^(-?[0-9]*\.?[0-9]+)(px|rem|em)?$")
# Field -> unit -> inclusive range; "" is a unitless number.
RANGES = {
	"font_size": {"px": (10, 96), "rem": (0.6, 6)},
	"letter_spacing": {"em": (-0.1, 0.3), "px": (-4, 12), "": (0, 0)},
	"line_height": {"": (0.95, 2.0)},
}
# Role -> the classic theme token each value also stands in for.
TOKEN_BRIDGES = {
	"Title": {"family": "font-title", "size": "title-size"},
	"Display": {"family": "font-display"},
	"Body": {"family": "font-body"},
}


def is_valid_measure(field: str, value: str | None) -> bool:
	if not value:
		return True
	match = MEASURE.match(value)
	limits = match and RANGES[field].get(match.group(2) or "")
	return bool(limits) and limits[0] <= float(match.group(1)) <= limits[1]


def typography_error(row) -> str | None:
	if row.role not in ROLES:
		return _("{0} is not a typography role").format(row.role)
	if row.font_family and row.font_family not in FONT_STACKS:
		return _("{0} is not an allowed font").format(row.font_family)
	choices = {
		"font_weight": FONT_WEIGHTS,
		"font_style": FONT_STYLES,
		"text_transform": TEXT_TRANSFORMS,
	}
	for field, allowed in choices.items():
		if (value := row.get(field)) and value not in allowed:
			return _("{0} is not an allowed value for {1}").format(value, field)
	for field in RANGES:
		if not is_valid_measure(field, row.get(field)):
			return _("{0} is out of range for {1}").format(row.get(field), field)
	return None


def typography_declarations(row) -> list[str]:
	"""CSS custom properties for one valid row; empty values fall back to base.css."""
	values = {
		"family": FONT_STACKS.get(row.font_family or ""),
		"weight": row.font_weight,
		"style": row.font_style,
		"size": row.font_size,
		"tracking": row.letter_spacing,
		"leading": row.line_height,
		"transform": row.text_transform,
	}
	role = row.role.lower()
	declarations = [f"--type-{role}-{key}: {value};" for key, value in values.items() if value]
	bridges = TOKEN_BRIDGES.get(row.role, {})
	return declarations + [f"--{token}: {values[key]};" for key, token in bridges.items() if values[key]]


def fonts_url(rows) -> str | None:
	"""One Google Fonts stylesheet for the fonts these rows use, or None when none need loading."""
	families = sorted({row.font_family for row in rows if row.font_family in GOOGLE_FONT_FAMILIES})
	if not families:
		return None
	query = "&".join(f"family={quote_plus(family)}:{GOOGLE_FONT_FAMILIES[family]}" for family in families)
	return f"https://fonts.googleapis.com/css2?{query}&display=swap"
