#!/usr/bin/env bash
# PostToolUse hook: format an edited Python file with CI's ruff, so formatting never fails CI.
file=$(python3 -c 'import json, sys; print(json.load(sys.stdin).get("tool_input", {}).get("file_path", ""))')
case "$file" in
	*.py) ;;
	*) exit 0 ;;
esac
cd "$CLAUDE_PROJECT_DIR" || exit 0
uvx -q ruff@0.8.1 check --select I --fix -q "$file" >/dev/null 2>&1
uvx -q ruff@0.8.1 format -q "$file" >/dev/null 2>&1
exit 0
