#!/usr/bin/env python3
"""Trace SQL queries, phase timings, and EXPLAIN plans for the 6 hot Buzz API endpoints.

Run with bench Python:
    BENCH="$HOME/pilot/benches/dev-buzz"
    "$BENCH/env/bin/python" perf/trace_endpoints.py --site dev-buzz.localhost --bench "$BENCH"
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from collections import Counter
from pathlib import Path

import frappe


def normalize_sql(sql: str) -> str:
	s = " ".join(sql.split())
	s = re.sub(r"'[^']*'", "'?'", s)
	s = re.sub(r"\b\d+\b", "?", s)
	s = re.sub(r"IN\s*\([^)]+\)", "IN (?)", s, flags=re.IGNORECASE)
	return s[:220]


def trace_call(label: str, user: str, fn, kwargs: dict, runs: int = 5) -> dict:
	# Standalone CLI tracer switches user per endpoint trace
	frappe.set_user(user)  # nosemgrep
	frappe.local.form_dict = frappe._dict(kwargs)
	# Warm up once so Frappe metadata/code caches reflect steady-state production requests.
	fn(**kwargs)

	queries: list[tuple[str, object, float]] = []
	orig_sql = frappe.db.sql

	def timed_sql(query, values=None, *args, **kw):
		t0 = time.perf_counter()
		res = orig_sql(query, values, *args, **kw)
		dt = (time.perf_counter() - t0) * 1000.0
		q_str = query if isinstance(query, str) else str(query)
		if len(queries) < 5000 and not q_str.strip().upper().startswith("EXPLAIN"):
			queries.append((q_str, values, dt))
		return res

	frappe.db.sql = timed_sql
	total_ms_samples = []
	sql_ms_samples = []
	q_count_samples = []
	try:
		for _ in range(runs):
			queries.clear()
			t0 = time.perf_counter()
			fn(**kwargs)
			total_ms = (time.perf_counter() - t0) * 1000.0
			sql_ms = sum(dt for _, _, dt in queries)
			total_ms_samples.append(total_ms)
			sql_ms_samples.append(sql_ms)
			q_count_samples.append(len(queries))
		# Keep the last run's detailed query list.
		last_queries = list(queries)
	finally:
		frappe.db.sql = orig_sql

	avg_total = sum(total_ms_samples) / len(total_ms_samples)
	avg_sql = sum(sql_ms_samples) / len(sql_ms_samples)
	avg_py = avg_total - avg_sql
	q_count = q_count_samples[-1]

	templates = Counter(normalize_sql(q) for q, _, _ in last_queries)
	top_dups = [(cnt, tpl) for tpl, cnt in templates.most_common(5) if cnt > 1]
	slowest = sorted(last_queries, key=lambda x: -x[2])[:5]

	explains = []
	for q_str, values, dt in slowest[:3]:
		if q_str.strip().upper().startswith("SELECT"):
			try:
				rows = orig_sql(f"EXPLAIN {q_str}", values, as_dict=True)
				explains.append(
					{
						"ms": round(dt, 2),
						"sql": " ".join(q_str.split())[:180],
						"plan": [
							{
								"table": r.get("table"),
								"type": r.get("type"),
								"key": r.get("key"),
								"rows": r.get("rows"),
								"extra": r.get("Extra"),
							}
							for r in rows
						],
					}
				)
			except Exception:
				pass

	return {
		"label": label,
		"user": user,
		"total_ms": round(avg_total, 2),
		"sql_ms": round(avg_sql, 2),
		"python_ms": round(avg_py, 2),
		"query_count": q_count,
		"duplicate_templates": top_dups,
		"slowest_queries": [(round(dt, 2), " ".join(q.split())[:180]) for q, _, dt in slowest],
		"explains": explains,
	}


def main():
	parser = argparse.ArgumentParser()
	parser.add_argument("--site", required=True)
	parser.add_argument("--bench", required=True)
	parser.add_argument("--manifest", default=str(Path(__file__).resolve().parent / "manifest.json"))
	parser.add_argument("--output", default="")
	args = parser.parse_args()

	manifest = json.loads(Path(args.manifest).read_text())
	output_path = Path(args.output).resolve() if args.output else None
	os.chdir(Path(args.bench) / "sites")
	frappe.init(site=args.site)
	frappe.connect()
	frappe.local.request = None

	try:
		from buzz.api import booking, discovery, events, transactions

		f0 = manifest["flagship_events"][0]
		org_user = manifest["organizer"]["user"]
		route0 = manifest["public_event_routes"][0]
		route1 = manifest["public_event_routes"][1]

		specs = [
			("booking_data (guest)", "Guest", booking.get_event_booking_data, {"event_route": route0}),
			("booking_data (org)", org_user, booking.get_event_booking_data, {"event_route": route1}),
			("discovery_search (all,20)", "Guest", discovery.search_events, {"limit": 20, "offset": 0}),
			(
				"discovery_search (city)",
				"Guest",
				discovery.search_events,
				{"city": manifest["cities"][0], "limit": 15, "offset": 0},
			),
			("discovery_event (rich)", "Guest", discovery.get_event, {"route": route0}),
			("my_events (org,all)", org_user, events.get_my_events, {}),
			(
				"event_guests (flagship)",
				org_user,
				events.get_event_guests,
				{"event": f0["id"], "start": 0, "limit": 20},
			),
			(
				"event_guests (checked_in)",
				org_user,
				events.get_event_guests,
				{"event": f0["id"], "start": 0, "limit": 20, "filters": '[["checked_in","in",["1"]]]'},
			),
			(
				"event_transactions (flagship)",
				org_user,
				transactions.get_event_transactions,
				{"event": f0["id"], "start": 0, "limit": 20},
			),
			(
				"event_transactions (paid)",
				org_user,
				transactions.get_event_transactions,
				{"event": f0["id"], "start": 0, "limit": 20, "status": "paid"},
			),
		]

		results = []
		for label, user, fn, kwargs in specs:
			r = trace_call(label, user, fn, kwargs)
			results.append(r)
			print(
				f"\n=== {r['label']} ===  total={r['total_ms']}ms  sql={r['sql_ms']}ms  "
				f"python={r['python_ms']}ms  queries={r['query_count']}"
			)
			if r["duplicate_templates"]:
				print("  Duplicate SQL templates:")
				for cnt, tpl in r["duplicate_templates"]:
					print(f"    x{cnt}: {tpl}")
			print("  Slowest queries:")
			for dt, sql in r["slowest_queries"][:4]:
				print(f"    {dt:>6.2f}ms  {sql}")
			for ex in r["explains"]:
				if any(p["type"] == "ALL" or int(str(p["rows"] or 0).split()[0]) > 100 for p in ex["plan"]):
					print(f"  EXPLAIN ({ex['ms']}ms): {ex['plan']}")

		if output_path:
			output_path.parent.mkdir(parents=True, exist_ok=True)
			output_path.write_text(json.dumps(results, indent=2) + "\n")
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main()
