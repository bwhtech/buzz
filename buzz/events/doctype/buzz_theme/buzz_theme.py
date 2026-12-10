# Copyright (c) 2026, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils.caching import redis_cache

from buzz.events.doctype.buzz_theme.background import (
	DEFAULT_FAMILY,
	DEFAULT_STYLE,
	background_error,
	palette_error,
)
from buzz.events.doctype.buzz_theme.tokens import REQUIRED_TOKENS, css_value, token_error
from buzz.events.doctype.buzz_theme.typography import fonts_url, typography_declarations, typography_error

COLOR_SCHEMES = ("dark", "light")


class BuzzTheme(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from buzz.events.doctype.buzz_theme_token.buzz_theme_token import BuzzThemeToken
		from buzz.events.doctype.buzz_theme_typography.buzz_theme_typography import BuzzThemeTypography

		background_family: DF.Literal["Minimal", "Ambient"]
		background_style: DF.Data | None
		color_scheme: DF.Literal["dark", "light"]
		enabled: DF.Check
		is_standard: DF.Check
		palette: DF.Data | None
		theme_name: DF.Data
		tokens: DF.Table[BuzzThemeToken]
		typography: DF.Table[BuzzThemeTypography]
	# end: auto-generated types

	def before_insert(self):
		if not self.tokens:
			self.set("tokens", default_tokens())

	def validate(self):
		self.validate_standard_theme()
		self.validate_tokens()
		self.validate_required_tokens()
		self.validate_typography()
		self.validate_background()

	def validate_standard_theme(self):
		if self.is_standard and not can_change_standard_themes():
			frappe.throw(_("Standard themes cannot be changed. Duplicate the theme to customise it."))

	def validate_tokens(self):
		for row in self.tokens:
			if error := token_error(row.token, row.type, row.value, row.dark_value):
				frappe.throw(_("Row {0}: {1}").format(row.idx, error))

	def validate_required_tokens(self):
		missing = sorted(set(REQUIRED_TOKENS) - {row.token for row in self.tokens})
		if missing:
			frappe.throw(_("Missing tokens: {0}").format(", ".join(missing)))

	def validate_typography(self):
		roles = [row.role for row in self.typography]
		if len(roles) != len(set(roles)):
			frappe.throw(_("Each typography role may appear only once"))
		for row in self.typography:
			if error := typography_error(row):
				frappe.throw(_("Typography row {0}: {1}").format(row.idx, error))

	def validate_background(self):
		if error := background_error(
			self.background_family or DEFAULT_FAMILY, self.background_style or DEFAULT_STYLE
		):
			frappe.throw(error)
		if error := palette_error(self.palette):
			frappe.throw(error)

	def on_update(self):
		clear_theme_caches()

	def on_trash(self):
		self.validate_standard_theme()
		clear_theme_caches()


def clear_theme_caches():
	theme_css.clear_cache()
	theme_design.clear_cache()


def event_design_enabled() -> bool:
	return bool(frappe.db.get_single_value("Buzz Settings", "enable_event_design"))


def default_tokens() -> list[dict]:
	"""A new theme starts as a copy of the default standard theme's tokens."""
	standard = frappe.get_all("Buzz Theme", filters={"is_standard": 1}, pluck="name", order_by="creation asc")
	if not standard:
		return []
	return frappe.get_all(
		"Buzz Theme Token",
		filters={"parenttype": "Buzz Theme", "parent": standard[0]},
		fields=["token", "type", "value", "dark_value"],
		order_by="idx",
	)


def can_change_standard_themes() -> bool:
	flags = frappe.flags
	return bool(frappe.conf.developer_mode or flags.in_import or flags.in_install or flags.in_migrate)


def resolve_theme(*candidates: str | None) -> str | None:
	"""First enabled theme among the candidates, else any enabled standard theme."""
	enabled = frappe.get_all(
		"Buzz Theme", filters={"enabled": 1}, pluck="name", order_by="is_standard desc, creation asc"
	)
	return next((name for name in candidates if name in enabled), enabled[0] if enabled else None)


@redis_cache(ttl=10 * 24 * 3600)
def theme_css(name: str, typography: bool = False) -> str:
	"""The theme's :root rule; `typography` adds its type groups, which the page designer draws."""
	scheme = frappe.db.get_value("Buzz Theme", name, "color_scheme")
	rows = frappe.get_all(
		"Buzz Theme Token",
		filters={"parenttype": "Buzz Theme", "parent": name},
		fields=["token", "type", "value", "dark_value"],
		order_by="idx",
	)
	# Re-checked here too: a row written past validate (db.set_value, a data import) must not reach the page
	declarations = [
		f"--{row.token}: {css_value(row.type, row.value, row.dark_value)};"
		for row in rows
		if not token_error(row.token, row.type, row.value, row.dark_value)
	]
	if typography:
		declarations += [
			declaration
			for row in typography_rows(name)
			if not typography_error(row)
			for declaration in typography_declarations(row)
		]
	default_mode = scheme if scheme in COLOR_SCHEMES else COLOR_SCHEMES[0]
	# Unquoted attribute values: the page autoescapes, and a quote would turn into &#34;
	modes = " ".join(f":root[data-mode={mode}] {{ color-scheme: {mode}; }}" for mode in COLOR_SCHEMES)
	return f":root {{ color-scheme: {default_mode}; {' '.join(declarations)} }} {modes}"


def typography_rows(name: str) -> list:
	return frappe.get_all(
		"Buzz Theme Typography",
		filters={"parenttype": "Buzz Theme", "parent": name},
		fields=[
			"role",
			"font_family",
			"font_weight",
			"font_style",
			"font_size",
			"letter_spacing",
			"line_height",
			"text_transform",
		],
		order_by="idx",
	)


def default_design() -> dict:
	return {"family": DEFAULT_FAMILY, "style": DEFAULT_STYLE, "palette": None, "fonts_url": None}


@redis_cache(ttl=10 * 24 * 3600)
def theme_design(name: str) -> dict:
	"""What the event page draws behind a theme: its background, palette and font stylesheet."""
	theme = frappe.db.get_value(
		"Buzz Theme", name, ["background_family", "background_style", "palette"], as_dict=True
	)
	if not theme:
		return default_design()
	rows = [row for row in typography_rows(name) if not typography_error(row)]
	design = default_design() | {"fonts_url": fonts_url(rows)}
	# Re-checked like the tokens: a pair written past validate falls back to a plain page
	if not background_error(theme.background_family, theme.background_style):
		design |= {"family": theme.background_family.lower(), "style": theme.background_style}
	if not palette_error(theme.palette):
		design["palette"] = theme.palette
	return design
