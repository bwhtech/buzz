#!/usr/bin/env python3
"""Contract lock for Buzz read-only API endpoints.

Snapshots HTTP status, key headers, and JSON body across diverse paths for:
  - Primary user (organizer)
  - Second user (viewer)
  - Unauthenticated user (guest)
  - Bad input cases

Usage:
    python3 perf/contract_lock.py --record --snapshot perf/contract_snapshot.json
    python3 perf/contract_lock.py --verify --snapshot perf/contract_snapshot.json
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

KEY_HEADERS = ("content-type", "cache-control", "vary", "x-content-type-options")


def build_cases(manifest: dict[str, Any]) -> list[dict[str, Any]]:
	"""Build deterministic request cases respecting discovery endpoints' 60/min rate limits."""
	routes = manifest["public_event_routes"]
	flagships = manifest["flagship_events"]
	communities = manifest["communities"]
	cities = manifest["cities"]
	topics = manifest["topics"]
	teams = manifest["organizer_teams"]

	f0 = flagships[0]
	f1 = flagships[1] if len(flagships) > 1 else f0
	f2 = flagships[2] if len(flagships) > 2 else f0

	# Rate-limited endpoints: keep total requests (cases * 3 roles) <= 54 per endpoint.
	booking_params = [
		{"event_route": routes[0]},
		{"event_route": routes[1]},
		{"event_route": routes[3]},
		{"event_route": routes[5]},
		{"event_route": routes[7]},
		{"event_route": routes[10]},
		{"event_route": routes[0], "hold_token": "nonexistent-hold-token"},
		{"event_route": "does-not-exist-perf-route"},
		{"event_route": ""},
		{},
	]
	discovery_search_params = [
		{"limit": 10, "offset": 0},
		{"limit": 5, "offset": 10},
		{"city": cities[0], "limit": 10},
		{"city": cities[1], "limit": 10},
		{"topic": topics[0], "limit": 10},
		{"community": communities[0], "limit": 10},
		{"query": "Summit", "limit": 10},
		{"medium": "Online", "limit": 10},
		{"free_only": 1, "limit": 10},
		{"date_from": "2027-06-01", "date_to": "2027-07-31", "limit": 10},
		{"city": "unknown-city-xyz", "limit": 10},
		{"community": "unknown-community-xyz", "limit": 10},
		{"offset": 9999, "limit": 10},
		{"offset": -5, "limit": 100},
		{"date_from": "not-a-date"},
	]
	discovery_event_params = [
		{"route": routes[0]},
		{"route": routes[1]},
		{"route": routes[2]},
		{"route": routes[3]},
		{"route": routes[5]},
		{"route": routes[8]},
		{"route": routes[11]},
		{"route": routes[14]},
		{"route": "does-not-exist-perf-route"},
		{},
	]
	my_events_params = [
		{},
		{"filters": json.dumps({"role": ["hosting"]})},
		{"filters": json.dumps({"role": ["attending"]})},
		{"filters": json.dumps({"medium": ["Online"]})},
		{"filters": json.dumps({"medium": ["In Person"]})},
		{"filters": json.dumps({"team": [teams[0]]})},
		{"filters": json.dumps({"search": "Summit"})},
		{"filters": json.dumps({"include_archived": True})},
		{"filters": json.dumps({"search": "100%_test"})},
		{"filters": "{bad-json"},
	]
	guests_params = [
		{"event": f0["id"], "start": 0, "limit": 20},
		{"event": f0["id"], "start": 20, "limit": 20, "order": "asc"},
		{"event": f1["id"], "start": 0, "limit": 10},
		{"event": f2["id"], "start": 0, "limit": 10, "search": "Attendee01"},
		{"event": f0["id"], "start": 0, "limit": 10, "zone": f0["zones"][0]},
		{"event": f0["id"], "start": 0, "limit": 10, "filters": json.dumps([["checked_in", "=", "1"]])},
		{"event": f0["id"], "start": 0, "limit": 10, "filters": json.dumps([["dietary_pref", "=", "Veg"]])},
		{"event": f0["id"], "start": 0, "limit": 10, "zone": "NO-SUCH-ZONE"},
		{"event": "999999999", "start": 0, "limit": 10},
		{"event": f0["id"], "filters": "{bad-json"},
		{},
	]
	transactions_params = [
		{"event": f0["id"], "start": 0, "limit": 20},
		{"event": f0["id"], "start": 20, "limit": 20, "order": "asc"},
		{"event": f1["id"], "start": 0, "limit": 10, "status": "paid"},
		{"event": f1["id"], "start": 0, "limit": 10, "status": "pending"},
		{"event": f1["id"], "start": 0, "limit": 10, "status": "refunded"},
		{"event": f2["id"], "start": 0, "limit": 10, "search": "Stripe"},
		{"event": f0["id"], "start": 0, "limit": 10, "search": "Org"},
		{"event": f0["id"], "start": 0, "limit": 10, "status": "bogus-status"},
		{"event": "999999999", "start": 0, "limit": 10},
		{"event": f0["id"], "filters": "{bad-json"},
		{},
	]

	endpoint_groups = [
		("booking_data", "/api/v2/method/buzz.api.booking.get_event_booking_data", booking_params),
		("discovery_search", "/api/v2/method/buzz.api.discovery.search_events", discovery_search_params),
		("discovery_event", "/api/v2/method/buzz.api.discovery.get_event", discovery_event_params),
		("my_events", "/api/v2/method/buzz.api.events.get_my_events", my_events_params),
		("event_guests", "/api/v2/method/buzz.api.events.get_event_guests", guests_params),
		(
			"event_transactions",
			"/api/v2/method/buzz.api.transactions.get_event_transactions",
			transactions_params,
		),
	]

	cases: list[dict[str, Any]] = []
	for role in ("organizer", "viewer", "guest"):
		for ep_name, path, params_list in endpoint_groups:
			for idx, params in enumerate(params_list):
				cases.append(
					{
						"id": f"{ep_name}:{role}:{idx:02d}",
						"endpoint": ep_name,
						"role": role,
						"path": path,
						"params": params,
					}
				)
	return cases


def normalize_body(raw_body: str, status: int) -> Any:
	try:
		parsed = json.loads(raw_body)
	except json.JSONDecodeError:
		return raw_body
	if isinstance(parsed, dict) and status >= 400:
		# Strip volatile Python traceback stack strings on error responses while locking
		# error type, exception message, _server_messages, and all structured fields.
		parsed = {k: v for k, v in parsed.items() if k != "exc"}
		if "errors" in parsed and isinstance(parsed["errors"], list):
			cleaned_errors = []
			for err in parsed["errors"]:
				if isinstance(err, dict):
					cleaned_errors.append({k: v for k, v in err.items() if k not in ("exc", "exception")})
				else:
					cleaned_errors.append(err)
			parsed["errors"] = cleaned_errors
	return parsed


def execute_case(
	base_url: str,
	site_host: str,
	manifest: dict[str, Any],
	case: dict[str, Any],
	timeout: float,
) -> tuple[str, dict[str, Any]]:
	qs = urllib.parse.urlencode(case["params"])
	url = f"{base_url}{case['path']}" + (f"?{qs}" if qs else "")
	headers = {"Host": site_host, "Accept": "application/json"}
	role = case["role"]
	if role != "guest":
		headers["Authorization"] = manifest[role]["auth_header"]

	req = urllib.request.Request(url, headers=headers, method="GET")
	try:
		with urllib.request.urlopen(req, timeout=timeout) as resp:
			status = resp.status
			resp_headers = {k.lower(): v for k, v in resp.headers.items() if k.lower() in KEY_HEADERS}
			body = resp.read().decode("utf-8", errors="replace")
	except urllib.error.HTTPError as exc:
		status = exc.code
		resp_headers = {k.lower(): v for k, v in exc.headers.items() if k.lower() in KEY_HEADERS}
		body = exc.read().decode("utf-8", errors="replace")

	return case["id"], {
		"endpoint": case["endpoint"],
		"role": role,
		"path": case["path"],
		"params": case["params"],
		"status": status,
		"headers": dict(sorted(resp_headers.items())),
		"body": normalize_body(body, status),
	}


def first_diff(expected: Any, actual: Any, path: str = "$") -> str | None:
	if type(expected) is not type(actual):
		return (
			f"{path}: type {type(expected).__name__} != {type(actual).__name__} ({expected!r} vs {actual!r})"
		)
	if isinstance(expected, dict):
		ek, ak = set(expected), set(actual)
		if ek != ak:
			missing = sorted(ek - ak)
			extra = sorted(ak - ek)
			return f"{path}: keys mismatch missing={missing} extra={extra}"
		for k in sorted(ek):
			diff = first_diff(expected[k], actual[k], f"{path}.{k}")
			if diff:
				return diff
		return None
	if isinstance(expected, list):
		if len(expected) != len(actual):
			return f"{path}: len {len(expected)} != {len(actual)}"
		for i, (ev, av) in enumerate(zip(expected, actual, strict=True)):
			diff = first_diff(ev, av, f"{path}[{i}]")
			if diff:
				return diff
		return None
	if expected != actual:
		return f"{path}: {expected!r} != {actual!r}"
	return None


def main() -> int:
	parser = argparse.ArgumentParser()
	mode = parser.add_mutually_exclusive_group(required=True)
	mode.add_argument("--record", action="store_true")
	mode.add_argument("--verify", action="store_true")
	parser.add_argument("--base-url", default="http://127.0.0.1:8000")
	parser.add_argument("--site", default="dev-buzz.localhost")
	parser.add_argument("--manifest", default=str(Path(__file__).resolve().parent / "manifest.json"))
	parser.add_argument("--snapshot", default=str(Path(__file__).resolve().parent / "contract_snapshot.json"))
	parser.add_argument("--concurrency", type=int, default=4)
	parser.add_argument("--timeout", type=float, default=30.0)
	args = parser.parse_args()

	manifest = json.loads(Path(args.manifest).read_text())
	snapshot_path = Path(args.snapshot)
	cases = build_cases(manifest)

	if args.record and snapshot_path.exists():
		print(
			f"ERROR: Snapshot {snapshot_path} already exists. Never re-record a contract lock!",
			file=sys.stderr,
		)
		return 2

	results: dict[str, dict[str, Any]] = {}
	with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
		futs = [
			pool.submit(execute_case, args.base_url, args.site, manifest, case, args.timeout)
			for case in cases
		]
		for fut in concurrent.futures.as_completed(futs):
			cid, payload = fut.result()
			results[cid] = payload

	ordered = {cid: results[cid] for cid in sorted(results)}

	if args.record:
		snapshot_path.parent.mkdir(parents=True, exist_ok=True)
		snapshot_path.write_text(json.dumps(ordered, indent=2, sort_keys=True) + "\n")
		status_counts: dict[int, int] = {}
		for entry in ordered.values():
			status_counts[entry["status"]] = status_counts.get(entry["status"], 0) + 1
		print(f"Recorded {len(ordered)} contract cases to {snapshot_path} (statuses={status_counts})")
		return 0

	expected = json.loads(snapshot_path.read_text())
	failures: list[str] = []
	for cid in sorted(set(expected) | set(ordered)):
		if cid not in expected:
			failures.append(f"{cid}: unexpected new case")
			continue
		if cid not in ordered:
			failures.append(f"{cid}: missing case")
			continue
		diff = first_diff(expected[cid], ordered[cid])
		if diff:
			failures.append(f"{cid}: {diff}")

	if failures:
		print(f"CONTRACT LOCK FAILED ({len(failures)}/{len(expected)} mismatches):", file=sys.stderr)
		for line in failures[:20]:
			print(f"  - {line}", file=sys.stderr)
		if len(failures) > 20:
			print(f"  ... and {len(failures) - 20} more", file=sys.stderr)
		return 1

	print(f"CONTRACT LOCK PASSED ({len(expected)}/{len(expected)} exact matches)")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
