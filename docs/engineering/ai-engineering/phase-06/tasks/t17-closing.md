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

**The owner's fix round at G2 (owner's decision of 2026-12-25).** Put to the owner with the two findings above, the owner decided: bound the deviation rows now (TB-38) with a narrow, deterministic check before any excessive row is built or stored, at a measured limit, refusing the result explicitly, with no truncation, no made-up verdict and no retry of the refusal; and fix the traceback logging (TB-39), verified with synthetic credentials, the risk of database error texts staying in TB-39. The full benchmark runs after the guard. Targeted tests during the work and one full gate on the integrated head. The round is:

| Fix task | Finding | Owner of the files | May edit |
| --- | --- | --- | --- |
| F4, the limit on deviation rows | S-1 and R-2 (major). A limit of the check like the event limit, `PULSE_CONFORMANCE_MAX_DEVIATION_ROWS`, initial value 500,000 (dispatched with 1,000,000 after a [measurement](../evidence/g2-deviation-rows.txt) of one shape; the engineer [measured](../evidence/g2-deviation-forms.txt) a worse one, and the coordinator lowered the value by the same rule before the gate): the alignment step counts cost times cases and stops at the first form that takes the sum past the limit, before any row of a case exists; the job ends as failed with the code `too_many_deviations` and stores nothing. Not a budget: it changes no stored result and is not part of a result's identity | engineer, Opus, high effort (the engine, as G1-11 decided for it) | `apps/api/src/pulse/modules/conformance/engine/result.py` and `engine/__init__.py`; `pipeline.py` of the module; `apps/api/src/pulse/config.py`; `compose.yaml` and `.env.example` (the one setting); the conformance tests and `test_config.py` under `apps/api/tests/`; ADR-0046 (an amendment, not its status); `docs/engineering/ai-engineering/phase-06/budgets.md` (a new section at the end, so that no line cited elsewhere moves) and `data-and-api.md` (the settings table and the failure codes); and, allowed by the coordinator with the gate turn, two new files under `evidence/`: its measurement of the second shape and the script |
| F5, tracebacks without local variables | S-2 (major, older than this phase). The JSON log records no local variables of a frame, and both database engines hide statement parameters in their errors. What a driver's own error text can quote stays in TB-39 | engineer, Sonnet, medium effort | `apps/api/src/pulse/observability.py`, `apps/api/src/pulse/database.py`, and their tests under `apps/api/tests/` |
| F6, the benchmark at the new limit | The measurement that the limit stands on: two logs at the event limit whose results have the limit of deviation rows, one of few forms with many cases and one of many forms of one case each, and each of them one step past the limit ([targets](../budgets.md), section 8) | the engineer of T11 | `scripts/benchmark_conformance.py` |
| The coordinator | The measurement of the limit; the threat model, the backlog rows TB-38 and TB-39 and the release-blocker register after the fixes | | `docs/engineering/ai-engineering/phase-06/evidence/`, `docs/security/threat-model.md`, `docs/engineering/technical-backlog.md`, `docs/engineering/exceptions-and-release-blockers.md` |

ADR-0046 rejected "refusing the whole result when a budget is reached", because a limit of a verdict gives "undetermined" with its reason. This limit refuses the whole check all the same, by the owner's decision: the narrow alternative to a fifth budget that would leave further deviations "not listed", which would change the identity and the checksum of every result. The amendment says so, and the fifth budget goes to the backlog as a possible refinement (TB-44). The reviewer of T16 checks both fixes of majors, as this task's constraint says; no other review is added.

**The owner's second message of 2026-12-25, with the fixes merged and gated:** the refusal of the whole check is accepted; TB-44 stays deferred beyond v1.0; the one line of `PULSE_CONFORMANCE_MAX_DEVIATION_ROWS` in `compose.yaml`, which the worker's own edit of that protected file had not been allowed to add, is approved and added by the coordinator (`55452c4`), with the default of 500,000 kept; its propagation is to be validated without exposing secrets of the environment; no further scope.

**The benchmark and the owner's decision of 2026-12-28.** Two trials came before the full run. The first, at `04906f5`, failed on a defect of the benchmark script (a `generate_series` column without a name), fixed in `b34db40` and merged as `9251a82`; the second ran every section and missed the same two import targets. The owner's full run at `9251a82` ended with exit status 2 and no failure of execution: all nine sections ran and no outcome was unexpected. Three targets were missed, one of them material by the plan's section 9 ([report](../../../../benchmarks/phase-06-conformance.md); [budgets](../budgets.md), section 9): another request during the import of a model, 207.7 ms at most against 100 ms (material); the import of the slowest accepted document, 2.177 s against 2 s; and the stored result of the ITSM log, 65.3 MB against 60 MB. Every other target was met. The owner decided the same day, in substance: all three exceptions are approved; the concurrent-request latency is accepted as a known limitation of v1.0 local single-user operation and the read-only demo, RB-8 is preserved and the import isolation improvement is registered in the backlog ([TB-47](../../../technical-backlog.md)); the requirement to lower the model states limit is waived, the current limits are preserved and the import miss is documented; the measured storage miss is accepted without a schema change; the original targets are preserved in the evidence, the exceptions are recorded explicitly and no missed target is relabelled as passed; the interpreter settings are not changed, the engine is not redesigned, no migration is added and the benchmark is not run again. The record is [EX-2](../../../exceptions-and-release-blockers.md). No fix task follows from it: the documents carry the figures, and the misses stay misses.

Placement: this machine (local), set up on this machine.
