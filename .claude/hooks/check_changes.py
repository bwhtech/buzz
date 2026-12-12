#!/usr/bin/env python3
"""Stop hook: run CI's ruff and semgrep on the files this branch changed, and block the stop on failure.

Changed files are the uncommitted and untracked ones, plus commits since the merge base with
origin/develop. Exit 2 sends the findings back to Claude; a second stop in a row is let through, so an
unfixable finding cannot trap the session.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

RUFF = ["uvx", "-q", "ruff@0.8.1"]
OXC_BIN = Path("dashboard/node_modules/.bin")
SEMGREP = ["uvx", "-q", "--python", "3.12", "semgrep", "scan", "--error", "--metrics=off", "-q"]


def git(root: Path, *args: str) -> list[str]:
	result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
	return result.stdout.split() if result.returncode == 0 else []


def changed_files(root: Path) -> list[str]:
	base = git(root, "merge-base", "HEAD", "origin/develop") or ["HEAD"]
	names = git(root, "diff", "--name-only", base[0])
	names += git(root, "ls-files", "--others", "--exclude-standard")
	return sorted({name for name in names if (root / name).is_file()})


def run(root: Path, command: list[str]) -> str:
	result = subprocess.run(command, cwd=root, capture_output=True, text=True)
	return "" if result.returncode == 0 else f"$ {' '.join(command)}\n{result.stdout}{result.stderr}"


def semgrep_command(root: Path, files: list[str]) -> list[str]:
	configs = ["--config", ".semgrep"]
	if (root / "frappe-semgrep-rules" / "rules").is_dir():
		configs += ["--config", "frappe-semgrep-rules/rules"]
	return [*SEMGREP, *configs, *files]


def oxc_findings(root: Path, files: list[str]) -> list[str]:
	"""oxlint and oxfmt need the dashboard's node_modules; without them CI is the check."""
	bin_dir = root / OXC_BIN
	if not files or not (bin_dir / "oxfmt").exists():
		return []
	return [
		run(root, [str(bin_dir / "oxlint"), *files]),
		run(root, [str(bin_dir / "oxfmt"), "--check", *files]),
	]


def findings(root: Path, files: list[str]) -> list[str]:
	python = [name for name in files if name.endswith(".py") and not name.startswith(".semgrep/")]
	reports = []
	if python:
		reports.append(run(root, [*RUFF, "check", *python]))
		reports.append(run(root, [*RUFF, "format", "--check", *python]))
	reports += oxc_findings(root, [name for name in files if name.endswith((".ts", ".js", ".vue"))])
	scannable = [name for name in files if not name.startswith(".semgrep/")]
	if scannable:
		reports.append(run(root, semgrep_command(root, scannable)))
	return [report for report in reports if report]


def main() -> None:
	payload = json.load(sys.stdin)
	if payload.get("stop_hook_active") or not shutil.which("uvx"):
		return
	root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ".")
	reports = findings(root, changed_files(root))
	if reports:
		print("Fix these before you finish (CI runs the same checks):\n", file=sys.stderr)
		print("\n".join(reports), file=sys.stderr)
		sys.exit(2)


if __name__ == "__main__":
	main()
