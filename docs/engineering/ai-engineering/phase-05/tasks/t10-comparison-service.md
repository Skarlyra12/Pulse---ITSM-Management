Add case filters and stored comparisons: migration 2 and API

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
The ranking and the case lists take a filter, and two filters can be compared, stored, and opened again with the same numbers and the same cases.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T7 met its budgets (or the owner decided), and T8 with its check are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0041, ADR-0040, ADR-0039, ADR-0009, ADR-0020, ADR-0021, ADR-0030. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/data-and-api.md`, whole: migration 2, one definition of a filter's outcome, API "Comparison", and the filter parameters of "Grouping".
2. `docs/engineering/ai-engineering/phase-05/plan.md`, sections 5, 6 and 11.

## May edit
- `apps/api/src/pulse/modules/variants/*`, only `filters.py`
- `apps/api/src/pulse/modules/variants/*`, only `models.py`
- `apps/api/src/pulse/modules/variants/*`, only `identity.py`
- `apps/api/src/pulse/modules/variants/*`, only `jobs.py`
- `apps/api/src/pulse/modules/variants/*`, only `pipeline.py`
- `apps/api/src/pulse/modules/variants/*`, only `service.py`
- `apps/api/src/pulse/modules/variants/*`, only `schemas.py`
- `apps/api/src/pulse/modules/variants/*`, only `api.py`
- `apps/api/src/pulse/migrations/versions/`: one new file
- `apps/api/src/pulse/config.py`, `.env.example`, `compose.yaml`: the comparison limit
- `apps/api/pyproject.toml`: the new filter file in the contract of the engine
- `apps/api/tests/integration/*`, only `test_variants.py`
- `apps/api/tests/integration/test_migrations.py`
- `apps/api/tests/unit/test_config.py`
- `apps/web/src/test/variants/*`: recorded answers of the API, one JSON file each (data-and-api.md, section 5)
- `packages/contracts/openapi.json` (generated)
- `packages/contracts/src/schema.d.ts` (generated)

## Must not edit
`apps/api/src/pulse/modules/variants/engine/`, migration 1, every other module.

## Constraints
- **One SQL expression decides an outcome,** for the API and for the worker. Names reach it as bound parameters, already turned into numbers.
- Lists behind a stored comparison are computed from its *stored* filters, by the code of their stored version.
- A refused filter gives a count or a rule, never a submitted value.
- Write the migration by hand, and test what the drift test does not see, as T6 did.
- A comparison accepts groupings of version 1.0.0 only, checked at the request and by the worker.

## Acceptance evidence
- Integration tests: every `filters` and `comparisons` fixture through the API; period boundaries to the microsecond; offsets; both spellings of one filter share one result; **AC-4:** with a second grouping version and a second comparison version stored beside it, the old comparison gives the same numbers and lists; **G1-8:** for each side, the cases of all classes add up to its selected cases, and certain plus unsure common variants to all common ones, on logs with times to the second, by the hour and with dates only; every count equals its list, sides, both, neither and borderline included; the limit; an unsupported grouping; deletion during a job.
- Migration test from migration 1 with a stored grouping.
- `openapi.json` has additions only; `make check` passes twice in a row.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- The SQL outcome and a fixture differ.
- A filtered ranking needs an index that is not in the plan.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: critical. Roles: architect, engineer, independent-reviewer, security-auditor, qa-engineer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
