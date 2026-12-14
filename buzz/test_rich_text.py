from frappe.tests import UnitTestCase

from buzz.rich_text import breakable_spaces


class TestBreakableSpaces(UnitTestCase):
	def test_pasted_paragraph_can_wrap(self):
		html = "<p>Discover&nbsp;how&#160;the\u00a0Frappe&#xa0;Partner</p>"
		self.assertEqual(breakable_spaces(html), "<p>Discover how the Frappe Partner</p>")

	def test_empty_content(self):
		self.assertEqual(breakable_spaces(None), "")
