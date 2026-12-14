from collections.abc import Callable
from dataclasses import dataclass

import frappe
from frappe.query_builder import Criterion
from frappe.query_builder.functions import Count


@dataclass(frozen=True)
class PageResult:
	"""Paginated query result with total, filtered match count, and next-page flag."""

	rows: list[frappe._dict]
	total: int
	matched: int
	has_next_page: bool


def clamp_page(start: int, limit: int, order: str = "desc", *, max_limit: int = 100) -> tuple[int, int, str]:
	"""Clamp pagination offset/limit and normalize sort direction."""
	max_limit = int(max_limit)
	if max_limit < 1:
		raise ValueError("max_limit must be at least 1")
	normalized_start = max(0, int(start))
	normalized_limit = max(1, min(int(limit), max_limit))
	direction = "asc" if str(order).lower() == "asc" else "desc"
	return normalized_start, normalized_limit, direction


def matched_count(
	is_filtered: bool,
	total: int,
	start: int,
	limit: int,
	row_count: int,
	count_fn: Callable[[], int],
) -> int:
	"""Return matching row count, avoiding count_fn when unfiltered or on a short first page."""
	if not is_filtered:
		return total
	if start == 0 and row_count < limit:
		return row_count
	return count_fn()


def paginate_query(
	doctype: str,
	*,
	fields: list[str],
	base_filters: list,
	extra_filters: list | None = None,
	extra_criteria: list | None = None,
	order: str = "desc",
	start: int = 0,
	limit: int = 20,
	table=None,
	known_total: int | None = None,
	order_field: str = "creation",
	ignore_permissions: bool = True,
) -> PageResult:
	"""Fetch one page of rows plus exact total/matched counts using minimal SQL queries."""
	start, limit, direction = clamp_page(start, limit, order)
	if known_total == 0:
		return PageResult(rows=[], total=0, matched=0, has_next_page=False)

	is_filtered = bool(extra_filters or extra_criteria)
	query_filters = [*base_filters, *(extra_filters or ())]
	query = frappe.qb.get_query(
		doctype,
		fields=fields,
		filters=query_filters,
		order_by=f"{order_field} {direction}, name {direction}",
		limit=limit,
		offset=start,
		ignore_permissions=ignore_permissions,
	)
	if extra_criteria:
		query = query.where(Criterion.all(extra_criteria))
	rows = query.run(as_dict=True)

	if known_total is not None:
		total = known_total
	elif not is_filtered and start == 0 and len(rows) < limit:
		total = len(rows)
	else:
		total = frappe.db.count(doctype, base_filters)

	def _count_filtered() -> int:
		qb_table = table if table is not None else frappe.qb.DocType(doctype)
		count_query = frappe.qb.get_query(
			doctype,
			fields=[Count(qb_table.name)],
			filters=query_filters,
			ignore_permissions=ignore_permissions,
		)
		if extra_criteria:
			count_query = count_query.where(Criterion.all(extra_criteria))
		count_rows = count_query.run()
		return count_rows[0][0] if count_rows else 0

	matched = matched_count(is_filtered, total, start, limit, len(rows), _count_filtered)
	return PageResult(
		rows=rows,
		total=total,
		matched=matched,
		has_next_page=start + len(rows) < matched,
	)
