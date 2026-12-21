# Variant fixtures

Small event logs whose variant groupings, comparisons and clusters were **calculated by
hand** (Phase 05), written in `expected.json` before any engine existed. They are the ground
truth for the variant engines (ADR-0039, ADR-0041, ADR-0042). Their plan is in
[`docs/engineering/ai-engineering/phase-05/plan.md`](../../../docs/engineering/ai-engineering/phase-05/plan.md);
`docs/engineering/ai-engineering/phase-05/evidence/g1_spec_check.py` checks the records.

| Fixture | Covers |
| --- | --- |
| `ranking-and-ties` | Ranking, ties, prefixes and byte order, in a log without lifecycle values |
| `steps-and-lifecycle` | What is a step: bare events, matched, unmatched, overlapping and interrupted lifecycles, activities that never complete |
| `rework` | Loops and repetitions stay visible, and are one operation apart |
| `same-instant` | Order-dependent cases, and order-compatible pairs, which are not transitive |
| `one-order-one-form` | Repeated steps of one activity at one instant are not order-dependent |
| `filters` | Period boundaries, a start before the first step, offsets, a last step the log did not order |
| `comparisons` | Two adjoining days: common, new, disappeared, undetermined in both directions, a borderline case, the limit on checks |
| `common-by-order` | Common through order alone is marked unsure |
| `could-be-several` | One matching form in two variants: the lowest number is named |
| `first-candidate-fails` | A form whose first candidate does not fit and whose second does |
| `two-candidates` | Two matching forms; a variant with two forms whose checks can stop halfway |
| `undetermined-per-case` | One variant holding a case that order explains and one that it does not |
| `one-left` | One variant left after the budgets: nothing to compare it with |
| `clusters` | Nearest representative, ties, members two operations apart, a swap, both budgets, the differences |
| `all-distinct` | Every case its own variant: a clustering with nothing left to group |

`events.csv` has the columns `case_id,activity,timestamp,lifecycle`. `expected.json` holds
the description and the expected values, which only a reviewed change of the records may
alter.
