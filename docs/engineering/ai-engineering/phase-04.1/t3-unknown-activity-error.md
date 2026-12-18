Stop echoing submitted activity names in the unknown-activity error (TB-03)

## Role
engineer. Read `.claude/agents/engineer.md` and `.claude/rules/ai-engineering.md` and follow
them, in particular "Committing" and "Orca messages".

## Goal
A request for analytics that declares activities the model does not have is still refused
with 422 `urn:pulse:problem:unknown-activity`, but no part of the response contains any
submitted name: the detail gives the count only, as ADR-0009 requires.

Critical: yes (error surface for untrusted input; security review in T8).

## Base
- Branch: phase-04.1/hardening
- Commit: the phase branch head your worktree starts from, after T1 is merged; record it
  with `git rev-parse HEAD` before you change anything

## Context sources
Governed by: ADR-0009, ADR-0008, ADR-0012. Read each whole.

1. `docs/engineering/ai-engineering/phase-04.1/plan.md`, "Design per item", TB-03.
2. `docs/adr/0009-error-model-rfc9457-problem-details.md`: "Custom validators written in
   later phases must not put submitted values into their messages either".
3. `docs/engineering/ai-engineering/readiness/phase-04-review.md`, finding 3;
   `docs/engineering/technical-backlog.md`, TB-03; `docs/security/threat-model.md`, the rows
   on echoed input (read only; T6 updates them).
4. Code: `request_analytics` and `UnknownActivityError` in
   `apps/api/src/pulse/modules/analytics/service.py`; `PulseError` and `problem_response`
   in `apps/api/src/pulse/errors.py` (read only);
   `test_requests_are_validated_before_any_job_exists` in
   `apps/api/tests/integration/test_analytics.py`.
5. `docs/CODEBASE_MAP.md`, "Process Analytics" and "Conventions" (problem documents).

## May edit
- `apps/api/src/pulse/modules/analytics/service.py`: the unknown-activity check only
- `apps/api/tests/integration/test_analytics.py`

## Must not edit
`apps/api/src/pulse/errors.py` and every other module; the engine (T2); the web app (no
web code reads `unknown_activities`: confirm with a search and report it);
`packages/contracts/`; the threat model (T6); every ADR.

## Constraints
- Keep the status (422), the problem type and its title.
- The detail states how many declared activities are not in the model, for example
  "2 declared activities are not activities of this model." The extension member
  `unknown_activities` is removed; one integer member, `unknown_activity_count`, may
  replace it. No submitted string, prefix, length or hash of one appears anywhere in the
  body or in a log line.
- The check stays before any job exists, and its order relative to the other checks
  (model version, event limit) is unchanged.
- The OpenAPI document must not change: problem extension members are not in the schema.
  If `make contracts` produces a diff, stop (GX).
- Look through the other `PulseError` messages raised in `service.py` and
  `apps/api/src/pulse/modules/analytics/api.py` for submitted values; report any you find
  without fixing it outside this check.

## Acceptance evidence
- The updated integration test sends names that are absent from the model, including a
  non-ASCII name, a name with quotes and a long name, and asserts: status 422, the problem
  type, the count in the detail, and that none of the submitted strings occurs in the raw
  response body. It fails on the base commit (quote the failing assertion) and passes after
  the change.
- `make contracts-check` passes with no diff under `packages/contracts/`.
- `make lint` and `make typecheck` pass.
- With PostgreSQL and Redis up (owner-approved), `make test` passes, including
  `test_requests_are_validated_before_any_job_exists`; otherwise report the integration
  tests as not run, with the reason.
- A search of `apps/web/src` and `tests/e2e` for `unknown_activities` finds nothing.

## Deliverable
Small commits on the task branch (`test(analytics): ...` then `fix(analytics): ...`) and a
handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- The fix needs `errors.py`, another module, a contract change or an ADR change.
- A client in the repository depends on the removed member.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-18):
- Tier: critical (declared critical; two product areas: api:analytics, api:platform).
- Roles: architect, engineer, independent-reviewer, security-auditor, qa-engineer.
  Skills: none.
- Verification: the qa-engineer runs the gates on the commit under review and records the
  results (T7); the reviewer checks those results and runs nothing (T9). The
  security-auditor reviews it in T8.
- Codex: due (security-sensitive change); deferred: the Claude reviewers review.

Placement: this machine (local), set up on this machine.
