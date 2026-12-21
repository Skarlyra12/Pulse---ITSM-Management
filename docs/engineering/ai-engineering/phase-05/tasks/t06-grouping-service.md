Store and serve variant groupings: migration 1, jobs and API

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
A dataset's grouping can be requested, computed by the worker, stored immutably and read through the API, with every count opening onto its cases.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T4, its check against the reference and T5 are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0040, ADR-0039, ADR-0009, ADR-0012, ADR-0020, ADR-0021, ADR-0030, ADR-0032. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/data-and-api.md`, whole: tables of migration 1, API "Grouping" without the filter parameters, errors, settings, contract rules.
2. `docs/engineering/ai-engineering/phase-05/plan.md`, sections 2, 5 and 12.
3. `apps/api/src/pulse/modules/analytics/`: `jobs.py`, `pipeline.py`, `identity.py`, `tasks.py`, `service.py`, `models.py` are the pattern. `apps/api/src/pulse/leasing.py`.
4. `apps/api/src/pulse/migrations/versions/20261215_aea8ee9ab06e_process_analytics.py`: the migration pattern, triggers included.
5. `docs/CODEBASE_MAP.md`, "Process Analytics", "Conventions" and "Gotchas".

## May edit
- `apps/api/src/pulse/modules/variants/*`, only `models.py`
- `apps/api/src/pulse/modules/variants/*`, only `identity.py`
- `apps/api/src/pulse/modules/variants/*`, only `jobs.py`
- `apps/api/src/pulse/modules/variants/*`, only `pipeline.py`
- `apps/api/src/pulse/modules/variants/*`, only `tasks.py`
- `apps/api/src/pulse/modules/variants/*`, only `service.py`
- `apps/api/src/pulse/modules/variants/*`, only `schemas.py`
- `apps/api/src/pulse/modules/variants/*`, only `api.py`
- `apps/api/src/pulse/migrations/versions/`: one new file
- `apps/api/src/pulse/main.py`: the router
- `apps/api/src/pulse/worker.py`: the task module and its reconciler
- `apps/api/src/pulse/config.py`: the three grouping settings
- `.env.example`: the same
- `compose.yaml`: the same, under the shared API environment
- `apps/api/pyproject.toml`: the import contracts of the variants module, and its own files in the contract of the engine
- `apps/api/tests/integration/*`, only `test_variants.py`
- `apps/api/tests/integration/test_migrations.py`
- `apps/api/tests/integration/test_worker.py`
- `apps/api/tests/unit/test_config.py`
- `apps/api/tests/unit/test_http_guards.py`: the expected list of model modules and tables only
- `apps/web/src/test/variants/*`: recorded answers of the API, one JSON file each (data-and-api.md, section 5)
- `packages/contracts/openapi.json` (generated)
- `packages/contracts/src/schema.d.ts` (generated)

## Must not edit
`apps/api/src/pulse/modules/variants/engine/`, `apps/api/src/pulse/leasing.py`, `apps/api/src/pulse/modules/event_logs/` and every other module.

## Constraints
- The pipeline serves all three kinds of job from the start, through one small interface: read, compute, check, publish. Only `grouping` is registered now. Keep the shape of the analytics pipeline (plan, section 12).
- Additive migration, as specified, reversible. **Write it by hand** after the analytics migration: `make migration` cannot run in your sandbox. The drift test in `test_migrations.py` compares columns, keys and plain indexes with the models. It does not see checks, the condition of a partial index, or triggers, so test those yourself.
- Publication is one transaction, holds the dataset `FOR KEY SHARE`, and copies rows with `COPY`.
- Every read runs under `PULSE_PROVENANCE_TIMEOUT_MS` and uses scoped cursors. Every page has a total order.
- The service is the only public interface. No generic `dict` in a response: the configuration is typed.
- `library_versions` are stored, and are in neither key nor checksum.

## Acceptance evidence
- Integration tests: request, result, second request answered with 200; concurrent requests share one job; checksum equal for CSV, JSON and XES (AC-3); each invariant failure stores nothing; a stale attempt writes nothing; deletion of the dataset during a job and after it; triggers refuse updates; the limit refused at the request and in the worker; every count equals its list; forged and foreign cursors; the timeout; demo mode.
- **What the drift test misses:** every check constraint refuses a wrong value; a request after a failed job creates a new job (the partial unique index); every trigger refuses an update.
- Migration tests: from `aea8ee9ab06e` with an existing dataset, model and analytics result, unchanged afterwards; downgrade and upgrade again.
- `openapi.json` has additions only, and the second `make check` finds nothing to regenerate.
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A column, index or response member differs from the specification.
- `pulse.leasing` would have to change.
- The regenerated contract changes an existing schema.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: critical. Roles: architect, engineer, independent-reviewer, security-auditor, qa-engineer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
