import re
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from buzz.events.doctype.buzz_theme.background import STYLES_BY_FAMILY
from buzz.events.doctype.buzz_theme.buzz_theme import resolve_theme, theme_css, theme_design
from buzz.events.doctype.buzz_theme.tokens import FONT_STACKS, GOOGLE_FONT_FAMILIES
from buzz.tests.factories import BuzzThemeFactory


class TestBuzzTheme(IntegrationTestCase):
	def test_copy_of_standard_theme_saves(self):
		theme = BuzzThemeFactory.create()
		css = theme_css(theme.name)
		self.assertIn("--accent: light-dark(#171717, #ffffff);", css)
		self.assertIn(":root[data-mode=light] { color-scheme: light; }", css)

	def test_missing_token_is_rejected(self):
		theme = BuzzThemeFactory.build()
		theme.tokens = [row for row in theme.tokens if row.token != "accent"]
		self.assertRaises(frappe.ValidationError, theme.insert)

	def test_value_that_breaks_out_of_the_rule_is_rejected(self):
		theme = BuzzThemeFactory.build()
		set_token(theme, "accent", "red; } body { display: none } .x {")
		self.assertRaises(frappe.ValidationError, theme.insert)

	def test_dark_value_that_breaks_out_of_the_rule_is_rejected(self):
		theme = BuzzThemeFactory.build()
		token_row(theme, "accent").dark_value = "red; } body { x: y"
		self.assertRaises(frappe.ValidationError, theme.insert)

	def test_required_colour_needs_a_dark_value(self):
		theme = BuzzThemeFactory.build()
		token_row(theme, "accent").dark_value = ""
		self.assertRaises(frappe.ValidationError, theme.insert)

	def test_token_name_is_restricted(self):
		theme = BuzzThemeFactory.build()
		theme.append("tokens", {"token": "x: red; } body {", "type": "Color", "value": "#fff"})
		self.assertRaises(frappe.ValidationError, theme.insert)

	def test_font_must_come_from_the_allowlist(self):
		theme = BuzzThemeFactory.build()
		set_token(theme, "font-body", "Comic Sans MS, cursive")
		self.assertRaises(frappe.ValidationError, theme.insert)

	def test_required_token_keeps_its_type(self):
		theme = BuzzThemeFactory.build()
		set_token(theme, "radius", "#fff", "Color")
		self.assertRaises(frappe.ValidationError, theme.insert)

	def test_extra_tokens_are_allowed(self):
		theme = BuzzThemeFactory.build()
		theme.append("tokens", {"token": "highlight", "type": "Color", "value": "oklch(70% 0.1 200)"})
		theme.insert()
		self.assertIn("--highlight: oklch(70% 0.1 200);", theme_css(theme.name))

	def test_standard_theme_is_read_only_outside_developer_mode(self):
		classic = frappe.get_doc("Buzz Theme", "Classic")
		with patch.dict(frappe.conf, {"developer_mode": 0}):
			self.assertRaises(frappe.ValidationError, classic.save)

	def test_rows_written_past_validation_never_render(self):
		theme = BuzzThemeFactory.create()
		frappe.db.set_value(
			"Buzz Theme Token", token_row(theme, "accent").name, "value", "red; } body { display: none"
		)
		theme_css.clear_cache()
		css = theme_css(theme.name)
		self.assertNotIn("display: none", css)
		self.assertNotIn("--accent:", css)

	def test_new_theme_without_tokens_starts_from_the_standard_theme(self):
		theme = BuzzThemeFactory.create(tokens=[])
		self.assertEqual(token_row(theme, "font-title").value, "League Gothic")

	def test_title_font_and_size_are_theme_choices(self):
		theme = BuzzThemeFactory.build()
		set_token(theme, "font-title", "Georgia")
		set_token(theme, "title-size", "32px")
		theme.insert()
		css = theme_css(theme.name)
		self.assertIn("--font-title: Georgia, serif;", css)
		self.assertIn("--title-size: 32px;", css)

	def test_font_stacks_survive_autoescape(self):
		for stack in FONT_STACKS.values():
			self.assertNotIn('"', stack)

	def test_resolve_theme_skips_disabled(self):
		theme = BuzzThemeFactory.create(enabled=0)
		self.assertEqual(resolve_theme(theme.name, "Paper"), "Paper")
		self.assertEqual(resolve_theme(None, "No Such Theme"), "Classic")


class TestBuzzThemeDesign(IntegrationTestCase):
	def test_typography_rows_stay_out_of_the_classic_css(self):
		theme = BuzzThemeFactory.build(typography=[{"role": "Title", "font_family": "Fraunces"}])
		set_token(theme, "font-title", "Georgia")
		theme.insert()
		css = theme_css(theme.name)
		self.assertNotIn("--type-", css)
		self.assertNotIn("--font-title: Fraunces", css)
		self.assertIn("--font-title: Georgia, serif;", css)

	def test_typography_rows_emit_their_groups(self):
		theme = BuzzThemeFactory.build(
			typography=[
				{"role": "Title", "font_family": "Fraunces", "font_weight": "600", "font_size": "46px"},
				{"role": "Highlight", "font_family": "JetBrains Mono", "text_transform": "uppercase"},
			]
		)
		set_token(theme, "font-title", "Georgia")
		theme.insert()
		css = theme_css(theme.name, typography=True)
		self.assertIn("--type-title-family: Fraunces, Georgia, serif;", css)
		self.assertIn("--type-title-weight: 600;", css)
		self.assertIn("--type-highlight-transform: uppercase;", css)
		# Title stands in for the classic tokens too, after them so it wins
		self.assertGreater(css.index("--font-title: Fraunces"), css.index("--font-title: Georgia"))
		self.assertIn("--title-size: 46px;", css)

	def test_measures_out_of_range_are_rejected(self):
		for field, value in (
			("font_size", "200px"),
			("font_size", "8px"),
			("letter_spacing", "1em"),
			("line_height", "3"),
			("font_size", "12px; } body { display: none"),
		):
			theme = BuzzThemeFactory.build(
				typography=[{"role": "Body", "font_family": "Inter", field: value}]
			)
			self.assertRaises(frappe.ValidationError, theme.insert)

	def test_measures_in_range_save(self):
		theme = BuzzThemeFactory.create(
			typography=[
				{"role": "Body", "font_size": "1rem", "letter_spacing": "-0.02em", "line_height": "1.65"},
				{"role": "Title", "font_size": "96px", "letter_spacing": "12px", "line_height": "0.95"},
			]
		)
		self.assertIn("--type-body-leading: 1.65;", theme_css(theme.name, typography=True))

	def test_a_role_appears_once(self):
		theme = BuzzThemeFactory.build(typography=[{"role": "Body"}, {"role": "Body"}])
		self.assertRaises(frappe.ValidationError, theme.insert)

	def test_background_must_come_from_the_catalog(self):
		for family, style in (("Ambient", "solid"), ("Minimal", "shader"), ("Neon", "ascii")):
			theme = BuzzThemeFactory.build(background_family=family, background_style=style)
			self.assertRaises(frappe.ValidationError, theme.insert)

	def test_palette_is_a_preset_or_a_hex_colour(self):
		self.assertRaises(frappe.ValidationError, BuzzThemeFactory.build(palette="url(x)").insert)
		self.assertEqual(BuzzThemeFactory.create(palette="#F59E0B").palette, "#F59E0B")

	def test_design_carries_background_palette_and_only_the_fonts_it_uses(self):
		theme = BuzzThemeFactory.create(
			background_family="Ambient",
			background_style="ascii",
			palette="amber",
			typography=[
				{"role": "Title", "font_family": "Playfair Display"},
				{"role": "Display", "font_family": "League Gothic"},
				{"role": "Body", "font_family": "Georgia"},
			],
		)
		design = theme_design(theme.name)
		self.assertEqual(
			(design["family"], design["style"], design["palette"]), ("ambient", "ascii", "amber")
		)
		self.assertEqual(
			design["fonts_url"],
			"https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400..800;1,400..800&display=swap",
		)

	def test_design_without_typography_loads_no_fonts(self):
		design = theme_design(BuzzThemeFactory.create().name)
		self.assertEqual(design, {"family": "minimal", "style": "solid", "palette": None, "fonts_url": None})

	def test_background_written_past_validation_falls_back_to_plain(self):
		theme = BuzzThemeFactory.create(background_family="Ambient", background_style="ascii")
		frappe.db.set_value("Buzz Theme", theme.name, "background_style", "<script>")
		theme_design.clear_cache()
		self.assertEqual(theme_design(theme.name)["style"], "solid")

	def test_saving_a_theme_refreshes_its_design(self):
		theme = BuzzThemeFactory.create()
		self.assertEqual(theme_design(theme.name)["family"], "minimal")
		theme.update({"background_family": "Ambient", "background_style": "ascii"})
		theme.save()
		self.assertEqual(theme_design(theme.name)["style"], "ascii")

	def test_allowlist_matches_the_drawn_catalog(self):
		catalog = Path(frappe.get_app_path("buzz", "public", "js", "backgrounds", "catalog.ts")).read_text()
		drawn = re.findall(r'\{ id: "([a-z-]+)", name: "[^"]+", scene', catalog)
		self.assertEqual(drawn, [style for styles in STYLES_BY_FAMILY.values() for style in styles])
		self.assertEqual(len(drawn), 2)

	def test_every_google_font_is_an_allowed_font(self):
		self.assertLessEqual(set(GOOGLE_FONT_FAMILIES), set(FONT_STACKS))


def token_row(theme, token: str):
	return next(row for row in theme.tokens if row.token == token)


def set_token(theme, token: str, value: str, token_type: str | None = None):
	row = token_row(theme, token)
	row.value = value
	row.type = token_type or row.type
