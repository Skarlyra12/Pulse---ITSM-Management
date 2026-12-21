Close the phase: triage, acceptance report, roadmap and codebase map

## Role
architect. Read `.claude/agents/architect.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
Every finding is settled, the records match the final commit, and the owner can decide G2 from one report.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T18 and T19 have reported. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0039, ADR-0040, ADR-0041, ADR-0042. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. The reports of T17, T18 and T19, and the handoffs.
2. `docs/engineering/ai-engineering/phase-04.1/acceptance-report.md`: the form.
3. `docs/engineering/ai-engineering/phase-05/plan.md`, sections 10 and 15.

## May edit
- `docs/engineering/ai-engineering/phase-05/*`, only `acceptance-report.md`
- `docs/engineering/ai-engineering/phase-05/evidence/`: orchestration facts and the triage table
- `docs/roadmap.md`: the status of Phase 05
- `docs/engineering/technical-backlog.md`: new findings, and the final text of TB-06, TB-13, TB-17, TB-18 and TB-20
- `README.md` and `docs/CODEBASE_MAP.md`: by the coordinator, not by the architect: the status sentence and the feature list, and the incremental Cartographer update that the owner approved

## Must not edit
Product code: fixes are separate tasks with their own specs, one round. The status of the ADRs, which the owner sets.

## Constraints
- Every finding ends as fixed (with its commit and test), backlog (with its number) or rejected (with the reason).
- After the last fix, all gates run again on the final commit, and the reviewer checks the fixes of blockers and majors.
- Nothing is called done that was not run on that commit.

## Acceptance evidence
- The report has: scope, the criteria with evidence, budgets against results, findings and their settlement, deviations, open risks, temporary resources left behind, and the exact commit.
- `make check`, `make e2e`, the secret scan of the history and `map-status` on that commit.
- A draft of the pull request text and the commands for the owner. No push.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A blocker or major finding cannot be fixed within the plan.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: medium. Roles: engineer, independent-reviewer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
