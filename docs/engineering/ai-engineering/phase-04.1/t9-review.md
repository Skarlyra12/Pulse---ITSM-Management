Review the integrated Phase 04.1 branch independently

## Role
independent-reviewer. Read `.claude/agents/independent-reviewer.md` and
`.claude/rules/ai-engineering.md` and follow them. You are read-only: you edit nothing,
commit nothing and run no test suite.

## Goal
The phase-gate review (G2) of Phase 04.1: one verdict on the whole integrated branch, from
the specs, the committed diff and the decision records, never from the implementers'
conversations or handoff reports.

## Base
- Branch: phase-04.1/hardening, in your own worktree at the commit under review
- Commit: the phase branch head your worktree starts from, after T6 and T7 are merged.
  Range: `git merge-base main HEAD` (the phase base) to `HEAD`; record both. Each task's
  own commits are the merge commits' second parents (`git log --merges`).

## Context sources
Governed by: ADR-0038 (Proposed), ADR-0028, ADR-0029, ADR-0030, ADR-0009, ADR-0012,
ADR-0020, ADR-0027, ADR-0032. Read each whole; ADR-0038 amends ADR-0028's tie check.

1. `docs/engineering/ai-engineering/phase-04.1/plan.md` (brief, design, exit criteria) and
   the specs `t1-adr-0038.md` to `t7-qa.md` in the same folder.
2. `docs/roadmap.md`, "Phase 04.1: Hardening"; `docs/engineering/technical-backlog.md`.
3. `docs/CODEBASE_MAP.md`, "Process Analytics", "Analytics web (Phase 04)", "Conventions"
   and "Gotchas".
4. The diff: `git diff <base>...<head>`, `git log <base>..<head>`.
5. The QA gate table and mutation results (T7), in the evidence folder under
   `docs/engineering/ai-engineering/phase-04.1/`. You run none of the gates.
6. `docs/engineering/ai-engineering/templates/review-report.md`.

## May edit
Nothing. Your report is the body of your `worker_done`.

## Must not edit
Every file and every branch.

## Constraints
Check, in this order:
1. **Correctness.** The engine's last-instant rule equals ADR-0038 for E1 to E7 and for
   cases the fixture does not cover (several activities at the last instant, suspensions,
   overlaps, both resource policies). The reference implementation is independent of the
   engine (no shared code, no copied rule). The web changes show only contract data.
2. **Decisions.** ADR-0038 is consistent with ADR-0028, ADR-0029 and ADR-0030; the version
   bump and the identity follow ADR-0030; old results stay readable; ADR-0009 now holds
   for the unknown-activity error.
3. **Evidence.** Every new test fails on the old behaviour (the mutation results) and would
   fail if the change were wrong; no assertion, budget or invariant was weakened; the seven
   existing fixtures are unchanged.
4. **Scope.** Each task stayed in its *May edit* list; no Phase 05 work; no contract,
   migration, lockfile or notices change.
5. **Traceability.** Every figure and label still traces to source events (ADR-0012).

## Acceptance evidence
A report in the format of `docs/engineering/ai-engineering/templates/review-report.md` with a
verdict (approve, approve with findings, request changes), findings by severity with
location, scenario, rule and smallest fix; "Checked and found sound"; "Not checked".
`git status --short` in your worktree is empty when you finish.

## Deliverable
The report, as the body of one standalone `worker_done` command with plain double-quoted
arguments.

## Escalate when
- A blocker: report it at once with `orca orchestration ask`.
- ADR-0038 and the code disagree, and the records do not say which is intended.


## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-18):
- Tier: medium (no *May edit* paths; governed by ADRs).
- Roles reported: engineer, independent-reviewer; applied: the independent-reviewer alone,
  read-only. Skills: none.
- Verification: the QA engineer's results (T7); the reviewer runs nothing.
- Codex: the workflow reserves the phase gate for Codex; deferred (owner, 2026-12-18), so
  the Claude independent reviewer does it.

Placement: this machine (local), set up on this machine.
