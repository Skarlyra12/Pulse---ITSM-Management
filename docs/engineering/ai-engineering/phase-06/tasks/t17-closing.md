Close the phase: triage, acceptance report, roadmap and codebase map

## Role
architect. Read `.claude/agents/architect.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
Every finding is settled, the records match the final commit, and the owner can decide G2 from one report.

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T15 and T16 have reported. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0044, ADR-0045, ADR-0046. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. The reports of T14, T15 and T16, and the handoffs.
2. `docs/engineering/ai-engineering/phase-05/acceptance-report.md`: the form.
3. `docs/engineering/ai-engineering/phase-06/plan.md`, sections 7, 11 and 15.

## May edit
- `docs/engineering/ai-engineering/phase-06/`: only the new file acceptance-report.md
- `docs/engineering/ai-engineering/phase-06/evidence/`: orchestration facts and the triage table, in new files
- `docs/roadmap.md`: the status of Phase 06
- `docs/engineering/technical-backlog.md`: new findings, and the final text of the rows this phase touched
- `README.md` and `docs/CODEBASE_MAP.md`: by the coordinator, not by the architect: the status sentence and the feature list, and the incremental map update that the owner approved

## Must not edit
Product code: fixes are separate tasks with their own specs, one round. The status of the ADRs, which the owner sets. Fixtures, labels and verdicts.

## Constraints
- Every finding ends as fixed (with its commit and test), backlog (with its number) or rejected (with the reason).
- After the last fix, all gates run again on the final commit, one at a time, and the reviewer checks the fixes of blockers and majors.
- Nothing is called done that was not run on that commit.
- The report says plainly what the exit criterion proved and what it did not: three logs of 100 cases, hand verdicts, the classes that occurred.

## Acceptance evidence
- The report has: scope, the criteria AC-1 to AC-16 with evidence, targets against results, findings and their settlement, deviations, open risks, temporary resources left behind, and the exact commit.
- `make check`, `make e2e`, the secret scan of the history and the map's status on that commit.
- A draft of the pull request text and the commands for the owner. No push.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A blocker or major finding cannot be fixed within the plan.

## Route
Obtained with `scripts/agent_routing.py` when the task starts, and recorded here then.

Placement: this machine (local), set up on this machine.
