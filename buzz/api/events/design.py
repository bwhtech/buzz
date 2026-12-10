import frappe
from frappe import _

from buzz.api.events.exceptions import CannotManageEvent
from buzz.api.events.services import get_event_doc, manageable_event
from buzz.events.doctype.buzz_theme.background import FAMILY_LABELS
from buzz.events.doctype.buzz_theme.buzz_theme import event_design_enabled, resolve_theme
from buzz.permissions import event_section_permissions

EVENT_THEME_PREFIX = "Event Design "
EVENT_FIELDS = (
	"name",
	"title",
	"route",
	"banner_image",
	"start_date",
	"start_time",
	"end_date",
	"end_time",
	"time_zone",
	"about",
	"theme",
)
TOKEN_FIELDS = ("token", "type", "value", "dark_value")
TYPOGRAPHY_FIELDS = (
	"role",
	"font_family",
	"font_weight",
	"font_style",
	"font_size",
	"letter_spacing",
	"line_height",
	"text_transform",
)


@frappe.whitelist()
def get_event_design(event: str) -> dict:
	"""The event, the theme its page draws with, and the themes it could switch to."""
	doc = get_event_doc(event)
	if not event_section_permissions(event, "details", team=doc.team or "")["can_read"]:
		CannotManageEvent.throw()
	if not event_design_enabled():
		return {"enabled": False}
	theme = frappe.get_doc("Buzz Theme", current_theme(doc))
	return {
		"enabled": True,
		"event": {field: doc.get(field) for field in EVENT_FIELDS} | {"name": str(doc.name)},
		"design": design_of(theme),
		"themes": theme_choices(str(doc.name)),
	}


@frappe.whitelist(methods=["POST"])
def save_event_design(event: str, design: dict | str) -> dict:
	"""Store the design on the event's own theme, creating it the first time; shared themes stay as they are."""
	doc = designable_event(event)
	design = frappe._dict(frappe.parse_json(design))
	theme = event_theme(doc, design.get("theme_name"))
	apply_design(theme, design)
	theme.flags.ignore_permissions = True
	theme.save()
	if doc.theme != theme.name:
		doc.db_set("theme", theme.name)
	return design_of(theme)


@frappe.whitelist(methods=["POST"])
def reset_event_design(event: str, theme: str | None = None) -> None:
	"""Point the event back at `theme`, or at the site default when None."""
	doc = designable_event(event)
	if theme and theme not in {choice.name for choice in theme_choices(str(doc.name))}:
		frappe.throw(_("Theme {0} is not available").format(theme))
	doc.db_set("theme", theme)


def designable_event(event: str):
	if not event_design_enabled():
		frappe.throw(_("The event page designer is turned off on this site."), frappe.PermissionError)
	return manageable_event(event)


def current_theme(doc) -> str:
	return resolve_theme(doc.theme, frappe.db.get_single_value("Buzz Settings", "event_page_theme"))


def event_theme_name(event: str) -> str:
	return f"{EVENT_THEME_PREFIX}{event}"


def event_theme(doc, base_theme: str | None = None):
	"""The event's own theme, or a new one copied from the theme its page draws with now."""
	name = event_theme_name(str(doc.name))
	if frappe.db.exists("Buzz Theme", name):
		return frappe.get_doc("Buzz Theme", name)
	base = frappe.get_doc("Buzz Theme", resolve_theme(base_theme, doc.theme, current_theme(doc)))
	theme = frappe.copy_doc(base)
	theme.update({"theme_name": name, "is_standard": 0, "enabled": 1})
	return theme


def apply_design(theme, design: frappe._dict) -> None:
	"""Copies the studio's fields onto the theme; Buzz Theme.validate rejects anything out of bounds."""
	for field in ("color_scheme", "background_style", "palette"):
		if field in design:
			theme.set(field, design[field])
	if family := design.get("background_family"):
		theme.background_family = FAMILY_LABELS.get(family.lower(), family)
	if design.get("tokens") is not None:
		theme.set("tokens", [pick(row, TOKEN_FIELDS) for row in design.tokens])
	if design.get("typography") is not None:
		theme.set("typography", [pick(row, TYPOGRAPHY_FIELDS) for row in design.typography])


def pick(row: dict, fields: tuple[str, ...]) -> dict:
	return {field: row.get(field) for field in fields}


def design_of(theme) -> dict:
	return {
		"theme_name": theme.name,
		"is_standard": bool(theme.is_standard),
		"color_scheme": theme.color_scheme,
		"background_family": (theme.background_family or "Minimal").lower(),
		"background_style": theme.background_style or "solid",
		"palette": theme.palette,
		"tokens": [pick(row, TOKEN_FIELDS) for row in theme.tokens],
		"typography": [pick(row, TYPOGRAPHY_FIELDS) for row in theme.typography],
	}


def theme_choices(event: str) -> list[dict]:
	"""Enabled themes, leaving out other events' own designs."""
	themes = frappe.get_all(
		"Buzz Theme",
		filters={"enabled": 1},
		fields=["name", "theme_name", "is_standard", "color_scheme", "background_family", "background_style"],
		order_by="is_standard desc, creation asc",
	)
	own = event_theme_name(event)
	return [theme for theme in themes if theme.name == own or not theme.name.startswith(EVENT_THEME_PREFIX)]
