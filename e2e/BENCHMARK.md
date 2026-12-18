# E2E test benchmark

The dashboard has no unit tests. Its behaviour is tested by Playwright specs that drive a real
bench: a real browser, real HTTP, a real database. Each test must score **8 or more out of 10** on the
rubric below. A test that scores less is deleted, not kept "for coverage".

Score a new test before you open the pull request. Put the score in the review description.

## Rubric

| Axis | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| **Stakes**: what breaks for a person if this behaviour breaks? | Nothing (a page title, a layout toggle) | Navigation or a convenience | A core flow does not work | Money, access control, privacy or lost data |
| **Oracle**: how strong is the assertion? | No real assertion (`console.log`, `if (visible)`) | An element is visible | A specific, user-visible result | The stored outcome (read back from the database or after a reload), or an exact amount |
| **Realism**: is the path the one a person takes? | The test stubs the behaviour it claims to test | API only, or a stubbed dependency | Real UI against the real backend | — |
| **Determinism**: can it fail only for the right reason? | Can pass while testing nothing (`test.skip` on data, optional branches) | Reads or changes state that other specs share | Seeds what it needs, or reads only fixed seed data | — |

Maximum: 3 + 3 + 2 + 2 = 10.

Typical results:

- "The form shows a Title field": 0 + 1 + 2 + 2 = 5. Delete.
- "Submitting the form shows a success banner" with the request stubbed: 2 + 2 + 0 + 2 = 6. Delete.
- "A booking with a promo code totals ₹50": 3 + 3 + 2 + 2 = 10. Keep.

A test that clicks through a flow without checking its result, or that checks only that the
page rendered, cannot reach 8. Assert what a person or the database would see afterwards.

Do not assert toast copy (for example "Form saved"): the text changes with the UI and fails
the spec for nothing. Reload the page and assert the saved state instead.
