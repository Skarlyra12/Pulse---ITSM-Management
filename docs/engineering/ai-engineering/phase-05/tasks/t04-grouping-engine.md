Build the grouping engine: steps, sequences, variants and ranking

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Opus, high effort.

## Goal
`group(events)` returns the activities, variants, cases and totals of ADR-0039 for any event log, and `violations` proves the invariants of ADR-0040.

Complexity: high

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T2 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0039, ADR-0040, ADR-0012, ADR-0014, ADR-0028. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/plan.md`, section 2 (the fixed interface).
2. `docs/engineering/ai-engineering/phase-05/data-and-api.md`, sections 1 and 2: the columns of the four result tables.
3. `apps/api/src/pulse/modules/analytics/engine/`: how a pure engine, its canonical form and its checksum are written here (read only).
4. `read_trace_events` in `apps/api/src/pulse/modules/event_logs/service.py`: the input frame.
5. `docs/CODEBASE_MAP.md`, "Process Analytics" and "Conventions".

## May edit
- `apps/api/src/pulse/modules/variants/*`, only `__init__.py`
- `apps/api/src/pulse/modules/variants/engine/*`, only `__init__.py`
- `apps/api/src/pulse/modules/variants/engine/*`, only `grouping.py`
- `apps/api/src/pulse/modules/variants/engine/*`, only `invariants.py`
- `apps/api/src/pulse/modules/variants/engine/*`, only `canonical.py`
- `apps/api/tests/unit/*`, only `test_variants_grouping.py`
- `apps/api/pyproject.toml`: the import contract for the pure variants engine only

## Must not edit
Every other file. **Do not open** `variants_reference.py` in `apps/api/tests/unit/`, `docs/engineering/ai-engineering/phase-05/evidence/g1_spec_check.py` or `docs/engineering/ai-engineering/phase-05/evidence/g0_measurements.py`.

## Constraints
- Polars and the standard library only. No row-by-row Python over events; per-case Python only for order-dependent cases, if it is needed at all.
- Sequences are compared exactly. A hash may group candidates, but equality is always checked.
- The result does not depend on the order of the input rows, the hash seed or the number of threads. Sort explicitly.
- Store `instants` only for order-dependent cases, and give every other case one form (ADR-0039).
- Memory is a budget: keep activity numbers instead of names as early as possible, and drop frames that are no longer needed.
- The checksum follows ADR-0040: every total, and a digest of every column of every table in primary-key order.
- The import contract names only modules that exist today, because import-linter refuses unknown ones. T6 and T10 add the module's own files as they appear.
- `ALGORITHM = "variant-grouping"`, version `1.0.0`, schema version 1.

## Acceptance evidence
- `test_variants_grouping.py`: every fixture; the literal `itsm-tiny` test of AC-1; empty log, one event, only starts, one case; names outside ASCII in byte order; a shuffled input frame gives the same checksum; each invariant is shown to fail on a corrupted result.
- A pinned checksum for `itsm-tiny` and one fixture, with a note on what a change of it means (ADR-0040).
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A rule of ADR-0039 gives two possible results.
- The interface of the plan does not fit.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: critical. Roles: architect, engineer, independent-reviewer, qa-engineer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
