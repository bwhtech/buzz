import ast
import re
from datetime import date
from pathlib import Path

import frappe
from frappe.tests import UnitTestCase

from buzz.tests import factories

APP_PATH = Path(frappe.get_app_path("buzz"))
DATE_LITERAL = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
# Dates this far out read as "never" and are fine to hard-code.
FAR_FUTURE_YEAR = 2090


def test_files() -> list[Path]:
	return sorted(APP_PATH.rglob("test_*.py"))


def expiring_date(value: str) -> bool:
	match = DATE_LITERAL.match(value)
	if not match:
		return False
	year, month, day = (int(part) for part in match.groups())
	try:
		parsed = date(year, month, day)
	except ValueError:
		return False  # Not a real date, e.g. a deliberately invalid input in a validation test.
	return date.today() <= parsed and year < FAR_FUTURE_YEAR


class TestTestConventions(UnitTestCase):
	def test_no_test_hard_codes_a_date_that_will_pass(self):
		found = [
			f"{path.relative_to(APP_PATH)}:{node.lineno} {node.value}"
			for path in test_files()
			for node in ast.walk(ast.parse(path.read_text()))
			if isinstance(node, ast.Constant) and isinstance(node.value, str) and expiring_date(node.value)
		]
		self.assertEqual(found, [], "Use add_days(today(), n); these dates turn into the past")

	def test_every_factory_is_exported(self):
		defined = {
			node.name
			for path in (APP_PATH / "tests" / "factories").glob("*_factory.py")
			for node in ast.parse(path.read_text()).body
			if isinstance(node, ast.ClassDef) and node.name.endswith("Factory")
		}
		self.assertEqual(defined - set(factories.__all__), set(), "Add these to factories.__all__")
