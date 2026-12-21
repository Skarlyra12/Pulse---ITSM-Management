# Phase 05: the owner's G1 decision

- Decision: **G1 approved** by the owner, 2026-12-21, in writing. The package at `78bc990` is the implementation baseline.
- Recorded by the coordinator on `phase-05/variant-explorer`, before any task started. It binds every task.

## Decisions

| # | Decision | Conditions of the owner |
| --- | --- | --- |
| G1-1 to G1-6 | Approved as proposed | |
| G1-7 shared stack | Approved with safeguards | Test the migrations on an isolated database first, upgrade and downgrade. **Before the existing local development database is migrated, make a backup and prove that it can be restored.** Keep all existing data. `make up` and `make e2e` are authorized under these conditions. No destructive command, no volume deletion |
| G1-8 common variants | Approved with a refinement | They stay *common*. Unsure ones are kept apart from certain ones, and reported with counts of their own. The recorded order is never presented as proven. New and disappeared stay conservative. Class totals and denominators are verified. Logs with coarse clocks and same-instant events are tested |
| G1-9 benchmarks | Approved | Use the existing authorized execution paths, no sandbox change. If only the owner can run them, give exact commands and the evidence to expect at T7 and T12. Results within budget need no further approval. Stop for a material miss or a deviation |
| G1-10 codebase map | Approved | Refreshed when the phase is complete |

**How G1-8 is applied.** `common_unsure` gives the variants *and* the cases of each side
([ADR-0041](../../../adr/0041-case-filters-and-stored-variant-comparisons.md), [contracts](data-and-api.md)). The page states
certain and unsure common variants as two numbers. T10, T14 and T17 have the extra tests.

## Execution

- All 20 tasks, in the order of the [plan](plan.md), starting with T2 and T5. Opus at high effort for the three engines and the final
  review, Sonnet for everything else.
- **Quality:** the fifteen fixtures; all four records validated; determinism; one million events and 1,000 variants; high cardinality and
  long sequences; constraints and triggers tested directly; contracts generated and checked; interface fields tested against recorded
  answers; regression, mutation, integration, accessibility, security, production build and end-to-end checks. No two test runs on a shared
  database at once.
- **Governance:** the framework stays as it is. No retrieval experiment, Codex or paid API. No change to GhostShift. No deletion of
  unverified worktrees or databases. No push and no remote merge. Phase 06 does not start.
- **Stop only for:** a material architectural deviation; a benchmark outside its budget; a security or data-integrity blocker; an owner action
  that no authorized path can do; the final G2 review.

## Orca gate exception

The owner allowed one administrative resolution of an existing G1 gate in Orca, after checking its Run and gate IDs. On 2026-12-21
Orca had no Run for Phase 05 and so no such gate (`orca orchestration run-list`). **The exception was not used.** None was created
only to be resolved: this document is the record of G1. No agent resolves any later gate.
