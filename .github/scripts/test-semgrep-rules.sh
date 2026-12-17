#!/usr/bin/env bash
# Runs each custom rule file in .semgrep/ against its fixture (same name, other extension).
# usage: test-semgrep-rules.sh [semgrep command]   e.g. "uvx --python 3.12 semgrep"
set -euo pipefail
SEMGREP=${1:-semgrep}
for rules in .semgrep/*.yml; do
	fixture=$(find .semgrep -maxdepth 1 -name "$(basename "${rules%.yml}").*" ! -name '*.yml')
	[ -n "$fixture" ] || { echo "No fixture for $rules"; exit 1; }
	$SEMGREP --test --metrics=off --config "$rules" "$fixture"
done
