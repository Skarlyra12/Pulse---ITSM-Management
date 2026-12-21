Benchmark the grouping and confirm its event limit

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
The budgets for groupings are measured with the approved method, and the result is reported as it is: met, over by at most 10%, or material.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T6 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0040, ADR-0022. Read each whole.

1. `docs/engineering/ai-engineering/phase-05/plan.md`, section 8: method, logs, budgets and what happens with a result.
2. `scripts/benchmark_analytics.py` and `docs/benchmarks/phase-04-analytics.md`: the pattern.
3. `docs/operations/resource-budget.md` (read only; T16 updates it).

## May edit
- `scripts/*`, only `benchmark_variants.py`
- `docs/benchmarks/*`, only `phase-05-variants.md`
- `docs/benchmarks/*`, only `phase-05-variants.json`

## Must not edit
Product code and its settings. Budgets and limits.

## Constraints
- You did not write T4 or T6.
- Throwaway databases only. Remove only the ones that this script created.
- Measure with nothing else running on the machine. Report a disturbed run and repeat it, and keep both in the raw report.
- Logs for this task: ITSM at the three sizes, order-to-cash, high cardinality, dates only, long names. Record the seed and SHA-256 of each.
- **Do not optimise anything.** Slow stages go into the report with their share of the time.

## Acceptance evidence
- The report gives, per log: stages, end to end, peak memory, sizes of each table and index, and page times of the ranking (first and middle page), a variant's cases and the case list; median and range of three runs; equal checksums.
- One table of budgets with *met*, *over by n%* or *material*.
- The statement that one million events is confirmed, or is not.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A result is material (plan, section 8). Hand over what you have and stop; the owner decides.
- The method cannot be followed on this machine.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: medium. Roles: engineer, independent-reviewer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
