import re

from frappe import _

REQUIRED_TOKENS = {
	"page-bg": "Color",
	"surface": "Color",
	"surface-raised": "Color",
	"border": "Color",
	"ink": "Color",
	"ink-title": "Color",
	"ink-strong": "Color",
	"ink-body": "Color",
	"ink-muted": "Color",
	"accent": "Color",
	"accent-hover": "Color",
	"accent-ink": "Color",
	"font-body": "Font",
	"font-display": "Font",
	"font-title": "Font",
	"title-size": "Dimension",
	"radius": "Dimension",
	"radius-banner": "Dimension",
	"page-width": "Dimension",
}

# Fonts are picked by name, never typed: a free-text stack is a way out of the CSS rule.
FONT_STACKS = {
	"Inter": "Inter, Inter Fallback, system-ui, sans-serif",
	"Newsreader": "Newsreader, Georgia, serif",
	"Lora": "Lora, Georgia, serif",
	"League Gothic": "League Gothic, Impact, sans-serif",
	"Bebas Neue": "Bebas Neue, League Gothic, Impact, sans-serif",
	"Press Start 2P": r"Press Start \32 P, ui-monospace, monospace",
}

# Each font's Google Fonts axis spec; League Gothic ships with Buzz.
GOOGLE_FONT_FAMILIES = {
	"Inter": "ital,wght@0,300..800;1,300..800",
	"Newsreader": "ital,wght@0,300..800;1,300..800",
	"Lora": "ital,wght@0,400..700;1,400..700",
	"Bebas Neue": "wght@400",
	"Press Start 2P": "wght@400",
}

TOKEN_NAME = re.compile(r"^[a-z][a-z0-9-]*$")
VALUE_PATTERNS = {
	"Color": re.compile(
		r"^(#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})|(rgba?|oklch)\([0-9.%,/ ]+\))$", re.IGNORECASE
	),
	"Dimension": re.compile(r"^(0|[0-9]*\.?[0-9]+(px|rem|em|ch|%))$"),
}


def token_error(token: str, token_type: str, value: str, dark_value: str | None = None) -> str | None:
	if not TOKEN_NAME.match(token or ""):
		return _("Token {0} may only use lowercase letters, digits and hyphens").format(token)
	expected_type = REQUIRED_TOKENS.get(token)
	if expected_type and token_type != expected_type:
		return _("Token {0} must be of type {1}").format(token, expected_type)
	for candidate in (value, dark_value if token_type == "Color" else None):
		if candidate is not None and not is_valid_value(token_type, candidate):
			return _("{0} is not a valid {1} for token {2}").format(candidate, token_type, token)
	if expected_type == "Color" and not dark_value:
		return _("Token {0} needs a dark value").format(token)
	return None


def is_valid_value(token_type: str, value: str) -> bool:
	if token_type == "Font":
		return value in FONT_STACKS
	pattern = VALUE_PATTERNS.get(token_type)
	return bool(pattern and pattern.match(value))


def css_value(token_type: str, value: str, dark_value: str | None = None) -> str:
	if token_type == "Font":
		return FONT_STACKS[value]
	# light-dark() picks by the root's color-scheme, which the page's mode toggle flips
	if token_type == "Color" and dark_value:
		return f"light-dark({value}, {dark_value})"
	return value
