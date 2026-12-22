Buzz is a Frappe app for events: Python backend in `buzz/`, Vue 3 + frappe-ui dashboard in
`dashboard/`. Site `buzz.localhost:8000` (Administrator/admin).

The dashboard has no unit tests: frontend behaviour is tested by the Playwright specs in
`e2e/tests/`, which run against a real bench. A new spec must score 8 or more out of 10 on the
rubric in `e2e/BENCHMARK.md`.

Before finishing, make these pass:

```bash
bench --site buzz.localhost run-tests --module <dotted.test_module>
semgrep scan --config .semgrep --config frappe-semgrep-rules/rules
uvx ruff@0.8.1 format buzz && uvx ruff@0.8.1 check buzz
```

If you changed anything under `dashboard/`, also make these pass (CI runs them):

```bash
dashboard/node_modules/.bin/oxfmt --check && dashboard/node_modules/.bin/oxlint
cd dashboard && bun run typecheck && bun run test && node --test 'src/**/*.test.ts'
```

Run the checks again after your last edit. A result from before an edit does not count.

Commits and PR titles use conventional commits.

## Fixing a bug

1. State the general rule that the bug breaks, not only the reported case. Look for other
   places that break the same rule.
2. Write a test that fails for the reported reason. Run it and confirm the failure
   message matches the bug, not a setup error.
3. Fix the bug in the layer that owns the behavior (doctype controller, API, dashboard
   component). Do not patch a symptom downstream.
4. Do not change scope: no unrelated refactors, renames or formatting.
5. Run the checks above. Then run the `reviewer` subagent (see below).

## Review before you finish

For a change to code (not a typo or a docs-only edit), run the `reviewer` subagent
after the checks pass. Give it the task text and the base ref. It did not write the
change, so it finds problems you are too close to see. Fix its `blocking` findings and
the `minor` ones that a maintainer would ask for, then run the checks again.

## Your final report

* For each claim that something works or passes, name the command that showed it.
* List what you did not verify, and why.
* Do not say "should work" or "tested" without a command behind it.

## Subagents

Keep edits and judgment calls on the main session. Hand subagents work that is
verbose to read and cheap to check, so the main context stays lean.

Classify each subagent before spawning it, and set `model` to match:

| Class | Examples | `model` |
|---|---|---|
| Read-only sweep | file search, log and test-output reading, summaries | `haiku` |
| Scoped task | bug fix to a spec, investigation, review, drafting | `sonnet` |
| Complex task | multi-file features, debugging, migrations, perf work | `opus` |
| Frontier task | major refactors, architecture, leading many subagents | `fable` — ask first |

* Never choose `fable` on your own. Ask the user for permission first, every time,
  and fall back to `opus` if they decline.
* Unsure of the class → `opus`.
* A clear spec alone does not make a task scoped; migrations and performance work stay
  `opus`.
* Before moving a subagent up a class, give it a way to verify its own work (tests,
  build), then raise effort one level.
* Fan out parallel `sonnet` workers only for large, independent work; run a dependent
  chain or work that fits one context in a single agent.
* The built-in `Explore` agent runs on the session's model; pass `model: haiku` to keep
  sweeps cheap.
