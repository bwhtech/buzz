#!/usr/bin/env bash
# PostToolUse hook: format an edited file with CI's formatter (ruff, or oxfmt for the dashboard),
# so formatting never fails CI.
file=$(python3 -c 'import json, sys; print(json.load(sys.stdin).get("tool_input", {}).get("file_path", ""))')
cd "$CLAUDE_PROJECT_DIR" || exit 0
case "$file" in
	*.py) ;;
	*.ts | *.js | *.vue)
		[ -x dashboard/node_modules/.bin/oxfmt ] && dashboard/node_modules/.bin/oxfmt "$file" >/dev/null 2>&1
		exit 0
		;;
	*) exit 0 ;;
esac
uvx -q ruff@0.8.1 check --select I --fix -q "$file" >/dev/null 2>&1
uvx -q ruff@0.8.1 format -q "$file" >/dev/null 2>&1
exit 0
