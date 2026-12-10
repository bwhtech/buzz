import re

from frappe import _

# Mirrors FAMILIES in buzz/public/js/backgrounds/catalog.ts, which draws each style.
STYLES_BY_FAMILY = {"minimal": ("solid",), "ambient": ("ascii",)}
FAMILY_LABELS = {family: family.title() for family in STYLES_BY_FAMILY}

# Mirrors PALETTES in buzz/public/js/backgrounds/palettes.ts.
PALETTES = (
	"obsidian",
	"amber",
	"violet",
	"crimson",
	"emerald",
	"ocean",
	"rose",
	"terracotta",
	"cobalt",
	"sage",
)
HEX_COLOUR = re.compile(r"^#[0-9a-f]{6}$", re.IGNORECASE)

DEFAULT_FAMILY = "minimal"
DEFAULT_STYLE = "solid"


def background_error(family: str | None, style: str | None) -> str | None:
	"""Why a family (label or id) and style pair cannot be drawn, or None."""
	styles = STYLES_BY_FAMILY.get((family or "").lower())
	if styles is None:
		return _("{0} is not a page background family").format(family)
	if style not in styles:
		return _("{0} is not a style of the {1} background").format(style, family)
	return None


def palette_error(palette: str | None) -> str | None:
	if not palette or palette in PALETTES or HEX_COLOUR.match(palette):
		return None
	return _("{0} is not a palette or a #rrggbb colour").format(palette)
