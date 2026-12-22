#!/usr/bin/env python3
"""Warns when an e2e spec still looks for UI text that a change removed.

Reads the diff of dashboard/src and buzz/public/js, collects user-facing strings (translated
strings, toast messages, labels, titles) on removed lines that do not come back on added lines,
and greps e2e/ for them as quoted strings. A string still present in the source is not stale.
Specs the same diff edits are skipped. Always exits 0: it only warns.

usage: stale-spec-guard.py [<base> <head> | <base>...<head>]
Without arguments the range is the pushed commits under pre-commit, HEAD^1..HEAD in CI, and
otherwise the commits ahead of the branch's upstream (or upstream/develop).
"""

import os
import re
import subprocess
import sys

SOURCES = ["dashboard/src", "buzz/public/js"]
MIN_LENGTH = 4
PATTERNS = [
	re.compile(r"""\b__\(\s*(["'`])(.+?)\1"""),
	re.compile(r"""\btoast\.\w+\([^"'`]*(["'`])(.+?)\1"""),
	re.compile(r"""(?:label|title)\s*[=:]\s*["']{1,2}([^"'`]+)["']""", re.I),
]


def git(*args):
	# nosemgrep: frappe-subprocess-exec -- runs git with a list of arguments, no shell
	return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def strings_in(line):
	found = set()
	for pattern in PATTERNS:
		for match in pattern.finditer(line):
			text = match.group(match.lastindex).strip()
			if len(text) >= MIN_LENGTH and "${" not in text and "{{" not in text:
				found.add(text)
	return found


def removed_strings(diff):
	"""Maps each string removed in the diff, and not added back, to the file it left."""
	removed, added, path = {}, set(), ""
	for line in diff.splitlines():
		if line.startswith("diff --git "):
			path = line.rsplit(" b/", 1)[1]
		elif line.startswith(("+++ ", "--- ")):
			continue
		elif line.startswith("-"):
			for text in strings_in(line[1:]):
				removed.setdefault(text, path)
		elif line.startswith("+"):
			added |= strings_in(line[1:])
	return {text: path for text, path in removed.items() if text not in added}


def still_in_source(text, head):
	"""True when the string survives elsewhere in the source, so the UI still shows it."""
	# nosemgrep: frappe-subprocess-exec -- runs git with a list of arguments, no shell
	found = subprocess.run(["git", "grep", "-qF", "--", text, head, "--", *SOURCES])
	return found.returncode == 0


def spec_files(edited):
	for root, _, names in os.walk("e2e"):
		if "node_modules" in root:
			continue
		for name in names:
			path = os.path.join(root, name)
			if name.endswith((".ts", ".js")) and path not in edited:
				yield path


def warn(path, number, text, source):
	if os.environ.get("GITHUB_ACTIONS") == "true":
		print(f'::warning file={path},line={number}::Spec still uses "{text}", removed from {source}')
	else:
		print(f'{path}:{number}: spec still uses "{text}", removed from {source}')


def default_range():
	base, head = os.environ.get("PRE_COMMIT_FROM_REF"), os.environ.get("PRE_COMMIT_TO_REF")
	if base and head and set(base) != {"0"}:
		return [f"{base}...{head}"]
	if os.environ.get("GITHUB_ACTIONS") == "true":
		return ["HEAD^1", "HEAD"]
	has_upstream = (
		# nosemgrep: frappe-subprocess-exec -- runs git with a list of arguments, no shell
		subprocess.run(["git", "rev-parse", "--verify", "-q", "@{upstream}"], capture_output=True).returncode
		== 0
	)
	return ["@{upstream}...HEAD" if has_upstream else "upstream/develop...HEAD"]


def main():
	rng = sys.argv[1:] or default_range()
	try:
		diff = git("diff", "-U0", "--no-color", *rng, "--", *SOURCES)
	except subprocess.CalledProcessError as error:
		# An unknown range (say, a remote commit not fetched) must not block the push.
		print(f"stale-spec-guard: skipped, {error.stderr.strip()}")
		return
	head = rng[-1].split("...")[-1]
	removed = {text: path for text, path in removed_strings(diff).items() if not still_in_source(text, head)}
	if not removed:
		return
	edited = set(git("diff", "--name-only", *rng, "--", "e2e").split())
	for path in spec_files(edited):
		# Paths come from walking e2e/ in the checkout, never from user input.
		with open(path, encoding="utf-8", errors="replace") as handle:  # nosemgrep
			for number, line in enumerate(handle, 1):
				for text, source in removed.items():
					if any(f"{q}{text}{q}" in line for q in "\"'`"):
						warn(path, number, text, source)


if __name__ == "__main__":
	main()
