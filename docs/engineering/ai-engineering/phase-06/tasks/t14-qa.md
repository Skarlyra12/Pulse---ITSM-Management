Verify the whole phase: gates, reconciliation, deliberate breaks and accessibility

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
Every acceptance criterion of the plan has evidence on one commit, and the tests are shown to catch the mistakes that matter.

Critical: yes

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T11 and T12b are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0012, ADR-0044, ADR-0045, ADR-0046. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/plan.md`, sections 6 to 8.
2. The specs of T2 to T12b in `docs/engineering/ai-engineering/phase-06/tasks/`.
3. `docs/engineering/ai-engineering/phase-06/data-and-api.md`, section 4: the table "Every number of the interface, and where it comes from".
4. `docs/engineering/ai-engineering/phase-05/evidence/gate-table.md`: the form, and how breaks were made.

## May edit
- `apps/api/tests/integration/`: only the new file test_conformance_reconciliation.py
- `apps/api/tests/unit/`: missing tests for conformance, in new files whose names begin with test_conformance
- `apps/web/src/components/`: in the conformance folder, `*.test.tsx` files only
- `tests/e2e/specs/`: conformance.spec.ts of T12a and conformance-forms.spec.ts of T12b
- `docs/engineering/ai-engineering/phase-06/evidence/`: only the new file gate-table.md

## Must not edit
Product code. Fixtures, labels and verdicts. Existing assertions of other phases.

## Constraints
- **Reconciliation (AC-5):** for the three clean and the three noisy logs, `itsm-small` also with its times cut to the hour and to the day, and the fixture with lifecycle events: every number of the result, the forms, the activities and the fitness figures equals the length or the sum of the list behind it, and every deviation's record is an event of its case with that activity. **Go through the table of the data model row by row**, on the API and on the page: the counts of forms on the links above the forms table, the cases with events that are not steps, the activities that only the log or only the model has, the forms and cases that a budget left out (with a result computed at a small budget), and the page of one case. A number on a page that has no row in that table is a finding.
- **A rewritten order (AC-4):** for **the noisy ITSM log of T3 with its times cut to the hour**, written once as generated and once with the same-instant events of every case in reverse order. The clean log has no deviating case, so it cannot show this. First show the precondition: the result has deviating cases with listed deviations, and for at least one deviation the record it names differs between the two files; if none does, report it and stop, do not pick another log yourself. Then: every count and every row of activities, forms and cases is equal, each deviation is equal in case, place, kind and activity, and every record it names is an event of its case with the right activity in both.
- **Deliberate breaks** (plan, section 8): one edit in the tracked file, `make test` or `make test-web` alone, the name of the failing test, then the file restored and `git status` clean. By hand. Never commit one.
- Run each suite alone, one gate at a time. Record the commit, command, result line and time of each.
- Rerun the suites of the earlier phases: nothing may have changed.
- If a test fails that this phase did not touch, keep the whole output and record its name (TB-28).

## Acceptance evidence
- `gate-table.md`: `make check`, `make e2e`, contracts, notices, migrations and their rehearsals, secret scan, and each criterion AC-1 to AC-16 with its test.
- The table of deliberate breaks, all caught.
- Accessibility: every page and state, three widths, keyboard path, 0 axe violations.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A defect needs a change of product code: report it with its steps.
- A criterion has no way to be proved.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier critical (declared; two product areas); the qa-engineer, the Claude independent-reviewer for the tests it adds, the security-auditor (T15) and the whole-branch review (T16) after it. The script marks a Codex review as due for this tier; Codex stays deferred by the owner. No skill; retrieval off (this spec names its ADRs). The qa-engineer runs the gates on the commit under test and records them.

Two parts (coordinator, 2026-12-24), because the shared database is not migrated yet and the benchmark has not run:

- **Part A, now:** the reconciliation tests, the rewritten order (AC-4), the deliberate breaks, the suites of the earlier phases, and the gate table as far as it can be filled. A break in the engine whose catching test is a unit test may be shown with `make test-unit` alone, which is a part of `make test`; every other break with `make test` or `make test-web`.
- **Part B, after the owner has migrated the stack:** `make e2e` on the final commit, accessibility at three widths, the reconciliation on the pages, the benchmark's row (AC-16) and the final gate table.

From the tasks before this one: the answers that the web tests of T12a and T12b still construct by hand are listed in their handoffs (the problem for an unknown activity, the 503 of a list, pages for an instant longer than a page, a composed page for the not-listed cells, the dataset answer); both end-to-end specs have never run; a first instant longer than the 30 names an answer carries shows only "and n more".

Placement: this machine (local), set up on this machine.
