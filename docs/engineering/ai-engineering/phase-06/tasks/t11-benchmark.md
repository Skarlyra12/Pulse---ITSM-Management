Benchmark conformance checks and confirm the limits and budgets

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
Every target of the budgets document is measured with the approved method, and the result is reported as it is: met, recorded with a proposed value, or material.

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T10b is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0046, ADR-0044, ADR-0022. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/budgets.md`, whole: the limits, the budgets, the logs and targets of section 5, and section 6.
2. `docs/engineering/ai-engineering/phase-06/plan.md`, section 9: method, who runs it, and what happens with a result.
3. `scripts/benchmark_variants.py` and `docs/benchmarks/phase-05-variants.md`: the pattern, and how peak memory is read (TB-24).
4. `docs/operations/resource-budget.md`.

## May edit
- `scripts/`: only the new file benchmark_conformance.py
- `docs/benchmarks/`: only the new files phase-06-conformance.md and phase-06-conformance.json
- `docs/operations/resource-budget.md`: the lines for conformance checks

## Must not edit
Product code and its settings. Limits, budgets and targets. The Makefile and everything under `scripts/stack/`.

## Constraints
- You wrote none of T6, T7, T10a and T10b.
- **You write the script and the owner runs it** in their own terminal (plan, section 9). Hand over the exact commands: first a short trial on one small log, then the full run. No make target, stack script or permission is added.
- The logs are those of the budgets document, section 5, generated with the noisy generator of T3, **at the rate that each row of that section names**: 0.2 a case, the rate of the committed noisy datasets, for the two logs "with changes"; every case changed for the onboarding log; no change for the ITSM log with dates only. No planted change. Record the seed, the rate and SHA-256 of each.
- Also measure: the import of a model at each limit of section 2, accepted and refused, with the documents of both tables of the budgets' section 1 and one that sits at both limits of rule 11, **and the time of another request to the API while each import runs**. **Among them, by name: 13 single activities in parallel followed by a sequence of 980 others**, which is accepted with 9,172 built states and 54,228 transitions and is the document that an engine trying every activity builds in seconds; report its time and say whether it is within the 2 s. Also: the largest ratio of built states to states that any model shows; the number of forms, pairs and deviation rows of each log; the nodes that a canonical alignment takes against its size; how often a form's deviations are not listed; that the lease is renewed inside one long form.
- Throwaway databases only. Remove only the ones that this script created.
- Measure with nothing else running on the machine. Report a disturbed run and repeat it, and keep both in the raw report.
- The script also records `EXPLAIN (ANALYZE, BUFFERS)` of the list of forms, the cases of a verdict, the cases behind an activity's count, the one case read by its ID and the cases with events that are not steps.
- **Do not optimise anything.** Slow stages go into the report with their share of the time.

## Acceptance evidence
- The report gives, per log: stages, end to end, peak memory, sizes of each table and index, and page times of every list (first and middle page); all three runs, with the statistic that the plan names; equal checksums.
- One table of targets with *met*, *recorded* with the proposed value, or *material*.
- The statement, for each limit and budget of the budgets document, that it is confirmed, or which value the measurement supports.
- No case of a scenario log is undetermined for `limit`.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A result is material (plan, section 9). Hand over what you have and stop; the owner decides.
- The method cannot be followed on this machine.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier medium (governed by architecture decisions); engineer and the Claude independent-reviewer; Codex not needed; no skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit. A new worker session, which wrote none of T6, T7, T10a and T10b.

From the tasks before this one (coordinator, 2026-12-24), measured and reported as built, none of them fixed here:

- The size of one built state: a parallel block of n branches that each begin with the same activity, for n = 8 to 11, each in a subprocess with a time limit. Not n of 12 or more (0.8 to 1.2 GiB measured at 12).
- The deviation rows of each log: their number, the memory peak of the stage that builds them, the time of the stage that writes them, and the size of their table.
- One long alignment: the most expensive of each log, and one form that just fits the default alignment budget of one form and one that just does not; the lease renewed meanwhile.
- The size in bytes of every page that is timed, and the plans of the lists narrowed by reason, limit scope, the incomplete mark and not listed.

The report is written by the script from the owner's run and committed after it, in a second round. No report is committed before the run.

Placement: this machine (local), set up on this machine.
