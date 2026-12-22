Write the independent reference for variants, comparisons and clusters

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
A slow, obviously correct implementation of the four records exists in the tests, and agrees with every hand-calculated fixture.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T2 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0039, ADR-0041, ADR-0042. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/plan.md`, sections 2 and 7.
2. `docs/engineering/ai-engineering/phase-05/evidence/g1_spec_check.py`: you may start from it.
3. `datasets/synthetic/variant-fixtures/`.

## May edit
- `apps/api/tests/unit/*`, only `variants_reference.py`
- `apps/api/tests/unit/*`, only `test_variants_reference.py`

## Must not edit
`apps/api/src/pulse/modules/variants/` (T4 works there at the same time; do not read its branch). The fixtures.

## Constraints
- Standard library only. No Polars, and no import from `pulse`.
- Follow the *definitions*: try every order inside the instants, use the textbook distance table, and compare every pair. No shortcut that the records only describe as equivalent, such as the linear walk.
- Inputs and outputs are plain lists and dictionaries with the names of `data-and-api.md`, so that the later checks need no conversion logic of their own.
- Refuse inputs whose number of orders is too large, instead of running for minutes. The unit suite may grow by at most 10 s.

## Acceptance evidence
- `test_variants_reference.py` runs every fixture, and the claims that `g1_spec_check.py` tests, with fixed seeds.
- `make check` passes; the time that the new tests take is reported.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A fixture and a record disagree.
- A definition can be read in two ways.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: medium. Roles: engineer, independent-reviewer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
