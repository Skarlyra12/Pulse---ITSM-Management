Write the documents of the phase as built: threat model, module map, glossary and operations notes

## Role
architect. Read `.claude/agents/architect.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
The threat model, the module map, the glossary, the dataset strategy and the operations notes describe conformance checking as it was built, each claim with its test or measurement.

Critical: yes

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T11 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0044, ADR-0045, ADR-0046, ADR-0013. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. "Threats and controls" in ADR-0044 (the import) and in ADR-0046 (the check and its results): the two halves of the proposed entry.
2. `docs/security/threat-model.md`, B11: the form of an as-built entry, with a test named for every control.
3. The handoffs of T9, T10a, T10b and T11, and `docs/benchmarks/` for the measured values.
4. `docs/engineering/ai-engineering/phase-06/plan.md`, sections 12 and 14.

## May edit
- `docs/security/threat-model.md`: a new section B12, the scope line and the diagram if a boundary is added
- `docs/architecture/domain-modules.md`: Conformance Checking as built
- `docs/architecture/glossary.md`: the entries of the section "Conformance", from planned to built
- `docs/architecture/synthetic-dataset-strategy.md`: the noisy datasets as they are
- `docs/operations/resource-budget.md`: after T11's lines, what a conformance job adds to the worker's sizing
- `docs/engineering/exceptions-and-release-blockers.md`: the new paths in the scope of RB-8
- `docs/engineering/technical-backlog.md`: the new lists in TB-22 and the new results in TB-06. **Not the row for what G1 deferred:** the coordinator adds that row when the owner decides G1, and this task leaves it as it is
- `docs/roadmap.md`: the Phase 06 section only, and only the sentence on what was deferred, if the coordinator's record of G1 has not already made it final

## Must not edit
Accepted and proposed ADRs. Product code. The roadmap's status table and every other phase.

## Constraints
- **As built, not as planned.** A control is *Implemented* only with the name of a test that exists; otherwise it is *Planned* with its phase, or *Accepted* with the reason.
- State what is not covered: no rate limit, no bound in bytes, no retention, and what the benchmark did not measure.
- Every number comes from the benchmark report or a handoff, with its source.
- If the code differs from an ADR, do not smooth it over: report it to the coordinator.

## Acceptance evidence
- Every control of B12 names a test, and the test exists (`git grep` of each name in the handoff).
- `python3 -I scripts/check_agent_config.py` reports "consistent".
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A control of the proposed entry was not built.
- The code and an ADR disagree.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier critical (the threat model; declared); architect, the Claude independent-reviewer, the security-auditor (T15 audits the phase and reads B12) and QA (T14). The script marks a Codex review as due for this tier; Codex stays deferred by the owner, so the Claude independent-reviewer reviews it. No skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit.

Two differences from the text above (coordinator, 2026-12-24):

- **It starts before the benchmark has run**, so that the documents do not wait for the owner's terminal. Every place that needs a benchmark number says that it is not measured yet; `docs/operations/resource-budget.md` waits for a short second round after the run. Three decisions that are open with the owner (the size of one built state, a budget on deviation rows, frame locals in the JSON log) are written as open residual risks, as built today.
- **More rows are opened for it:** in the technical backlog, the conformance lists in the scope of TB-23 and new rows after TB-30 for findings of the tasks and their reviews; the line of the dataset strategy that still says "planned"; and in the budgets document, section 1, the block count of the order-to-cash model, corrected to the committed file (17). No limit, budget or target changes.

Placement: this machine (local), set up on this machine.
