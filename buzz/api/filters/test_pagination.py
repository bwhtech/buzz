import frappe
from frappe.tests import IntegrationTestCase

from buzz.api.filters.pagination import clamp_page, matched_count, paginate_query
from buzz.tests.factories import BuzzEventFactory, TalkProposalFactory


class TestPaginationHelpers(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.event = str(BuzzEventFactory.create().name)
		cls.proposals = [
			TalkProposalFactory.create(event=cls.event, title=f"Proposal {i:02d}") for i in range(5)
		]

	def test_clamp_page_normalizes_start_limit_and_order(self):
		self.assertEqual(clamp_page(-10, 0, "ASC"), (0, 1, "asc"))
		self.assertEqual(clamp_page(5, 500, "desc; drop table"), (5, 100, "desc"))
		self.assertEqual(clamp_page(2, 20, "asc", max_limit=50), (2, 20, "asc"))

	def test_clamp_page_refuses_a_max_limit_below_one(self):
		for max_limit in (0, -5):
			with self.subTest(max_limit=max_limit), self.assertRaises(ValueError):
				clamp_page(0, 10, "asc", max_limit=max_limit)

	def test_matched_count_skips_callback_when_unfiltered_or_short_first_page(self):
		calls = 0

		def count_fn():
			nonlocal calls
			calls += 1
			return 99

		self.assertEqual(matched_count(False, 12, 0, 20, 12, count_fn), 12)
		self.assertEqual(matched_count(True, 12, 0, 20, 4, count_fn), 4)
		self.assertEqual(calls, 0)
		self.assertEqual(matched_count(True, 12, 0, 4, 4, count_fn), 99)
		self.assertEqual(matched_count(True, 12, 4, 20, 2, count_fn), 99)
		self.assertEqual(calls, 2)

	def test_paginate_query_short_circuits_zero_known_total_with_zero_queries(self):
		with self.assertQueryCount(0):
			page = paginate_query(
				"Talk Proposal",
				fields=["name", "title"],
				base_filters=[["event", "=", self.event]],
				known_total=0,
			)
		self.assertEqual((page.rows, page.total, page.matched, page.has_next_page), ([], 0, 0, False))

	def test_paginate_query_unfiltered_short_first_page_uses_single_query(self):
		# Warm DocType metadata once before asserting query count
		frappe.get_meta("Talk Proposal")
		with self.assertQueryCount(1):
			page = paginate_query(
				"Talk Proposal",
				fields=["name", "title"],
				base_filters=[["event", "=", self.event]],
				start=0,
				limit=20,
			)
		self.assertEqual((len(page.rows), page.total, page.matched, page.has_next_page), (5, 5, 5, False))

	def test_paginate_query_filtered_short_first_page_skips_filtered_count(self):
		frappe.get_meta("Talk Proposal")
		proposal = frappe.qb.DocType("Talk Proposal")
		with self.assertQueryCount(2):
			page = paginate_query(
				"Talk Proposal",
				fields=["name", "title"],
				base_filters=[["event", "=", self.event]],
				extra_criteria=[proposal.title.like("%02%")],
				start=0,
				limit=20,
				table=proposal,
			)
		self.assertEqual((len(page.rows), page.total, page.matched, page.has_next_page), (1, 5, 1, False))

	def test_paginate_query_full_filtered_page_runs_count_and_sets_has_next_page(self):
		frappe.get_meta("Talk Proposal")
		proposal = frappe.qb.DocType("Talk Proposal")
		with self.assertQueryCount(3):
			page = paginate_query(
				"Talk Proposal",
				fields=["name", "title"],
				base_filters=[["event", "=", self.event]],
				extra_criteria=[proposal.title.like("%Proposal%")],
				start=0,
				limit=3,
				table=proposal,
			)
		self.assertEqual((len(page.rows), page.total, page.matched, page.has_next_page), (3, 5, 5, True))

		last = paginate_query(
			"Talk Proposal",
			fields=["name", "title"],
			base_filters=[["event", "=", self.event]],
			extra_criteria=[proposal.title.like("%Proposal%")],
			start=3,
			limit=3,
			table=proposal,
		)
		self.assertEqual((len(last.rows), last.total, last.matched, last.has_next_page), (2, 5, 5, False))

	def test_paginate_query_extra_filters_alone_count_total_and_matched(self):
		frappe.get_meta("Talk Proposal")
		with self.assertQueryCount(2):
			page = paginate_query(
				"Talk Proposal",
				fields=["name", "title"],
				base_filters=[["event", "=", self.event]],
				extra_filters=[["title", "like", "%02%"]],
			)
		self.assertEqual((len(page.rows), page.total, page.matched, page.has_next_page), (1, 5, 1, False))
