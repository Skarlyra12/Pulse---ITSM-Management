Correct the completeness check for an end activity's same-instant start and complete (TB-02)

## Role
engineer. Read `.claude/agents/engineer.md` and `.claude/rules/ai-engineering.md` and follow
them, in particular "Committing", "Orca messages" and "npm in the sandbox".

## Goal
The analytics engine and its independent reference implementation decide case status at
the last instant by ADR-0038: a start that ADR-0029 pairs with a complete at that same
instant is not a candidate for the case's last event. A new hand-calculated fixture proves
it, its test fails on the current engine, and the algorithm version is 1.1.0.

## Base
- Branch: phase-04.1/hardening
- Commit: the phase branch head your worktree starts from, after T1 is merged; record it
  with `git rev-parse HEAD` before you change anything

## Context sources
Governed by: ADR-0038 (written by T1, in docs/adr on your base), ADR-0028, ADR-0029,
ADR-0030, ADR-0012. Read each whole; ADR-0038 wins where it amends ADR-0028.

1. `docs/engineering/ai-engineering/phase-04.1/plan.md`, "Design per item", TB-02.
2. `docs/CODEBASE_MAP.md`, sections "Process Analytics (`modules/analytics`, Phase 04)",
   "Data flow: one analytics computation", "Conventions" and "Gotchas". The map is current
   for Phase 04 (map-status, 2026-12-18); confirm against the code.
3. Code: `apps/api/src/pulse/modules/analytics/engine/temporal.py` (`case_observations`),
   `apps/api/src/pulse/modules/analytics/engine/lifecycle.py` (`pair_executions`,
   `_instant_order`), `apps/api/src/pulse/modules/analytics/engine/analysis.py` (call
   order), `apps/api/src/pulse/modules/analytics/engine/config.py` (versions,
   `TEMPORAL_POLICY`), `apps/api/src/pulse/modules/analytics/engine/reference.py`.
4. Tests and fixtures: `apps/api/tests/unit/test_analytics_engine.py` (fixture test,
   property test, ground-truth test), `datasets/synthetic/analytics-fixtures/README.md`,
   the `completeness` and `lifecycle-ties` fixtures as models.

## May edit
- `apps/api/src/pulse/modules/analytics/engine/temporal.py`
- `apps/api/src/pulse/modules/analytics/engine/lifecycle.py`
- `apps/api/src/pulse/modules/analytics/engine/analysis.py`
- `apps/api/src/pulse/modules/analytics/engine/config.py`
- `apps/api/src/pulse/modules/analytics/engine/reference.py`
- `apps/api/tests/unit/test_analytics_engine.py`
- `datasets/synthetic/analytics-fixtures/tie-at-end/*`: a new fixture folder (events.csv,
  expected.json)
- `datasets/synthetic/analytics-fixtures/README.md`: one row for the new fixture

## Must not edit
The seven existing fixtures (their expected values must pass unchanged); `service.py`,
`api.py`, `identity.py` and every other analytics file outside the engine;
`apps/api/tests/integration/test_analytics.py` (T3 owns it; T7 adds the new fixture to the
pipeline test); contracts, migrations, lockfiles, notices; every ADR.

## Constraints
- **Fixture first.** Write tie-at-end's events.csv and expected.json by hand before
  changing the engine, with end activity `Close` and one run per resource policy (and one
  with start activities for E7). Columns: `case_id,activity,timestamp,lifecycle,resource`.
  - E1 start and complete of `Close` at the case's last instant: `complete` (today
    `undetermined`).
  - E2 as E1, the complete written first in the source: `complete` (today `undetermined`).
  - E3 as E1, plus another activity's complete at that instant: `undetermined`,
    `tied_last_events` (unchanged).
  - E4 `Close` started earlier; at the last instant a complete and a new start of `Close`:
    `undetermined` (unchanged: the complete closes the earlier start, the new start stays
    unpaired and can be last).
  - E5 as E1 with two different resources: `undetermined` under `disambiguate`, `complete`
    under `ignore`.
  - E6 only a start of `Close` at the last instant: `open` (unchanged).
  - E7 start and complete of the declared start activity at the first instant: `complete`
    (unchanged).
  State per-case `status` and `status_reason`, the completeness counts and the throughput
  distribution of each run. Every case has two events or more.
- **Engine.** Use the result's own pairing (the executions table), not a second pairing
  pass and not a copy of `_instant_order`. Keep Polars for case observations; no new
  dependency. Durations, invariants and the eligible-plus-excluded rule are unchanged.
- **Reference.** Implement the rule in `reference.py` from ADR-0038's text, with its own
  pairing code; do not import or copy the engine's. Widen the property test's strategy so
  that a start and a complete of one activity at a case's last instant occur often, and
  compare case statuses and reasons under both resource policies.
- **Versions.** `ALGORITHM_VERSION = "1.1.0"`; `RESULT_SCHEMA_VERSION` unchanged; one new key
  in `TEMPORAL_POLICY` naming the rule. `AnalyticsConfig.from_normalized` must still read
  a 1.0.0 configuration.
- Write the new tests first and record their failing output on the base commit.

## Acceptance evidence
- The tie-at-end fixture test fails on the base commit (quote the failing assertion) and
  passes after the change.
- `make test-unit` passes: every fixture, the property test (300 examples), the
  ground-truth test for itsm-small, o2c-small and onboarding-small.
- `git diff --stat` against the base touches no existing fixture.
- A unit test shows that the same inputs give different cache keys under 1.0.0 and 1.1.0
  (`cache_key` in `apps/api/src/pulse/modules/analytics/identity.py`, imported, not edited).
- For each committed synthetic dataset, the number of cases whose status changes between
  the old and the new rule (a throwaway script outside the repository is fine): expected
  zero or explained.
- `make lint` and `make typecheck` pass; `make contracts-check` shows no change.
- With PostgreSQL and Redis up (owner-approved), `make test` passes; otherwise report the
  integration tests as not run.

## Deliverable
Small commits on the task branch (`test(analytics): ...` before `fix(analytics): ...`) and a
handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`
with each gate's command and result line.

## Escalate when
- The rule cannot be implemented as ADR-0038 states, or a fixture case contradicts it.
- An existing fixture's expected value or an invariant would have to change.
- The change needs a schema, migration, contract or `RESULT_SCHEMA_VERSION` change.
- Peak memory or time per event grows noticeably (say how you measured).

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-18):
- Tier: high (product code in api:analytics and api:platform; governed by ADRs).
- Roles: architect, engineer, independent-reviewer. Skills: none.
- Verification: the coordinator runs the gates on the commit under review and records the
  results; the reviewer checks those results and runs nothing. QA re-runs them in T7.
- Codex: due (architecture change); deferred: the Claude independent reviewer reviews (T9).
- Follow-up: after the merge, `engineering_rag.py map-status`; a stale map is the owner's
  decision.

Placement: this machine (local), set up on this machine.
