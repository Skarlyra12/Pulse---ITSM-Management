Triage the review findings and write the Phase 04.1 acceptance report

## Role
architect. Read `.claude/agents/architect.md` and `.claude/rules/ai-engineering.md` and follow
them, in particular "Committing" and "Orca messages".

## Goal
Every finding of T8 and T9 is triaged (fixed with its commit, rejected with the reason, or
deferred with an owner), the fix round is done, the backlog states what Phase 04.1
corrected, and an acceptance report for G2 and the architectural review (G3) is committed
on the phase branch.

## Base
- Branch: phase-04.1/hardening
- Commit: the phase branch head your worktree starts from, after T8, T9 and the fix round
  are merged; record it with `git rev-parse HEAD`

## Context sources
Governed by: ADR-0038 (Proposed), ADR-0028, ADR-0029, ADR-0030, ADR-0009, ADR-0012,
ADR-0032, ADR-0033, ADR-0037.

1. `docs/engineering/ai-engineering/phase-04.1/plan.md` (exit criteria; "Review, QA and
   evidence"; the acceptance report's contents).
2. The reports of T1 to T9 and of any fix task (the coordinator sends them to your Dispatch).
3. `docs/engineering/technical-backlog.md`; `docs/roadmap.md`, "Phase 04.1: Hardening";
   `docs/engineering/ai-engineering/readiness/phase-04-review.md` (the format of an
   acceptance record).
4. `docs/engineering/ai-engineering/future-phases.md`, "G2: delivery evidence";
   `docs/engineering/ai-engineering/templates/review-report.md` (triage rules).

## May edit
- `docs/engineering/ai-engineering/phase-04.1/acceptance-report*.md`: one new file, the
  acceptance report
- `docs/engineering/technical-backlog.md`: the status column of the items this phase
  corrected, and new rows for deferred findings

## Must not edit
Code, tests, fixtures, ADRs (the owner decides ADR-0038's status at G3), the roadmap's
phase status (changed after G3), the threat model (T6), `docs/CODEBASE_MAP.md`.

## Constraints
- A blocker or major finding goes back to its owning role as a fix task or a `send` to its
  Dispatch, then to the same reviewer for a re-review; one fix round, more only for a
  blocker. Every rejection is reported to the owner with its reason.
- Backlog statuses say "Corrected in Phase 04.1, pending acceptance" with the commits;
  entries leave the backlog only after G3.
- The report names commands and results, never accounts, e-mail addresses or personal
  paths; synthetic data only.
- The final gates run on the commit that contains this report (T11), so the report states
  that the final gate table is recorded in the G2 gate and the pull request description,
  not in the commit.

## Acceptance evidence
The report contains: scope delivered against the G0 brief (must and should, with what was
dropped and why); each exit criterion with its evidence and status; the commit graph and
the integration order; every finding with its triage; the QA gate table and the mutation
results from T7; the security verdict (T8) and the review verdict (T9); the routes used
and how the framework worked (what the agents did, what the owner approved, where a step
had to be adapted); open risks and the backlog items carried forward; the decisions asked
of the owner at G3 (ADR-0038's status, the pointer from ADR-0028, the roadmap entry).
`python3 -I scripts/check_agent_config.py` prints "Agent configuration: consistent."

## Deliverable
One or two commits (`docs(phase-04.1): ...`) on the task branch and a handoff report in the
format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A finding needs a decision outside the approved plan (a GX gate).
- An exit criterion cannot be met in this phase.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-18):
- Tier: medium (documentation governed by ADRs).
- Roles: engineer, independent-reviewer. Here the Architect writes; the coordinator checks
  the report against the evidence. Skills: none.
- Verification: the coordinator, then T11 on the final commit.
- Codex: not needed.

Placement: this machine (local), set up on this machine.
