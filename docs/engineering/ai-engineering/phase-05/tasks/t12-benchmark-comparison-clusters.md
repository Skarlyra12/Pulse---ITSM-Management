Benchmark comparisons and clusters and confirm their limits

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
The budgets for comparisons, clusters, filtered rankings and differences are measured with the approved method, and reported as they are.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T11 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0041, ADR-0042, ADR-0040. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/plan.md`, section 8.
2. Your report and script from T7 (`phase-05-variants.md` in `docs/benchmarks/`).

## May edit
- `scripts/*`, only `benchmark_variants.py`
- `docs/benchmarks/*`, only `phase-05-variants.md`
- `docs/benchmarks/*`, only `phase-05-variants.json`
- `docs/operations/resource-budget.md`: a section for variants jobs, from the measurements of T7 and T12

## Must not edit
Product code and its settings. Budgets and limits. The results of T7, except to add a rerun beside them.

## Constraints
- You did not write T8 to T11.
- **The owner runs the script,** as in T7.
- The script also records `EXPLAIN (ANALYZE, BUFFERS)` of the filtered ranking and of one side's cases.
- Logs: ITSM and high cardinality at one million events, dates only, the log that uses up the limit on compared steps, and 1,000 variants of 200 steps.
- Rerun the grouping of the ITSM log at one million events, to show that T8 to T11 did not change it (equal checksum).
- **Do not optimise anything.**

## Acceptance evidence
- The same kind of report as T7, for: comparison (two halves), clustering, a page of the filtered ranking with a period and with a first step, each case list of a comparison, clusters, members, excluded, and a difference.
- The number of undetermined, unchecked and unsure variants for the date-only log, the time per compared step, and the time of the distances alone at both budgets (42 s was measured in planning).
- The statement that 5,000,000 compared steps and 1,000 variants of 200 steps are confirmed, or are not.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A result is material (plan, section 8). Hand over what you have and stop; the owner decides.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: medium. Roles: engineer, independent-reviewer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
