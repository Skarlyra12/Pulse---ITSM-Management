Review the integrated Phase 06 branch independently

## Role
independent-reviewer. Read `.claude/agents/independent-reviewer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Opus, high effort.

## Goal
The phase-gate review (G2): one verdict on the whole branch, from the specs, the committed diff and the decision records, never from the implementers' conversations.

Critical: yes

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T13 and T14 are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0044, ADR-0045, ADR-0046, ADR-0012, ADR-0014, ADR-0039, ADR-0040, ADR-0043. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/plan.md`, `docs/engineering/ai-engineering/phase-06/data-and-api.md`, `docs/engineering/ai-engineering/phase-06/interface.md`, `docs/engineering/ai-engineering/phase-06/budgets.md`, and the specs in `docs/engineering/ai-engineering/phase-06/tasks/`.
2. `docs/engineering/ai-engineering/phase-06/g0-decision.md` and the owner's G1 decision.
3. The diff of the phase, `git diff 43b7359...HEAD` (the phase base), and its merge commits.
4. The gate table that T14 wrote in the evidence folder of this phase, and the benchmark report: you run no suite.
5. `docs/engineering/ai-engineering/templates/review-report.md`.

## May edit
Nothing. Your report is the body of your `worker_done`, or your final message as a subagent.

## Must not edit
Every file and every branch.

## Constraints
- In this order. **Correctness:** the engine against the ADR text, on cases that the fixtures do not cover. Work at least three out by hand: a form with several admissible orders of which some fit; a deviating form with two equally short alignments; a form at a budget's boundary.
- **Claims:** no text, field or number says more than a record allows. An undetermined case is never conforming. A deviation is never shown as the only explanation. A figure never appears without its two whole numbers, and never for an empty population. "May be incomplete" is never dropped from a count of deviating cases.
- **The exit criterion:** the three tests compare sets with sets, the hand verdicts were written before the engine and never changed to match it, and every class of the plan's section 5 occurs. Read the history of the verdict files.
- **Independence:** the handoffs of T4, T5, T6 and T7 state what was not opened; the merge order of the plan was kept; the reference shares no code or structure with the engine.
- **Traceability:** pick five numbers on five pages and follow each to events in the code.
- **Decisions:** the G0 and G1 decisions are met; accepted ADRs are unchanged; migrations are additive; nothing but the event positions of deviation rows follows the written order of same-instant events.
- **Evidence:** tests would fail if the change were wrong. Benchmarks followed the method.
- **Scope:** nothing outside the plan. Findings have a severity, evidence and a scenario.

## Acceptance evidence
- A report in the template's format with a verdict, the commit you reviewed, and what you could not verify.

## Deliverable
The report. No commit.

## Escalate when
- A record contradicts another, or the plan.
- A hand verdict was changed after the engine existed.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-25: tier critical (declared in the spec; governed by architecture decisions); the Claude independent-reviewer, read-only. The script marks a Codex review as due for this tier; Codex stays deferred by the owner. No skill; retrieval off (this spec names its ADRs). The reviewer runs no suite: the gates are the qa-engineer's, in the gate table.

Started after T13 (rounds 1 to 3, first part) and T14 part A were merged. Not there yet when the review starts, and to be reported as not run: the benchmark report, `make e2e`, and the migration of the shared database (the owner's windows). "Accepted ADRs are unchanged" meets two kinds of change, both to be judged and both for the owner at G2: the blocks headed "Made exact", which settle a reading without changing a decision, and the amendment of 2026-12-25 to ADR-0044 (rule 11 also bounds the size of one expression), which changes which documents are accepted and was made under the owner's instruction of that day to correct material resource-exhaustion blockers.

Placement: this machine (local), set up on this machine.
