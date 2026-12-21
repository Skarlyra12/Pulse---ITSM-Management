Verify the whole phase: gates, reconciliation, deliberate breaks and accessibility

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
Every acceptance criterion of the plan has evidence on one commit, and the tests are shown to catch the mistakes that matter.

Critical: yes

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T12 and T15 are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0012, ADR-0039, ADR-0040, ADR-0041, ADR-0042. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/plan.md`, sections 5 to 7.
2. The specs of T2 to T15 in `docs/engineering/ai-engineering/phase-05/tasks/`.
3. `docs/engineering/ai-engineering/phase-04.1/evidence/gate-table.md`: the form, and how breaks were made.

## May edit
- `apps/api/tests/integration/*`, only `test_variants_reconciliation.py`
- `apps/api/tests/unit/`: missing tests for variants
- `apps/web/src/components/variants/`: `*.test.tsx` files only
- `tests/e2e/specs/*`, only `variants.spec.ts`
- `docs/engineering/ai-engineering/phase-05/evidence/*`, only `gate-table.md`

## Must not edit
Product code. Existing assertions of other phases.

## Constraints
- **Reconciliation (AC-5):** for `itsm-small`, also with its times cut to the hour and to the day, `o2c-small`, `onboarding-small` and the lifecycle fixture, every number of the summary, ranking, comparison and cluster answers equals the length of the list behind it, and every case's events exist.
- **Deliberate breaks** (plan, section 7): one edit in the tracked file, `make test` or `make test-web` alone, the name of the failing test, then the file restored and `git status` clean. By hand, as in Phase 04.1, because a script cannot start uv in your sandbox. Never commit one.
- Run each suite alone. Record the commit, command, result line and time of each.
- Rerun the suites of the earlier phases: nothing may have changed.

## Acceptance evidence
- `gate-table.md`: `make check`, `make e2e`, contracts, notices, migrations, secret scan, and each criterion AC-1 to AC-11 with its test.
- The table of deliberate breaks, all caught.
- Accessibility: every page and state, three widths, keyboard path, 0 axe violations.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A defect needs a change of product code: report it with its steps.
- A criterion has no way to be proved.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: critical. Roles: architect, engineer, independent-reviewer, security-auditor, qa-engineer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
