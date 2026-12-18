Update the threat model for the Phase 04.1 corrections

## Role
architect. Read `.claude/agents/architect.md` and `.claude/rules/ai-engineering.md` and follow
them, in particular "Committing" and "Orca messages".

## Goal
The threat model's rows on echoed input, analytics drill-down queries and cursors describe
the code as merged on the phase branch after T3 and T5, with each mitigation's test named,
and claim nothing the code does not do.

## Base
- Branch: phase-04.1/hardening
- Commit: the phase branch head your worktree starts from, after T2, T3, T4 and T5 are
  merged; record it with `git rev-parse HEAD`

## Context sources
Governed by: ADR-0009, ADR-0013, ADR-0020, ADR-0027, ADR-0032. Read each whole.

1. `docs/engineering/ai-engineering/phase-04.1/plan.md`, "Design per item", TB-03, TB-05
   and TB-07.
2. `docs/security/threat-model.md`: the rows on validation errors that echo input, personal
   data in logs, unbounded provenance queries, and drill-down scans over a large result.
3. The merged code and tests: `apps/api/src/pulse/modules/analytics/service.py`,
   `apps/api/src/pulse/modules/analytics/api.py`, `apps/api/src/pulse/pagination.py`,
   `apps/api/src/pulse/modules/discovery/api.py`,
   `apps/api/tests/integration/test_analytics.py`,
   `apps/api/tests/integration/test_discovery.py`, `apps/api/tests/unit/test_pagination.py`.
4. The handoff reports of T3 and T5 (the coordinator sends them to your Dispatch), and
   `docs/engineering/technical-backlog.md`, TB-03, TB-05, TB-07 and TB-15.
5. `docs/engineering/exceptions-and-release-blockers.md`, RB-6 and RB-8 (read only).

## May edit
- `docs/security/threat-model.md`: the rows named under Context sources, item 2, and a new
  row on forged cursor keys if none covers it

## Must not edit
The rest of the threat model (TB-15's scope line, diagram and deletion row stay for a later
brief unless the owner adds them at G0), code, tests, ADRs, the roadmap, the backlog, the
release blockers.

## Constraints
- Each changed row names its mitigation and the test that proves it, by test name.
- Statuses follow the code: "Implemented" only where the merged code and a test do it; the
  TB-03 exception text goes only when T3 is merged with its test.
- A should item the owner dropped at G0 or review keeps its current text and its backlog
  reference.
- No new mitigation is claimed (for example rate limits: RB-8 stays open).

## Acceptance evidence
- `git diff` shows only the named rows changed or added.
- Every test name in a changed row exists in the merged tree (`grep -n "def <name>"`).
- `python3 -I scripts/check_agent_config.py` prints "Agent configuration: consistent."

## Deliverable
One commit (`docs(security): ...`) on the task branch and a handoff report in the format of
`docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- The merged code does not do what T3's or T5's report says.
- A row would need a status that contradicts a release blocker or an accepted ADR.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-18):
- Tier: critical (security-sensitive path: `docs/security/threat-model.md`).
- Roles: architect, engineer, independent-reviewer, security-auditor. The Architect edits;
  no Engineer slot is used. Skills: none.
- Verification: the coordinator runs the gates on the commit under review and records the
  results; the reviewer checks them and runs nothing. The security-auditor checks the rows
  against the code in T8.
- Codex: due (security-sensitive path); deferred: the Claude reviewers review.

Placement: this machine (local), set up on this machine.
