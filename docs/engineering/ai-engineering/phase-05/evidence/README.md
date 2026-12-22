# Phase 05: measurements for the design

Made on 2026-12-21 on synthetic data only: sections 1 and 2 for the [G0 brief](../g0-brief.md),
sections 3 and 4 for the [G1 plan](../plan.md). They inform a design; they are not benchmarks of a
product. Single runs on one machine (Apple M5, 16 GiB), so read the times as orders of magnitude.

## 1. Sequences, ties, distances and clusters

[`g0_measurements.py`](g0_measurements.py) uses the standard library, the committed datasets and the
project's seeded generator. Every count is reproducible; the times are not. Its output:

```text
1. itsm-tiny: the variant count depends on the same-instant rule
   source order: 3 variants; no order inside an instant: 4 variants
   order-dependent cases: ['INC-1']
2. What counts as a step (100 cases each)
   itsm-small        variants [9, 9, 9], order-dependent cases 30
   o2c-small         variants [5, 5, 5], order-dependent cases 0
   onboarding-small  variants [36, 36, 36], order-dependent cases 0
3. Scale
   itsm               84,739 events, 15,000 cases:    24 variants,     3 cover 80%,     5 occur once, longest 13 steps
   o2c               109,118 events, 15,000 cases:    13 variants,     2 cover 80%,     2 occur once, longest 13 steps
   onboarding         81,715 events, 10,000 cases:   179 variants,    26 cover 80%,    60 occur once, longest 13 steps
   high-cardinality   50,471 events,  5,000 cases: 5,000 variants, 4,000 cover 80%, 5,000 occur once, longest 49 steps
4. Coarse clocks (2,000 cases): variants with the source order as written, with a
   shuffled source order, sorted by name, and with no order inside an instant
   itsm       second order-dependent cases  30%:   16   26   30   30
   itsm       hour   order-dependent cases 100%:   23  154   56   93
   itsm       day    order-dependent cases 100%:   33  587   60   72
   onboarding second order-dependent cases   0%:   99   99   99   99
   onboarding hour   order-dependent cases  16%:   99  102  103  185
   onboarding day    order-dependent cases 100%:  125  772  316  543
5. The second 1,000 cases exported with another same-instant order: variants missing
   from the first 1,000. (a) rule: same instants; (b) rule: one order fits both
   itsm       second truly new   0, reported   9; (a) new   1, of them false   1, truly new hidden  0; (b) new   0, of them false   0, truly new hidden  0
   itsm       hour   truly new   2, reported 106; (a) new  21, of them false  20, truly new hidden  1; (b) new   0, of them false   0, truly new hidden  2
   itsm       day    truly new   3, reported 352; (a) new  20, of them false  19, truly new hidden  2; (b) new   0, of them false   0, truly new hidden  3
   onboarding second truly new  14, reported  14; (a) new  14, of them false   0, truly new hidden  0; (b) new  14, of them false   0, truly new hidden  0
   onboarding hour   truly new  14, reported  16; (a) new  16, of them false   2, truly new hidden  0; (b) new  12, of them false   0, truly new hidden  2
   onboarding day    truly new  28, reported 461; (a) new 143, of them false 127, truly new hidden 13; (b) new   0, of them false   0, truly new hidden 28
   itsm-tiny, INC-1 written the other way: (a) False, (b) True
6. Clusters: around a representative, or by linkage; and the widest distance inside
   itsm       1 edit(s),  24 variants:   8 clusters (widest 2); linkage   3 (widest 6)
   itsm       2 edit(s),  24 variants:   5 clusters (widest 3); linkage   1 (widest 8)
   o2c        1 edit(s),  13 variants:   7 clusters (widest 2); linkage   2 (widest 8)
   o2c        2 edit(s),  13 variants:   4 clusters (widest 4); linkage   2 (widest 8)
   onboarding 1 edit(s), 179 variants:  97 clusters (widest 2); linkage  18 (widest 6)
   onboarding 2 edit(s), 179 variants:  28 clusters (widest 4); linkage   1 (widest 8)
7. Cost
   1,000 distinct variants, all pairs: 0.30 s (213808 distances after the length check)
   one distance,   10 steps: 1.5 us
   one distance,   50 steps: 17.0 us
   one distance,  200 steps: 80.1 us
   one distance, 1000 steps: 634.6 us
8. Cost of asking whether one order fits two cases
     10 steps,    1 at one instant:    16.0 us, 1.60 us a step
     10 steps,   10 at one instant:    13.6 us, 1.36 us a step
    200 steps,    1 at one instant:   308.5 us, 1.54 us a step
    200 steps,   20 at one instant:   311.8 us, 1.56 us a step
   1000 steps, 1000 at one instant:  1756.1 us, 1.76 us a step
   onboarding with dates only, every pair with the same steps: 76,123 checks, 620,843 steps
```

**Reading section 5.** The second 1,000 cases were exported with their same-instant events in another
order. "Truly new" are the variants that were already missing from the first 1,000 cases before that,
and "reported" is what a plain comparison then calls new. Rule (a) only recognises a case with exactly the
same instants on the other side. Rule (b), the one the brief proposes, asks whether *some* order
fits both cases. "False" counts the variants still called new without holding one truly new case;
"hidden" counts the truly new variants that the rule calls undetermined. The script also checks the
fast test behind (b) against the slow definition, trying every order, on 4,000 random pairs.

**Limits of these numbers**

- The generator writes same-instant events in a meaningful order, so "truly new" is a fair
  reference here. A real log offers none.
- Two logs, one seed, one split: they show how the rules behave, not how often. Only the onboarding log
  by the hour has ties and truly new variants that an order-aware rule can confirm.
- The clusters in section 6 join the *first* representative within the limit. The brief proposes
  the *nearest*, which changes some memberships but not the guarantee.
- The scenarios have no unmatched or overlapping steps, so section 2 cannot separate the
  definitions of a step. Paired executions were not measured.
- The 0.3 s of section 7 is for short sequences (up to 49 steps). At 200 steps a distance takes about
  50 times longer than at 10, which puts 1,000 variants of 200 steps near 42 s.

## 2. Ranking on request, in SQL

Read-only `EXPLAIN (ANALYZE)` on existing synthetic benchmark datasets in the local PostgreSQL 18:

```sql
SELECT seq, count(*) FROM (
  SELECT case_id, string_agg(activity, chr(31) ORDER BY timestamp, source_sequence) AS seq
  FROM event
  WHERE dataset_id = :dataset AND (lifecycle IS NULL OR lifecycle = 'complete')
  GROUP BY case_id
) s GROUP BY seq ORDER BY 2 DESC, 1 LIMIT 100;
```

| Dataset | Events | Cases | Distinct sequences | Execution |
| --- | --- | --- | --- | --- |
| `bench-render-stress-2000x80000` | 1,000,000 | 100,000 | 100,000 | 753 ms |
| `bench-render-staged-500x2000` | 140,364 | 12,000 | 11,998 | 52 ms |

The larger log is stored in case order and was read through the trace index. A log stored in time
order, or not yet in memory, would be slower; that was not measured.

A two-sided count (`count(*) FILTER`) over 200,000 generated rows, the shape of a comparison over
stored cases, took 18 ms for 25 groups and 55 ms for 200,000 groups. It read generated numbers, not
a table, so a real one will be slower.

## 3. The specification against hand calculations (G1)

[`g1_spec_check.py`](g1_spec_check.py) is a slow, literal reading of ADR-0039 to ADR-0042: it tries every
order inside every instant, and uses the textbook distance. It does two things in under a second:

- **It compares itself with the fifteen hand-calculated [fixtures](../../../../../datasets/synthetic/variant-fixtures/).** Their expected values were
  written first, from the text of the records.
- **It tests the general claims of the records on 1,500 random logs:** the linear walk agrees with the
  definition and is symmetric; filters do not depend on the order inside an instant; a variant is
  one-sided exactly when it holds a case nothing explains, and otherwise names one that explains it; the
  rows of a comparison add up and follow its order; no count differs between two written orders
  by more than its side's order-dependent cases (against the *true* order, the borderline cases count too: ADR-0041,
  corrected on 2026-12-22); swapping the sides mirrors a comparison, and a filter against itself shows
  no difference; a limit only turns answers into "not checked"; a cluster keeps its guarantee; a
  difference has as many changes as the distance.

What the check and the independent review of this package found in the records, all corrected:

| Found | Kind |
| --- | --- |
| Two expected results were wrong: a borderline case not counted, and a variant called one-sided although a case on the other side could explain it | Mistakes in the hand calculation |
| ADR-0041 did not say which variant is named when several hold a case of the matching form, nor that it can be the variant itself | Gaps in the record. Both now have a rule and a fixture |
| ADR-0039 gave two forms to cases that differ only in repeating one activity at one instant. The stored rows cannot tell them apart, and the limit on checks would have counted them twice | A gap between two records. One form now for cases that are not order-dependent, with a fixture |
| ADR-0041 did not say that a repeated check is charged again, that using the limit up exactly does not reach it, or what "neither" counts. ADR-0042 could leave one variant unnamed | Found in review: the check had settled these silently. The records now say it, with fixtures |
| "New" could describe a variant that ran in A's period and was only filtered out | Found in review. ADR-0041 now also requires the same step conditions |
| Calling a variant "in both" could rest on order alone, and the first rule for marking that was wrong when the sides share cases | Found in review. The mark now has a meaning, a rule, a fixture, and a check of one against the other |

`--measure` adds the clusters of section 1 under the final rule (nearest representative). The numbers of
clusters are the same as above, and the widest pairs too. A threshold of 3 gives 3, 3 and 12 clusters, with widest
pairs of 4, 5 and 6. **Clustering at both budgets** (1,000 variants of 200 steps, nothing alike) took 42 s.

It also counts the *unsure* common variants (ADR-0041) for two halves of 1,000 cases, with the second half as exported and
in another same-instant order. The halves share no case, so a variant is unsure when one side has it only in
order-dependent cases:

| Clock | ITSM, same export | ITSM, other order | Onboarding, same export | Onboarding, other order |
| --- | --- | --- | --- | --- |
| Seconds | 0 of 14 | 0 of 14 | 0 of 66 | 0 of 66 |
| Hours | 17 of 17 | 12 of 12 | 6 of 66 | 5 of 65 |
| Dates only | 23 of 23 | 10 of 10 | 65 of 65 | 55 of 55 |

## 4. Tables and indexes (G1)

Temporary tables with generated rows of the planned shape, in the local PostgreSQL 18. They were
analysed, warm in memory, and vanished with the session. They test the *shape* of a design, so the
benchmark of the real tables decides (plan, section 8).

| Table and shape | Rows | Size | Observation |
| --- | --- | --- | --- |
| `variant_case`, ITSM | 175,439 | 33 MB: heap 16, primary key 8.5, variant index 8.5 | A variant's cases: 0.06 ms with the variant index, 6.7 ms without. **Kept** |
| the same, index on case start | | 7 MB more | A period filter: 0.6 ms with it, 6.5 ms without. **Left out** |
| the same, ranking filtered to half of the log | | | 11 ms |
| `variant_case`, nearly all distinct | 98,040 | 18 MB | |
| `variant`, nearly all distinct, 10 steps each | 98,040 | 28 MB with an index on a variant UUID (4.8 MB) | Nothing in scope reads that UUID. **Left out** |
| Filtered ranking, nearly all distinct | | | 17 ms; 31 ms with `starts_with` |
| `variant_comparison_item`, nearly all distinct | 98,040 | 19 MB with an index on the class (3.9 MB) | A class filter: 2.3 ms without that index. **Left out** |
| `variant_cluster_member`, three thresholds | 3,000 | 0.35 MB | |

## 5. Reading peak memory on Linux (T7)

The first round of the [grouping benchmark](../../../../benchmarks/phase-05-variants.md) gave the memory of the import instead
of the grouping's. [`memory_probe.py`](memory_probe.py) shows why. One child process does the same work under different parents, in
the API container (Linux 6.12.76, 2026-12-21):

| Parent | Child's `ru_maxrss` at its start | Child's `ru_maxrss` after the work | Child's `VmHWM` at its start | Child's `VmHWM` after the work |
| --- | ---: | ---: | ---: | ---: |
| Small, peak 14 MiB | 14.3 MiB | 304.2 MiB | 13.2 MiB | 304.2 MiB |
| Large, peak 614 MiB | 614.2 MiB | 614.2 MiB | 13.2 MiB | 245.2 MiB |
| Large, memory freed | 614.2 MiB | 614.2 MiB | 13.2 MiB | 296.8 MiB |

- `ru_maxrss` starts at the parent's peak. `VmHWM` starts again with the program, and both agree when the parent is small.
- The same work peaked between 245 and 304 MiB, so one run says little about memory. Budgets use the highest of three.
- Transparent huge pages were set to `always` on this system. That may explain part of the variation. It was not tested.

The benchmark scripts of the earlier phases also read `ru_maxrss`. Their reports were made on macOS, and their figures do not show
this pattern: in Phase 04 the high-cardinality log reads 856 MiB after an ITSM log with 1,002 MiB, which an inherited peak would
rule out. Run on Linux, those scripts would have the same fault.
