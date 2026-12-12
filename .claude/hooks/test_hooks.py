"""Tests for the Claude Code hooks. Run: python3 -m unittest discover -s .claude/hooks"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import check_changes
import subagent_model

REPO = Path(__file__).resolve().parents[2]


class TestSubagentModel(unittest.TestCase):
	def test_subagent_without_a_model_is_denied_with_the_policy(self):
		verdict, reason = subagent_model.decide({"subagent_type": "Explore", "prompt": "find x"})
		self.assertEqual(verdict, "deny")
		self.assertIn("haiku", reason)

	def test_fable_asks_the_user(self):
		verdict, _ = subagent_model.decide({"model": "fable"})
		self.assertEqual(verdict, "ask")

	def test_named_model_and_fork_pass(self):
		self.assertIsNone(subagent_model.decide({"model": "sonnet"}))
		self.assertIsNone(subagent_model.decide({"subagent_type": "fork"}))


@unittest.skipUnless(shutil.which("uvx"), "needs uvx")
class TestCheckChanges(unittest.TestCase):
	def setUp(self):
		self.root = Path(tempfile.mkdtemp())
		shutil.copytree(REPO / ".semgrep", self.root / ".semgrep")
		shutil.copy(REPO / "pyproject.toml", self.root)
		subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
		(self.root / "buzz" / "api").mkdir(parents=True)

	def tearDown(self):
		shutil.rmtree(self.root)

	def write(self, name: str, text: str) -> None:
		(self.root / name).write_text(text)

	def test_clean_change_has_no_findings(self):
		self.write("buzz/api/ok.py", "import frappe\n\n\ndef load(raw):\n\treturn frappe.parse_json(raw)\n")
		self.assertEqual(check_changes.findings(self.root, check_changes.changed_files(self.root)), [])

	def test_semgrep_and_ruff_findings_are_reported(self):
		self.write("buzz/api/bad.py", "import json\n\n\ndef load(raw):\n    return json.loads(raw)\n")
		report = "\n".join(check_changes.findings(self.root, check_changes.changed_files(self.root)))
		self.assertIn("buzz-api-json-loads", report)
		self.assertIn("format --check", report)

	@unittest.skipUnless((REPO / check_changes.OXC_BIN / "oxfmt").exists(), "needs dashboard node_modules")
	def test_unformatted_dashboard_file_is_reported(self):
		shutil.copy(REPO / ".oxfmtrc.json", self.root)
		(self.root / "dashboard" / "node_modules").mkdir(parents=True)
		(self.root / check_changes.OXC_BIN).symlink_to(REPO / check_changes.OXC_BIN)
		self.write("dashboard/x.ts", "export const a = {b:1}\n")
		report = "\n".join(check_changes.findings(self.root, ["dashboard/x.ts"]))
		self.assertIn("oxfmt", report)


if __name__ == "__main__":
	unittest.main()
