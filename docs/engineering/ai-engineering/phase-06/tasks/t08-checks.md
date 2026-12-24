Check the engine against the reference, the fixtures and the hand verdicts

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
The engine is accepted or refused on evidence: it agrees with the independent reference on random inputs, with every fixture, and with the hand verdicts of the three noisy logs.

Critical: yes

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T7 is handed over and T4, T5 and T7 are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0044, ADR-0045, ADR-0046, ADR-0039. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/plan.md`, sections 5, 7 and 8.
2. The reference and its tests in `apps/api/tests/unit/`, the fixtures, the three models, the noisy logs with labels and verdicts.
3. `apps/api/tests/unit/test_variants_grouping_reference.py`: how a check against a reference is written here.
4. `apps/api/src/pulse/synthetic/generating_models.py`.

## May edit
- `apps/api/tests/unit/`: only the new file test_conformance_checks.py

## Must not edit
Product code, the reference, every fixture, label and verdict.

## Constraints
- You wrote T5. You did not write T2, T4, T6 or T7.
- **Against the reference (AC-10):** random small models and forms with fixed seeds, built by this test: the verdict, the reason, the mark, the cost and the canonical alignment are equal. Models with every kind of block, an activity in several blocks, and instants of several activities.
- **The scenario models:** the three documents of T3 have 9, 8 and 21 states and shortest runs of 5, 3 and 8 steps (ADR-0044); the starts, ends and pairs of each document's runs equal those of the committed generating model, with the start event of "Pick goods" left out for order-to-cash. A document with other numbers has other runs than the record measured: report it.
- **The clean logs (AC-2):** ITSM 70 conforming and 30 undetermined for order; the other two 100 conforming; no deviating case. If G1 changed a decision that these numbers rest on, the expected numbers are those of the G1 decision.
- **The noisy logs (AC-1), at the level of the engine:** the deviating cases, their marks and the undetermined cases equal the hand verdicts, set against set; every case without a verdict is conforming; none is undetermined for `limit`; every case with a label or a shared instant has a verdict; every class of the plan's section 5 occurs.
- **Reconciliation with variants:** the forms equal what the variants engine gives for the same events.
- **A failing check is a finding, not a fix.** Describe the case in terms of the ADR: the model, the instants, the two answers. Send it to the coordinator. Do not show the reference or the reasoning of a verdict to the engine's author, and do not change either side.

## Acceptance evidence
- `test_conformance_checks.py` passes, or each failure is reported as a case with both answers.
- A table in the handoff: what was compared, how many inputs, how many differences.
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`. The engine counts as accepted when this report says so.

## Escalate when
- The reference and the engine differ and the ADR text allows both.
- A hand verdict and the engine differ: the architect works the case out from the ADR; nobody changes their own side to agree.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier critical (declared); this task is itself the QA of the engine, done by the author of the reference; the Claude independent-reviewer reviewed T6 and T7, and T16 reviews the branch. The script marks a Codex review as due for this tier; Codex stays deferred by the owner. No skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit.

Started from `0079711`, the merge of T7, T4 and T5, on which `make check` passed (1,766 API tests, 370 web tests, 15 import contracts). It runs in the session that wrote T5, at that session's high effort.

Placement: this machine (local), set up on this machine.
