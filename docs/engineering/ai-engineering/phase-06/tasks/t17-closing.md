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
Obtained with `scripts/agent_routing.py` on 2026-12-25: tier medium (governed by architecture decisions); no Codex review; no skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the final commit; the reviewer of T16 checks the fix of each major finding and runs nothing.

**The one fix round (coordinator, 2026-12-25).** T15 (security audit) and T16 (review of the whole branch) both ended "approve with findings" on `f22b6ae`, with no blocker in the code. Findings S-1 to S-6 are T15's, R-1 to R-8 are T16's. The triage table of this task records each with its end; the round is:

| Fix task | Findings | Owner of the files | May edit |
| --- | --- | --- | --- |
| F1, the summary line | R-1 (major): the line of a stored result on the dataset page and on the page of a model counts deviating cases without the mark and undetermined cases without the reason. R-8 (nit): one order of names inside an instant on both lines. R-3: the comment at the size factor in the reader | engineer, Sonnet, high effort | `apps/api/src/pulse/modules/conformance/schemas.py`; in `apps/api/src/pulse/modules/conformance/engine/model.py` the one comment; the conformance tests under `apps/api/tests/`; `apps/web/src/lib/conformance.ts` and its test; the tests and recorded answers of the conformance components and under `apps/web/src/test/conformance/`; `packages/contracts/` as generated |
| F2, the benchmark's import section | S-3 and R-4: two accepted documents near the limits that the section does not hold | the engineer of T11 | `scripts/benchmark_conformance.py` |
| F3, the documents | S-1 and R-2 (the real bound of the deviation rows), S-2 (what a logged traceback can hold), S-4, S-5, S-6, the note on lock order, R-5 (a stale count) | the architect of T13 | `docs/security/threat-model.md`, `docs/engineering/technical-backlog.md`, `docs/engineering/exceptions-and-release-blockers.md`, `docs/architecture/synthetic-dataset-strategy.md` |
| The coordinator | R-1 (the line and the summary's members in the interface and the data model), R-3 and R-5 (ADR-0044), R-6 and R-2 (ADR-0046, "Made exact"), R-3 (budgets) | | the records named |

Not fixed in this round, and why: S-1 and R-2 (a budget for the deviation rows) and S-2 (tracebacks; platform files older than this phase) need a decision that the plan's section 11 gives to the owner; both are stated with their real extent in the records and put to the owner. R-7 is TB-36, which stays in the backlog and is named to the owner because it touches the G1 clarification on unrecorded order. S-4 to S-6 go to the backlog.

Placement: this machine (local), set up on this machine.
