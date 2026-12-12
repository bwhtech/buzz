#!/usr/bin/env python3
"""PreToolUse hook for Agent: every subagent names a model, and fable needs the user's yes."""

import json
import sys

POLICY = """Set `model` on this subagent by its class:
- read-only sweep (file search, log or test-output reading, summaries): haiku
- scoped task (bug fix to a spec, investigation, review, drafting): sonnet
- complex task (multi-file features, debugging, migrations, perf work), or unsure: opus
- frontier task (major refactors, architecture, leading many subagents): fable, only with the user's yes
Keep edits and judgment calls on the main session. Fan out parallel sonnet workers only for large,
independent work. Before moving a subagent up a class, give it a way to verify its own work."""


def decide(tool_input: dict) -> tuple[str, str] | None:
	if tool_input.get("subagent_type") == "fork":
		return None  # A fork always runs on the session's model.
	model = (tool_input.get("model") or "").strip().lower()
	if not model:
		return "deny", POLICY
	if model == "fable":
		return "ask", "A fable subagent needs the user's permission every time. Decline falls back to opus."
	return None


def main() -> None:
	payload = json.load(sys.stdin)
	decision = decide(payload.get("tool_input") or {})
	if decision:
		verdict, reason = decision
		output = {"permissionDecision": verdict, "permissionDecisionReason": reason}
		print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", **output}}))


if __name__ == "__main__":
	main()
