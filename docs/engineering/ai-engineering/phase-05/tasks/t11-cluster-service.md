Store and serve clusters and differences: migration 3 and API

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
A clustering can be requested, stored and read with its guarantee, its scope and every variant left out, and any two variants can be compared step by step.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T9 with its check and T10 are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0042, ADR-0040, ADR-0009, ADR-0020, ADR-0021, ADR-0030. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/data-and-api.md`: migration 3 and API "Clusters".
2. `docs/engineering/ai-engineering/phase-05/plan.md`, sections 5 and 6 (AC-8 to AC-10).

## May edit
- `apps/api/src/pulse/modules/variants/*`, only `models.py`
- `apps/api/src/pulse/modules/variants/*`, only `identity.py`
- `apps/api/src/pulse/modules/variants/*`, only `jobs.py`
- `apps/api/src/pulse/modules/variants/*`, only `pipeline.py`
- `apps/api/src/pulse/modules/variants/*`, only `service.py`
- `apps/api/src/pulse/modules/variants/*`, only `schemas.py`
- `apps/api/src/pulse/modules/variants/*`, only `api.py`
- `apps/api/src/pulse/migrations/versions/`: one new file
- `apps/api/src/pulse/config.py`, `.env.example`, `compose.yaml`: the two budgets
- `apps/api/tests/integration/*`, only `test_variants.py`
- `apps/api/tests/integration/test_migrations.py`
- `apps/api/tests/unit/test_config.py`
- `apps/web/src/test/variants/*`: recorded answers of the API, one JSON file each (data-and-api.md, section 5)
- `packages/contracts/openapi.json` (generated)
- `packages/contracts/src/schema.d.ts` (generated)

## Must not edit
`apps/api/src/pulse/modules/variants/engine/`, `filters.py` in `apps/api/src/pulse/modules/variants/`, migrations 1 and 2, every other module.

## Constraints
- The attempt renews its lease while it computes distances. A clustering at both budgets takes longer than a short lease.
- The answer for clusters always has `max_edits` and `max_edits_between_members`. Descriptions in the contract say what is guaranteed and what is not.
- A difference is computed in a worker thread of the API, not on its event loop, and is refused above the budget of steps before it is computed.
- Write the migration by hand, and test what the drift test does not see, as T6 did.

## Acceptance evidence
- Integration tests: the `clusters`, `all-distinct` and `one-left` fixtures through the API; members, representatives and excluded variants add up to all variants; a changed budget gives a new clustering and leaves the ranking and the old clustering as they were; the difference at 200 and 201 steps; a lease shorter than the computation.
- A test that the contract's descriptions of clusters contain the sentence of the interface specification on the guarantee.
- `openapi.json` has additions only; `make check` passes twice in a row.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- The guarantee cannot be stated in the contract as specified.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: critical. Roles: architect, engineer, independent-reviewer, security-auditor, qa-engineer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
