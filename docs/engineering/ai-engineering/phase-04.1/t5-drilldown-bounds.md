Bound the analytics drill-down queries and the integer cursor keys (TB-05, TB-07)

## Role
engineer. Read `.claude/agents/engineer.md` and `.claude/rules/ai-engineering.md` and follow
them, in particular "Committing" and "Orca messages".

## Goal
1. **TB-05.** Every analytics provenance list query (cases, executions, rework) runs under
   the provenance statement timeout, and a query stopped by it answers
   503 `urn:pulse:problem:provenance-timeout`, as discovery's pair queries do.
2. **TB-07.** A forged cursor whose integer key is outside its column's range is refused
   with 400 `invalid-cursor`, never a 500, on every analytics and discovery list.

Critical: yes (untrusted input and resource exhaustion on the public read surface).

## Base
- Branch: phase-04.1/hardening
- Commit: the phase branch head your worktree starts from, after T3 is merged; record it
  with `git rev-parse HEAD`.
  This task follows T3 because both edit `service.py` and the analytics integration test.

## Context sources
Governed by: ADR-0009, ADR-0020, ADR-0027, ADR-0030, ADR-0032. Read each whole.

1. `docs/engineering/ai-engineering/phase-04.1/plan.md`, "Design per item", TB-05 and TB-07.
2. `docs/engineering/technical-backlog.md`, TB-05 and TB-07; review findings 6 and 8 in
   `docs/engineering/ai-engineering/readiness/phase-04-review.md`.
3. `docs/security/threat-model.md`, the rows on unbounded provenance queries and on
   drill-down scans (read only; T6 updates them).
4. Code: `_bounded` and `ProvenanceTimeoutError` in
   `apps/api/src/pulse/modules/event_logs/service.py` (the pattern; read only);
   `provenance_timeout_ms` in `apps/api/src/pulse/config.py` (read only);
   `case_contributions`, `executions` and `rework_cases` in
   `apps/api/src/pulse/modules/analytics/service.py`; `_int_key` and the cases cursor in
   `apps/api/src/pulse/modules/analytics/api.py`; `_rank` in
   `apps/api/src/pulse/modules/discovery/api.py`; `decode_cursor` in
   `apps/api/src/pulse/pagination.py`; column types in
   `apps/api/src/pulse/modules/analytics/models.py` (read only).
5. `docs/CODEBASE_MAP.md`, "Process Analytics", "Process Discovery" and "Conventions".

## May edit
- `apps/api/src/pulse/modules/analytics/service.py`
- `apps/api/src/pulse/modules/analytics/api.py`
- `apps/api/src/pulse/modules/discovery/api.py`: the integer cursor check only
- `apps/api/src/pulse/pagination.py`: a range check on integer key parts only
- `apps/api/tests/integration/test_analytics.py`
- `apps/api/tests/integration/test_discovery.py`
- `apps/api/tests/unit/test_pagination.py`

## Must not edit
`apps/api/src/pulse/config.py` (no new setting), `apps/api/src/pulse/modules/event_logs/`,
`apps/api/src/pulse/errors.py`, the engine (T2), migrations (no index in this phase),
`packages/contracts/`, the threat model (T6), every ADR.

## Constraints
- **Reproduce first.** Write the forged-cursor tests before the fix and record what each
  list returns today. The review said a 500 is *probable*; if a list does not fail, say so
  and keep the test.
- **Timeout:** reuse `settings.provenance_timeout_ms` and the existing `provenance-timeout`
  problem type (through the public `event_logs.service` interface, or the same class of
  error defined once in analytics); `SET LOCAL` inside the request's transaction only. No
  new setting, no new problem type, no index, no change to page sizes.
- **Cursors:** `decode_cursor` refuses an integer part outside the signed 64-bit range;
  analytics and discovery refuse a position or rank above 2,147,483,647 where the column is
  `Integer`. Booleans and negatives stay refused. Error text never echoes the cursor.
- Existing lists, their sort contracts and cursor scopes are unchanged; valid cursors
  issued before the change still work.
- The OpenAPI document must not change (`4XX` and `5XX` already document problems). If
  `make contracts` produces a diff, stop (GX).
- TB-05 and TB-07 in separate commits, so either can be dropped at review.

## Acceptance evidence
- Integration test: a filtered drill-down (`executions?status=`, `cases?rework=true`,
  `cases?order=longest&status=`) stopped by the timeout answers 503 with the problem type,
  using the technique of `test_a_slow_provenance_query_is_stopped_with_a_problem`; it fails
  on the base commit.
- Integration tests: for every analytics list with an integer key and discovery's ranked
  list, a forged cursor with 2^31 and with 2^63 answers 400 `invalid-cursor`; the base
  commit's result for each is recorded.
- Unit test in `test_pagination.py` for the 64-bit bound.
- `make lint`, `make typecheck` and `make contracts-check` pass; with PostgreSQL and Redis
  up (owner-approved), `make test` passes, including `test_cursors_belong_to_their_own_list`;
  otherwise report the integration tests as not run.

## Deliverable
Small commits on the task branch and a handoff report in the format of
`docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A bound needs an index, a migration, a new setting or a contract change.
- The timeout makes an existing test or the end-to-end drill-downs fail on the seeded data.
- Ingestion's or event logs' cursors need more than the shared 64-bit check.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-18):
- Tier: critical (declared critical; three product areas: api:analytics, api:discovery,
  api:platform).
- Roles: architect, engineer, independent-reviewer, security-auditor, qa-engineer.
  Skills: none.
- Verification: the qa-engineer runs the gates on the commit under review and records the
  results (T7); the reviewer checks them and runs nothing (T9); the security-auditor
  reviews it in T8.
- Codex: due (security-sensitive change); deferred: the Claude reviewers review.
- Follow-up: after the merge, `engineering_rag.py map-status`.

Placement: this machine (local), set up on this machine.
