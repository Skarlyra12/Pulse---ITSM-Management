Check a variants engine against the independent reference

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
Dispatched three times, once per engine. The engine and the reference give the same answer on random logs and on the committed datasets, or the difference is reported.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after the engine named below and T3 are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0039, ADR-0040, ADR-0041, ADR-0042. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/plan.md`, sections 2, 6 and 7.
2. `variants_reference.py` in `apps/api/tests/unit/`.
3. The property tests in `apps/api/tests/unit/test_analytics_engine.py`: the pattern.
4. **After T4:** grouping, ranking, order-dependence, totals, and pairs inside variants against the transitions that the discovery engine finds (AC-1, AC-2). **After T8:** outcomes, classes, `could_be`, display order, limits, mirror and self-comparison (AC-6, AC-7). **After T9:** distances, clusters at all three thresholds, exclusions, differences (AC-8).

## May edit
- `apps/api/tests/unit/*`, only `test_variants_grouping_reference.py` (after T4)
- `apps/api/tests/unit/*`, only `test_variants_comparison_reference.py` (after T8)
- `apps/api/tests/unit/*`, only `test_variants_clusters_reference.py` (after T9)

## Must not edit
`apps/api/src/pulse/modules/variants/`. `variants_reference.py` in `apps/api/tests/unit/` and the fixtures: a mistake there goes to the coordinator.

## Constraints
- Random logs have ties, repeated activities, lifecycle gaps, cases without a step and names outside ASCII, from fixed seeds.
- Show that each check can fail: break the engine locally in one place, record the failure, and restore it. Never commit the break.
- Report a difference with the smallest log that shows it, and which side follows the ADR. Describe it in the words of the ADR, because the engineer must not see the reference.
- No services are needed. Do not start any.

## Acceptance evidence
- The new test file passes on the merged engine, with the number of logs it compares.
- One recorded deliberate break per check.
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- Engine and reference differ, whichever is right.
- They agree with each other and not with a record.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: medium. Roles: engineer, independent-reviewer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
