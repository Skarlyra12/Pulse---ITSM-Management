# Phase 05: owner decisions

## G0: approved with refinements (owner, 2026-12-21)

The owner approved the [G0 brief](g0-brief.md) at `eca8e42` with these refinements, and authorized
**G1 planning only**. No implementation.

| # | Decision | Refinement |
| --- | --- | --- |
| D1 | Approved | Keep the recorded source order, show temporal ambiguity, classify uncertain comparisons as undetermined |
| D2 | Approved | Define completed activities explicitly. Account for logs without lifecycle values. Keep repeated activities and rework. Report exclusions and their effect on denominators |
| D3 | Nine tables, in principle | Justify every table, relationship, index, retention policy and immutable identity at G1. Additive migrations only |
| D4 | Approved | Period, first activity and last activity only, within one dataset. Define canonical serialization and boundaries |
| D5 | Approved | Cases belong to the period they start in. Define case start, time zones and interval boundaries |
| D6 | Approved | Documented edit distance, default threshold one operation, a swap counts as two. Deterministic clusters around representatives. Never imply that every pair in a cluster is within the threshold |
| D7 | Approved as initial limits | Validate one million events and 1,000 clustered variants before relying on them. Budgets for memory, sequence length, runtime and storage. Name the variants left out of clustering |
| D8 | Approved | Record the extra copy of the job code in TB-13, and plan its extraction before Phase 06 |
| D9 | Approved | TB-18 and TB-20 only as far as this phase's cursors and accessibility need |
| D10 | Approved | G1 and G2 stay owner gates. A benchmark that meets its budgets needs no separate approval. Stop for material failures or deviations |
| D11 | Approved | Demo visitors only read prepared results. Cleanup stays with TB-06 |

Also required at G1: four proposed ADRs, the complete package listed in the owner's message, and a
final independent review of the whole package, including the changes since G0.
