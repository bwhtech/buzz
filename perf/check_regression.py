#!/usr/bin/env python3
"""Compare k6 head summary against two baseline runs and fail if p99 regresses beyond noise floor."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def load_summary(path: str) -> dict:
	return json.loads(Path(path).read_text())


def main() -> int:
	parser = argparse.ArgumentParser()
	parser.add_argument("--base-run1", required=True)
	parser.add_argument("--base-run2", required=True)
	parser.add_argument("--head", required=True)
	parser.add_argument("--min-pct", type=float, default=5.0, help="Minimum percent buffer above baseline")
	args = parser.parse_args()

	r1 = load_summary(args.base_run1)
	r2 = load_summary(args.base_run2)
	head = load_summary(args.head)

	targets = [*sorted(head["endpoints"].keys()), "combined"]
	failures: list[str] = []

	print(
		f"{'Endpoint':<22} {'Base1 p99':>10} {'Base2 p99':>10} {'Noise':>8} "
		f"{'Limit':>10} {'Head p99':>10} {'Delta':>9} {'Status':>8}"
	)
	print("-" * 96)

	for name in targets:
		s1 = r1["combined"] if name == "combined" else r1["endpoints"][name]
		s2 = r2["combined"] if name == "combined" else r2["endpoints"][name]
		sh = head["combined"] if name == "combined" else head["endpoints"][name]

		b1, b2, hp = float(s1["p99"]), float(s2["p99"]), float(sh["p99"])
		base_worst = max(b1, b2)
		base_avg = (b1 + b2) / 2.0
		noise = abs(b1 - b2)
		limit = max(base_worst + noise, base_avg * (1.0 + args.min_pct / 100.0))
		delta_pct = ((hp - base_avg) / base_avg * 100.0) if base_avg > 0 else 0.0

		status = "OK"
		if sh["error_rate"] > 0:
			status = "ERR"
			failures.append(f"{name}: error_rate={sh['error_rate']} (> 0)")
		elif hp > limit:
			status = "REGRESS"
			failures.append(
				f"{name}: head p99 {hp:.1f}ms > allowed limit {limit:.1f}ms "
				f"(base={b1:.1f}/{b2:.1f}ms, noise={noise:.1f}ms)"
			)

		print(
			f"{name:<22} {b1:>10.1f} {b2:>10.1f} {noise:>8.1f} "
			f"{limit:>10.1f} {hp:>10.1f} {delta_pct:>+8.1f}% {status:>8}"
		)

	if failures:
		print("\nPERFORMANCE REGRESSION CHECK FAILED:", file=sys.stderr)
		for f in failures:
			print(f"  - {f}", file=sys.stderr)
		return 1

	print("\nPERFORMANCE REGRESSION CHECK PASSED")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
