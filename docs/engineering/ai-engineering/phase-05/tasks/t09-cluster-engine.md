Build the cluster engine: edit distance, representatives and differences

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Opus, high effort.

## Goal
`cluster` and `difference` do exactly what ADR-0042 says, within the two budgets, with whole numbers and the standard library.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T4 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0042, ADR-0039, ADR-0040. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/plan.md`, sections 2 and 8.
2. `datasets/synthetic/variant-fixtures/`: `clusters`, `all-distinct` and `one-left`.
3. `docs/engineering/ai-engineering/phase-05/evidence/README.md`, sections 1 and 3: what the distances cost.

## May edit
- `apps/api/src/pulse/modules/variants/engine/*`, only `distance.py`
- `apps/api/src/pulse/modules/variants/engine/*`, only `clustering.py`
- `apps/api/tests/unit/*`, only `test_variants_clustering.py`

## Must not edit
Everything else in `apps/api/src/pulse/modules/variants/`; T8 works in the same folder at the same time. **Do not open** `variants_reference.py` in `apps/api/tests/unit/`, the tests that import it, `docs/engineering/ai-engineering/phase-05/evidence/g1_spec_check.py` or `docs/engineering/ai-engineering/phase-05/evidence/g0_measurements.py`.

## Constraints
- The bit-parallel distance is checked against the textbook table in the unit tests, on random sequences and at lengths 0, 1, 63 to 65, and 200.
- One table of distances serves the three thresholds. Skip a distance only when it is certain that it is above 3.
- `progress` is called between rows, so that the worker can renew its lease.
- No name, comment or field may say that all members of a cluster are within the threshold.
- `violations(clustering, …)` proves the clustering's invariants of ADR-0040, and the checksum covers what that record lists.
- `ALGORITHM = "variant-clustering"`, version `1.0.0`.

## Acceptance evidence
- `test_variants_clustering.py`: the fixtures; ties between two representatives; variants with equal counts are never separated by *m*; both reasons for `unavailable`; exactly 1,000 and 1,001 variants; 200 and 201 steps; a difference has as many changes as the distance and rebuilds the second sequence from the first.
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- ADR-0042 allows two outcomes.
- The budgets cannot be met without a dependency.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: high. Roles: architect, engineer, independent-reviewer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
