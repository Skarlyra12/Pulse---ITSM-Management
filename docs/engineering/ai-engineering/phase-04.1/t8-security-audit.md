Audit the Phase 04.1 error, cursor and query-bound changes and the threat-model update

## Role
security-auditor. Read `.claude/agents/security-auditor.md` and
`.claude/rules/ai-engineering.md` and follow them. You are read-only: you edit nothing,
commit nothing and run no test suite.

## Goal
An independent security verdict on the changes of T3 (TB-03), T5 (TB-05, TB-07) and T6 (the
threat model), on the committed phase branch: echoed input, untrusted cursors, resource
exhaustion on the drill-down queries, and whether the threat model now matches the code.

## Base
- Branch: phase-04.1/hardening, in your own worktree at the commit under review
- Commit: the phase branch head your worktree starts from, after T6 and T7 are merged.
  Range to audit: `git merge-base main HEAD` (the phase base) to `HEAD`; record both.

## Context sources
Governed by: ADR-0009, ADR-0013, ADR-0020, ADR-0027, ADR-0012. Read each whole.

1. The specs `t3-unknown-activity-error.md`, `t5-drilldown-bounds.md` and
   `t6-threat-model.md` in `docs/engineering/ai-engineering/phase-04.1/`, and
   `docs/engineering/ai-engineering/phase-04.1/plan.md`, "Design per item".
2. `docs/security/threat-model.md` as changed by T6, and
   `docs/engineering/exceptions-and-release-blockers.md` (RB-6, RB-8).
3. The diff: `git diff <base>...<head>` and `git log <base>..<head>`, read from git objects.
4. The QA engineer's gate table and mutation results (T7), in the evidence folder under
   `docs/engineering/ai-engineering/phase-04.1/`. You run none of the gates.
5. `docs/engineering/ai-engineering/templates/review-report.md`.

## May edit
Nothing. Your report is the body of your `worker_done`.

## Must not edit
Every file and every branch. No commit, no stash, no checkout of another branch.

## Constraints
Check at least:
- No analytics or discovery error path returns or logs a submitted string (detail,
  extension members, `errors[]`); list any other `PulseError` in the analytics and
  discovery modules that interpolates request input.
- Every integer taken from a cursor is range-checked before it reaches SQL, on every list
  that decodes one (analytics, discovery, ingestion, event logs); no cursor value is
  echoed; no 500 is reachable with a well-formed but forged cursor.
- The statement timeout is `SET LOCAL` (transaction-scoped), cannot leak to other requests
  on a pooled connection, and the 503 says nothing about the query; no SQL is built from
  request text.
- The demo-mode write guard (RB-6) is unaffected; RB-8 is not claimed.
- Each changed threat-model row is true of the code and names an existing test.
- No new dependency, secret, configuration name or network access in the diff.

## Acceptance evidence
A report in the format of `docs/engineering/ai-engineering/templates/review-report.md`:
verdict, findings by severity with location, scenario, rule and smallest fix; "Checked and
found sound"; "Not checked". `git status --short` in your worktree is empty when you finish
(the coordinator checks it).

## Deliverable
The report, as the body of one standalone `worker_done` command with plain double-quoted
arguments (no command substitution, backticks or heredoc).

## Escalate when
- You find a critical or high issue: report it at once with `orca orchestration ask`.
- The diff contains changes outside the specs' *May edit* lists.


## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-18):
- Tier: medium (no *May edit* paths, so its scope is judged from the text; governed by
  ADRs). The audit itself is the security-auditor role that T3, T5 and T6 route to.
- Roles reported: engineer, independent-reviewer; applied: the security-auditor alone,
  read-only. Skills: none.
- Verification: the QA engineer's results (T7); the auditor runs nothing.
- Codex: not needed by the route; the subscriptions policy would call for it on
  security-sensitive changes; deferred (owner, 2026-12-18).

Placement: this machine (local), set up on this machine.
