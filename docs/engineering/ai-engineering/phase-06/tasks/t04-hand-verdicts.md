Write a hand verdict for the cases of the three noisy logs

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
Every changed case of the three noisy logs, and every case with a shared instant, has a verdict that a person worked out from the model's text, before any engine has seen the log.

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T3 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0045, ADR-0044, ADR-0039. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task: it says whether a case that may be incomplete is deviating or undetermined.

1. `docs/engineering/ai-engineering/phase-06/plan.md`, section 5.
2. The three model documents, the noisy logs and their label files, as T3 committed them under `datasets/synthetic/`.
3. `datasets/synthetic/README.md`.

## May edit
- `datasets/synthetic/`: in each of the three noisy dataset folders, only the new verdict file conformance-truth.json, in the format that the plan's section 5 fixes under "The files, fixed here"

## Must not edit
Every generated file, every label, every model. Product code and tests.

**Do not open** the new module's engine folder under `apps/api/src/pulse/modules/`, any file of `apps/api/tests/unit/` whose name begins with conformance or test_conformance, or any of the four evidence scripts of this phase: `docs/engineering/ai-engineering/phase-06/evidence/g0_measurements.py`, `docs/engineering/ai-engineering/phase-06/evidence/g1_measurements.py`, `docs/engineering/ai-engineering/phase-06/evidence/g1_corrections.py` and `docs/engineering/ai-engineering/phase-06/evidence/g1_import_bound.py`.

## Constraints
- You wrote neither T2 nor T5, and you take neither T6 nor T7.
- **By hand, from the events.** For each case: write its instants from the log, not from the label; decide from the model's text whether every, some or no admissible order is a run; for a deviating case, whether some order is the beginning of a run. A label tells you where to look and nothing else.
- **A verdict for:** every case with a label, and every case in which two different activities share an instant. No other case gets one.
- **Per case:** the verdict; for undetermined the reason, which here can only be `order`; for deviating the mark; and the reasoning in two or three sentences that name the steps and the rule. These are the members `verdict`, `reason`, `may_be_incomplete` and `why` of the plan's format; a member that does not apply is null.
- Not every change is a violation. A changed case can be conforming, and an unchanged one undetermined.
- Do not give deviations or costs. The fixtures of T2 pin those.
- If a case would need the reason `limit`, or you cannot decide a case from the model's text, stop and report it.

## Acceptance evidence
- Per scenario, a table in the handoff: cases with a label, cases with a shared instant, and the number of verdicts per class of the plan's section 5. Every class that can occur in the scenario occurs; a missing one is reported to the coordinator for T3.
- Every labelled case and every case with a shared instant has exactly one verdict; no other case has one.
- `make check` passes: no test changes with this task.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`. The branch is merged after T7 is handed over.

## Escalate when
- The model's text allows two readings of a case.
- A label does not match the events.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier medium; the role of this spec, then the Claude independent-reviewer; Codex not needed; no skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit.

From the review of T3 (coordinator, 2026-12-24): the order of a case's steps is read from the timestamps, never from the lines of the file. The generator also writes some records out of time order, and in a changed case that written disorder can differ from the clean log's without a label saying so. It changes no instant.

Placement: this machine (local), set up on this machine.
