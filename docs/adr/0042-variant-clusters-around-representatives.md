# ADR-0042: Near-identical variants are grouped around a representative, by edit distance

- Status: Proposed (G1 of Phase 05, 2026-12-21)
- Date: 2026-12-21

## Context

A log can have hundreds of variants that differ by one step. A reader wants them together, and wants to
know *why* two variants are together. Comparing every pair is quadratic, and in some logs nearly every case
is its own variant. ADR-0012 asks for a documented, deterministic method without random starts.

## Decision

### Distance

The distance of two variants is the smallest number of **operations** that turns one sequence into the other.
An operation adds a step, removes a step, or replaces a step (Levenshtein, unit costs). **Two swapped steps
count as two operations.** The distance is a metric: symmetric, zero only for equal sequences, and never
shorter by a detour.

### Which variants take part

Two budgets keep the work bounded: at most **1,000 variants**, each of at most **200 steps**
(`PULSE_VARIANTS_CLUSTER_MAX_VARIANTS`, `PULSE_VARIANTS_CLUSTER_MAX_STEPS`).

1. Variants with more than 200 steps are left out as `too_long`.
2. Let *m* be the smallest whole number from 1 for which at most 1,000 of the remaining variants have at least
   *m* cases. Remaining variants with fewer than *m* cases are left out as `too_rare`. Variants with equal
   counts are never separated.
3. If fewer than two variants are left, there are no clusters: the clustering is `unavailable`, with the reason
   `too_few_variants` when step 1 already left fewer than two, and otherwise `too_many_distinct`. A single
   variant that is left has nothing to be compared with, and is reported as `alone`.

**Every variant left out is identified**: the clustering states *m*, the number of variants and cases for each
reason (`too_long`, `too_rare`, `alone`), and lists them. Above 1,000 variants it is the rare ones that are left out, and the page says so.

### Clusters

For each threshold *t* of 1, 2 and 3 operations, independently:

```text
representatives = []
for each participating variant v, in ranking position:
    among the representatives within t operations of v,
        choose the one with the smallest distance, and of those the first in ranking position
    if there is one: v joins it
    else: v becomes a representative
```

- The order is total and ties are settled, so the same grouping always gives the same clusters.
- A representative is ranked before all its members, so it has at least as many cases as each of them.
- **What a cluster guarantees:** every member is within *t* operations of its representative.
- **What it does not:** two members can be up to *2t* apart. No text, label or API field may say or suggest that
  all pairs of a cluster are within the threshold. The page states both numbers.
- Clusters for different thresholds are separate results. Raising the threshold can move a variant to
  another cluster, not only merge clusters.

The default threshold is **1**. All three are computed together, so changing it is a read.

### Difference

The difference of two variants is one shortest list of operations, always the same one. With
`D[i][j]` as the distance between what remains after *i* steps of the first and *j* of the second, start at
(0, 0) and take the first line that applies:

```text
keep     if both next steps are equal and D[i][j] = D[i+1][j+1]
replace  if both have a next step and D[i][j] = 1 + D[i+1][j+1]
remove   if the first has a next step and D[i][j] = 1 + D[i+1][j]
add      otherwise
```

After `keep` and `replace` both *i* and *j* move on, after `remove` only *i*, after `add` only *j*. The list is complete
when both sequences are used up.

It is computed on request, reads from the representative to the member, and is refused if either has more steps than
the same budget allows (200 unless `PULSE_VARIANTS_CLUSTER_MAX_STEPS` says otherwise). It is shown in words ("added", "removed", "replaced"), never by colour alone.

### Cost

At most 499,500 distances. Each is computed once for the three thresholds, and only towards variants that are a
representative for one of them. Values above 3 need not be exact, so the method looks for no more than 3 operations:
the furthest step reached on each of at most seven diagonals (Ukkonen 1985, Landau and Vishkin 1989). It needs the standard
library only. Measured at both budgets, for the distances alone: 2 to 4 s for sequences with nothing alike, with 180 of 200
steps in common, and with one step different. It runs in the worker.

The first version of this record named a bit-parallel method (Myers 1999, Hyyrö 2003). It gives the same clusters and took 42 s
at both budgets, and up to 59 s when the sequences are similar, which left no room in the budget. Changed during T9, before
anything was stored. The definitions above did not change.

## What was measured

| Log, threshold | Variants | Around a representative | Widest pair | Linking every near pair | Widest pair |
| --- | --- | --- | --- | --- | --- |
| ITSM, 1 | 24 | 8 clusters | 2 | 3 | 6 |
| Onboarding, 1 | 179 | 97 | 2 | 18 | 6 |
| Onboarding, 2 | 179 | 28 | 4 | 1 | 8 |

"Widest pair" is the largest distance between two members of one cluster. Around a representative it reached
*2t* in most runs, which is why the page has to state it. Method and limits: the
[evidence](../engineering/ai-engineering/phase-05/evidence/README.md), sections 1 and 3.

## Alternatives considered

- **Linking every near pair** (single linkage). It chains: the measurement above ends in one cluster whose members
  are 8 operations apart.
- **k-means, k-medoids or density-based methods.** They need a number of clusters or a density nobody can
  justify, and some need random starts.
- **A swap as one operation** (Damerau). Also a metric in its full form, and kinder to parallel work. It has no
  equally fast exact method in the standard library, and its lists are harder to read. The owner decided that a
  swap counts as two.
- **A percentage of the length.** Nobody can check it by reading, and short sequences behave differently.
- **Common activities or neighbouring pairs.** They ignore order or repetition, and their value is not a list
  of changes.
- **Refusing above 1,000 variants**, as ADR-0023 does for a view. A view that is cut is misleading, because its
  numbers look complete. A clustering that states its scope is not, and it still helps with the frequent
  variants.
- **A library for distances.** A dependency for work the standard library does in seconds.

## Consequences

- Rare variants are what a reader may most want to group, and large logs leave them out. A smaller grouping
  scope would need another method and another record.
- Two variants that differ by one swap are two operations apart, so neither can join the other below a threshold of
  2. They can still share a cluster at 1, when both are one operation from its representative.
- The budgets are part of the clustering's identity. Changing one makes a new clustering and touches nothing
  else.
