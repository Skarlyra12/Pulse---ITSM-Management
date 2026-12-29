Write the independent reference for conformance

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
A slow, plain implementation of ADR-0044's runs and ADR-0045's verdicts, marks, costs and canonical alignments exists, written from the ADR text alone, and reproduces every fixture.

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T2 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0044, ADR-0045, ADR-0039. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. The fixtures of T2 under `datasets/synthetic/`, with their README.
2. `apps/api/tests/unit/variants_reference.py`: how a reference is laid out here, and how slow it may be.
3. `docs/engineering/ai-engineering/phase-06/plan.md`, section 8.

## May edit
- `apps/api/tests/unit/`: only the new files conformance_reference.py and test_conformance_reference.py

## Must not edit
Every expected value of a fixture. Product code. Every other test.

**Do not open** the new module's engine folder under `apps/api/src/pulse/modules/`, the verdict files of the noisy datasets, or any of the four evidence scripts of this phase: `docs/engineering/ai-engineering/phase-06/evidence/g0_measurements.py`, `docs/engineering/ai-engineering/phase-06/evidence/g1_measurements.py`, `docs/engineering/ai-engineering/phase-06/evidence/g1_corrections.py` and `docs/engineering/ai-engineering/phase-06/evidence/g1_import_bound.py`.

## Constraints
- You wrote neither T2 nor T4, and you take neither T6 nor T7. You take T8 after this task is handed over.
- Standard library only. Clarity before speed: it is run on small inputs.
- **By definition, not by a clever walk.** List the runs of a model up to a length that the input needs; list every admissible order of a form; a verdict is "all", "none" or "some" of those orders; the mark asks whether some order is the beginning of a run; the cost is the least number of insertions and deletions between an admissible order and a run; the canonical alignment is the first, in ADR-0045's order of moves, among every alignment of that cost.
- It reads valid documents only. The refusal rules of ADR-0044 are the engine's to prove, against the fixtures.
- It has no budgets. It also gives the states and the shortest run of a model, by its own method.
- It refuses an input that is too large for it, with a clear message, instead of running for minutes.
- **If the fixtures and your reading of the ADR disagree, stop and report the case in terms of the ADR.** Do not change a fixture, and do not bend the reference to it.

## Acceptance evidence
- `test_conformance_reference.py`: every fixture of T2, the five worked examples of ADR-0045 among them, for models (states, shortest run) and for logs (verdict, reason, mark, cost, canonical alignment, both fitness figures).
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`. The branch is merged after T7 is handed over.

## Escalate when
- A rule of an ADR gives two possible results.
- A fixture cannot be reproduced.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier medium; the role of this spec, then the Claude independent-reviewer; Codex not needed; no skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit.

Placement: this machine (local), set up on this machine.
