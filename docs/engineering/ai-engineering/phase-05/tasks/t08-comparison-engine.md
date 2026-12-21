Build the comparison engine: canonical filters, order-compatible cases and classes

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Opus, high effort.

## Goal
`CaseFilter` normalises a definition, and `compare` gives the classes, `could_be` and display order of ADR-0041 within the limit on compared steps.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T4 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0041, ADR-0039, ADR-0040, ADR-0019. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/plan.md`, section 2 (the fixed interface).
2. `docs/engineering/ai-engineering/phase-05/data-and-api.md`, section 2: the engine receives each case's outcome and does not decide it.
3. `datasets/synthetic/variant-fixtures/`: `comparisons`, `undetermined-per-case`, `could-be-several`, `two-candidates`, `first-candidate-fails`, `common-by-order`, `one-order-one-form`, `filters` (the canonical forms).

## May edit
- `apps/api/src/pulse/modules/variants/engine/*`, only `filters.py`
- `apps/api/src/pulse/modules/variants/engine/*`, only `order.py`
- `apps/api/src/pulse/modules/variants/engine/*`, only `comparison.py`
- `apps/api/tests/unit/*`, only `test_variants_comparison.py`

## Must not edit
Everything else in `apps/api/src/pulse/modules/variants/`; T9 works in the same folder at the same time. **Do not open** `variants_reference.py` in `apps/api/tests/unit/`, the tests that import it, `docs/engineering/ai-engineering/phase-05/evidence/g1_spec_check.py` or `docs/engineering/ai-engineering/phase-05/evidence/g0_measurements.py`.

## Constraints
- The linear walk of ADR-0039, on whole numbers. Its cost counts as ADR-0041 says, so that the point at which the limit is reached is the same everywhere.
- Work with distinct forms, not with cases. Candidates are found by their steps, counting repetitions, never by comparing all pairs.
- Whole numbers only: differences in share are compared as products.
- Times are normalised to whole microseconds without floating point. A time without an offset, an empty period and an empty list are errors here too, not only in the API.
- `violations(comparison, …)` proves the comparison's invariants of ADR-0040, and the checksum covers what that record lists.
- `ALGORITHM = "variant-comparison"`, version `1.0.0`.

## Acceptance evidence
- `test_variants_comparison.py`: every named fixture; the exact canonical JSON; equal filters written in different ways (offsets, order, duplicates) give one form; both sides empty, and one side empty; overlapping sides; the limit reached exactly, one step below, and at 0; shuffled input rows give the same checksum.
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- ADR-0041 allows two outcomes.
- The interface of the plan does not fit.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: high. Roles: architect, engineer, independent-reviewer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
