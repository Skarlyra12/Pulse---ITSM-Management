# Phase 05, G0: measurements

Made on 2026-12-21 for the [brief](../g0-brief.md), on synthetic data only. They inform a design;
they are not benchmarks of a product. Single runs on one machine (Apple M5, 16 GiB), so read the
times as orders of magnitude.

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
