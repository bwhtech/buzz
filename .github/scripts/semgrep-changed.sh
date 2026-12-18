#!/usr/bin/env bash
# Runs the Buzz and Frappe Semgrep rules on the given Python files (pre-push hook).
# The Frappe rules are cloned once into a cache dir and reused.
# usage: semgrep-changed.sh file.py...
set -euo pipefail
[ "$#" -gt 0 ] || exit 0

rules="${XDG_CACHE_HOME:-$HOME/.cache}/buzz/frappe-semgrep-rules"
if [ ! -d "$rules/rules" ]; then
	mkdir -p "$(dirname "$rules")"
	git clone --quiet --depth 1 https://github.com/frappe/semgrep-rules.git "$rules"
fi

exec semgrep scan --error --metrics=off --quiet \
	--config .semgrep --config "$rules/rules" "$@"
