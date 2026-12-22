# Phase 05: Process variant explorer, G0 architectural brief

- Status: **Proposed**, for the owner's G0 review. Nothing is implemented, and no ADR is written.
- Date: 2026-12-21. Base: `main` at `1139327` (Phase 04.1 closed, pull request #14).
- Route (`scripts/agent_routing.py`): high tier; Architect, then an independent Claude reviewer.
- Inputs: the [roadmap](../../../roadmap.md), the [module map](../../../architecture/domain-modules.md),
  the [codebase map](../../../CODEBASE_MAP.md) (current), ADR-0012, 0014, 0018 to 0023, 0025 to 0032
  and 0038, and the [measurements](evidence/README.md) made for this brief.

**In one paragraph.** A new module, `variants`, groups the cases of a dataset by the sequence of
their completed activities. A worker computes that grouping once per dataset and stores it: the
variants, and which case belongs to which. Rankings and filters are quick queries over the stored
cases. Comparisons and clusters are computed by the worker too, and stored under their own identity,
so that what a reader saw can always be opened again. Every number opens onto its cases and events.
Where the log did not record the order of simultaneous events, the explorer answers
"undetermined" instead of calling a variant new. The module needs only Event Log Management and no
new dependency. It needs new tables. **Section 10 lists the eleven decisions for the owner.**

An independent review of the first version found it ready with corrections; this version has them.

## 1. Functional requirements

### Definitions (they become the glossary entries)

| Term | Definition |
| --- | --- |
| Step | An event that records a completed activity: lifecycle `complete`, or none (the *execution* of ADR-0028) |
| Sequence | The activities of a case's steps, in canonical order: timestamp, then source position (ADR-0014) |
| Variant | All cases with the same sequence. Repeated activities count each time |
| Relative frequency | A variant's cases divided by all cases with at least one step, on the side or filter shown |
| Order-dependent case | A case in which steps of *different* activities share an instant, so another order of the same events would give another sequence |
| Order-compatible cases | Two cases for which some order of their same-instant steps gives both the same sequence |
| Case filter | A normalised, versioned definition of which cases count. It never cuts a case: a case is in, out, or *borderline* as a whole |
| Borderline case | A case the filter cannot place, because its first or last steps share an instant and only some of them match |

### Requirements

| # | Requirement |
| --- | --- |
| FR-1 | Rank variants by cases, most first. Ties are ordered by the sequence, activity by activity in byte order, a prefix first, which gives every variant one position. Equal counts share a rank (1, 2, 2, 4) and are marked as tied, as in ADR-0031 |
| FR-2 | Show for each variant its steps, cases, relative frequency, repeated activities and order-dependent cases. The API sends the two whole numbers behind every share |
| FR-3 | Count cases without a step, the events that are not steps by lifecycle value, and the activities that never complete, so that nothing disappears silently |
| FR-4 | Filter the ranking by period and by first or last step |
| FR-5 | Compare two case filters, A and B, on one result: common variants, variants only in A, only in B, and undetermined. Give both counts, both shares, and the differences in cases and in percentage points, the largest difference in share first; ties, and comparisons with an empty side, follow the ranking. For two periods, "only in B" reads as new and "only in A" as disappeared |
| FR-6 | Never call a variant new or disappeared when unrecorded same-instant order could explain it: it is *undetermined*, listed as such, with one variant of the other side that it could be |
| FR-7 | Show the order-dependent cases of each side, on every row and in total. **No row can be wrong by more than its side's total**; the row's own number is not a bound, because the missing cases can sit in another variant. *(2026-12-22: the borderline cases of the side have to be added, see [ADR-0041](../../../adr/0041-case-filters-and-stored-variant-comparisons.md))* |
| FR-8 | Store each comparison with its definition and its outcome, so that it opens again with the same numbers |
| FR-9 | Group near-identical variants around a representative, for a maximum of 1, 2 or 3 differing steps, and show the difference step by step |
| FR-10 | Open every count onto its cases, and every case onto its events |
| FR-11 | Refuse what exceeds a limit, with the limit and what would fit. Never cut a list silently (ADR-0022, ADR-0023). Two exceptions state their scope instead: clustering, and the check behind "undetermined" |

**Not in this phase:** filters on event attributes (Event Log Management does not expose them),
comparing two datasets, durations per variant, statistical significance, causes, conformance,
export, naming or sharing filters, and a drawing of variants on the process map.

## 2. Current architecture assessment

| Need | Today | Gap |
| --- | --- | --- |
| Events of a dataset, in bulk | `event_logs.service.read_trace_events` returns exactly the needed columns (case, activity, lifecycle, timestamp, source position), read in a `REPEATABLE READ` snapshot | None. **No change to Event Log Management** |
| Dataset identity and deletion lock | `read_dataset_identity`, `fingerprint()`, `lock_published_dataset` | None |
| Background jobs | `pulse.leasing.LeasedJobs` is generic | The pipeline around it is copied in three modules (TB-13); this would be a fourth |
| Versioned, immutable results | The pattern of ADR-0019 and ADR-0030: cache key, UUIDv5, checksum, triggers | None to invent |
| Sequence of a case | Computed nowhere. The directly-follows graph keeps pairs, not sequences | New engine |
| Case filters, stored filter definitions | None exist. The only filters are thresholds on graph elements, and ADR-0023 leaves case filters to "a later phase" | New, with its own ADR |
| Distance or clustering | None | New, with its own ADR |
| Paged lists, cursors, problem errors, polling page, paged tables | Reusable | `decode_cursor` can fail on a deeply nested cursor (TB-18) |
| Wide tables | Not reachable by keyboard when they scroll sideways (TB-20) | A sequence is a wide cell, so this phase meets it directly |
| Ground truth for variants | None in any fixture or scenario | New fixtures. The synthetic scenarios also never have unmatched or overlapping steps |

**Four rules pull in different directions, and this phase has to settle them:**

1. The roadmap asks for "stored filter definitions", while views and rankings are derived and not
   stored (ADR-0027, ADR-0031). Proposed: a ranking stays derived. A comparison is a result of its
   own and is stored.
2. ADR-0018 rejected dropping events other than `complete` for the process map, because they could
   not be traced. A variant counts executions, not events, and ADR-0028 already defines those as
   completed events. Proposed: leave them out of the sequence, but count them and open their cases.
3. The glossary's variant is a "sequence of activities" of a trace, and a trace is *every* event. The
   entry needs the definition of a step (decision D2).
4. The order inside one instant is "a deterministic convention, not a claim about causal order"
   (ADR-0014), but a sequence is made of order (TB-17).

## 3. Proposed architecture

```mermaid
flowchart LR
    U[Browser] -->|request, read| API[variants API]
    API -->|job| Q[(Redis)] --> W[Worker]
    W -->|read_trace_events, identity, lock| EL[Event Log Management]
    W --> E[variants engine<br/>pure Polars and Python]
    E --> W -->|one transaction| DB[(variant tables)]
    API -->|ranking and filters, stored comparisons<br/>and clusters, cases| DB
```

### Module

`pulse.modules.variants` depends on `event_logs.service` only, as the module map says. Its
`engine/` package is pure, like those of discovery and analytics. New import-linter contracts
enforce both. It does **not** need a process model: a variant is a property of the log.

### Three computations, each with its own identity

| Computation | Runs | Result |
| --- | --- | --- |
| **Grouping** | Once per dataset and algorithm version | Variants, and one row per case |
| **Comparison** | On request, over a stored grouping of a supported version | One row per variant that occurs on either side |
| **Clustering** | On request, over a stored grouping of a supported version | Members and representatives for 1, 2 and 3 steps |

All three run in the worker through one job table and one pipeline. Because each has its own
identity, a change to one never renames the others, and comparison and clustering can each be
delivered, or postponed, alone.

**The grouping, step by step**

1. Read the events and sort them in canonical order.
2. Keep the steps, number the activities in byte order, and collect one list of numbers per case.
3. Group equal lists. Lists are compared exactly; a hash never decides equality.
4. For each case, record its first and last event time, its step count, whether it has events that are
   not steps, and, for an order-dependent case only, how its steps are divided into instants.
5. Rank, check the invariants, and publish in one transaction.

**Invariants, checked before publishing:** variant cases plus cases without steps equal the
dataset's cases; the steps over all cases equal the finished events; positions are complete and
unique; in a comparison, each side's cases add up to its filter's cases; every cluster member is
within the limit of its representative.

### Same-instant events and TB-17

**Recommended: keep the source order for the sequence, show where it matters, and answer
"undetermined" when it could change the answer.**

- The sequence uses the platform's canonical order, so it agrees with the process map.
- Every variant, and each side of a comparison, shows how many of its cases are order-dependent.
- **A variant that is missing on one side is new or disappeared only if order cannot explain it.** If
  each of its cases is order-compatible with some case on the other side, borderline cases
  included, it is *undetermined*. This is the idea of ADR-0038, applied to two cases. The check is
  linear in the steps, about 2 µs for each.
- The checks run in a fixed order and stop after 5,000,000 compared steps (about 10 s). Variants not
  reached are listed as *not checked*, never as new. The limit belongs to the comparison's
  identity.
- The rule is named in the configuration (`same_instant: source_order`), so a second rule can be
  added later as a new result.

Measured by exporting the second half of a synthetic log with another same-instant order:

| Log and clock | Truly new | A plain comparison reports | With the rule: new | Truly new, but undetermined |
| --- | --- | --- | --- | --- |
| ITSM, seconds | 0 | 9 | 0 | 0 |
| ITSM, hours | 2 | 106 | 0 | 2 |
| ITSM, dates only | 3 | 352 | 0 | 3 |
| Onboarding, seconds (no ties) | 14 | 14 | 14 | 0 |
| Onboarding, hours | 14 | 16 | 12 | 2 |
| Onboarding, dates only | 28 | 461 | 0 | 28 |

**In every row the rule leaves no false new variant.** How many true ones it can confirm depends on the
clock: 12 of 14 in the onboarding log by the hour, none with dates only. That is correct, because
such a log does not record what would be needed, and the page says so. The
undetermined variants stay listed with their counts.

**What the rule does not do.** The ranking still follows the export order (587 variants instead of
33 in the daily ITSM log). A *common* variant can gain or lose cases through order alone, which is why
every row shows the order-dependent cases of both sides. TB-17 stays open for pairing, waiting
times and transitions.

### Lifecycle, rework, and incomplete or ambiguous events

- **Activities, not lifecycle pairs.** A step is a completed activity, as ADR-0028 defines an
  execution, so a start event does not double every activity.
- **No pairing is needed**, so overlapping or ambiguous executions (ADR-0029) cannot change a
  variant, and the module does not depend on Process Analytics. A step takes its place when it
  *completes*.
- **Unmatched events.** A complete without a start is a step. A start without a complete is work in
  progress: not a step, but counted (FR-3). A log that records only starts gives no variants, and
  the page says why.
- **Activities that never complete** are named on the result page, also when only some do.
- **Rework stays visible.** Repetitions are kept as observed (ADR-0014, ADR-0018): one reassignment
  and two are different variants, one step apart, so they can share a cluster.

### Case filters and comparison

A filter is `{period, starts_with, ends_with}`, each part optional.

- A period is `[from, to)` in UTC, open at either end if wanted, with a basis: `started` (first
  event), `ended` (last event) or `within` (both). `within` leaves out every case that crosses a
  boundary, which favours short cases; the page says so.
- `starts_with` and `ends_with` list activities. **If steps of several activities share the first or
  last instant and only some are listed, the case is borderline**: left out, counted and listed. So
  no filter depends on the export order.
- `ends_with` helps to leave out unfinished cases, but it is **not** the completeness of ADR-0028:
  it looks at steps only, so a case with work started after its last step can pass. The page says so.
- Every part is answered from the stored cases, so no filter reads events. The definition is
  normalised (UTC microseconds, sorted names, defaults spelled out).

A comparison is named by its grouping, both filters and its own algorithm version. The worker computes
it once and stores the definition, the outcome and a checksum. **Opening it again reads what was
stored.** A later version of the comparison gets a new identity, and the old one stays readable, as
ADR-0030 requires. The code keeps every filter version that a stored comparison uses, so the case
lists behind its numbers stay the same too. Cases on both sides, on neither side, and borderline
cases are counted and listed. Differences in
share are ordered by whole-number cross products, never by rounded percentages. An empty side has
no shares.

### Clusters of near-identical variants

- **Distance:** the number of steps to insert, remove or replace (Levenshtein). Its value can be read
  as a list of changes. Two swapped steps count as two.
- **Clustering:** in ranking order, each variant joins the nearest representative within the limit
  (ties go to the higher position) or becomes a representative itself. The order is total, so the
  outcome is deterministic. **Every member is within the limit of its representative**, and two
  members are at most twice the limit apart.
- **Threshold:** a whole number of steps, 1 (default), 2 or 3. All three are computed together, so
  changing it needs no new job. Clusters for different limits are not nested, and the page says so.
- **Bounded work.** Variants longer than 200 steps are left out first. If more than 1,000 remain, only
  those with at least *m* cases take part, where *m* is the smallest number that leaves 1,000 or
  fewer; variants with equal counts are never split. If fewer than two remain, clustering is
  *unavailable*, with the reason.
- **The scope is always shown:** *m*, and the variants and cases covered and left out. Above 1,000
  variants the rule leaves out the *rare* ones, which are often what a reader hopes to group. That
  is the price of bounded work (decision D7).
- The two budgets belong to the identity of the clustering only.
- **A difference** is shown as added, missing or replaced steps. Among equally short lists of
  changes one fixed rule chooses, so the same pair always reads the same.

### Complexity and memory

N events, C cases, V variants, S steps over all distinct variants (S ≤ N), K clustered variants.

| Part | Time | Memory or storage | Bound |
| --- | --- | --- | --- |
| Read and sort | O(N log N) | O(N) | Event limit, 1,000,000 to begin with |
| Group | O(N) | O(N) | The same |
| Rank | O(V log V) comparisons | O(V) | V ≤ C |
| Stored grouping | | C case rows, V variant rows, S whole numbers | Grows with the log |
| Filtered ranking | O(C) in SQL | | Statement timeout, 5 s |
| Comparison | O(C), then one linear check per candidate pair with the same steps | Up to V rows | At most 5,000,000 compared steps; the rest is "not checked" |
| Clustering | O(K²) distances | Up to 3K rows | K ≤ 1,000: at most 499,500 distances |
| One difference | O(length²) | | Both variants at most 200 steps, else refused |

**Logs where most cases differ** are the design case, not an exception. The generated
high-cardinality log has 5,000 variants in 5,000 cases. The result then has as many variant rows as
case rows, the list is paged, "variants that cover 80% of cases" tells the reader that a ranking
says little, and clustering is unavailable. Nothing grows faster than the log, and nothing heavy runs
in the API process.

### User interface (tables and text; no drawing)

- Entry points on the dataset page and, as a link, on the model page.
- **Ranking:** rank, sequence, cases, share. The sequence is an ordered list that wraps, shows the
  first 12 steps, and expands.
- **Variant:** all steps, its cases, and its difference from its representative.
- **Comparison:** two filter forms, a summary in words, then one table that can be narrowed to
  common, new, disappeared, undetermined or not checked.
- **Clusters:** the representative, its members, and each difference in words ("added", "missing",
  "replaced"), never by colour alone.

Unslop is routed to the interface tasks after G1. No screen is designed in this brief.

## 4. Alternatives and trade-offs

### A. Same-instant order

| Option | For | Against |
| --- | --- | --- |
| **Source order, shown, with "undetermined" in comparisons (recommended)** | Agrees with the map. Cleanest when the export order is meaningful: 16 variants in the ITSM log, where the next two rules give 30 | An arbitrary export order inflates the ranking: 587 variants instead of 33 with dates only |
| Steps of one instant as one unordered step | Claims nothing | Splits equal behaviour by chance of the clock: `itsm-tiny` gives 4 variants instead of 3. Disagrees with the map. Distances and display become harder |
| Sort one instant by activity name | Independent of the export | Invents an order, which ADR-0018 rejects |
| Source order without a word | Simplest | False "new" variants with no warning |

For logs that only have dates, the second option gives the better ranking (72 variants instead of 587). It can
be added later under its own configuration value (decision D1).

### B. What a step is

| Option | For | Against |
| --- | --- | --- |
| **Completed activities (recommended)** | One step per execution, as ADR-0028 defines it; no pairing | Leaves events out of the sequence, which ADR-0018 rejected for the map. Here they are counted and their cases can be opened |
| Every event, by activity | Nothing left out; matches one graph projection | Each start and complete pair reads as a repetition |
| Activity and lifecycle | Nothing left out; matches the default graph | Twice as long, and variants differ by logging style |
| Paired executions, ordered by start | Closest to "what was worked on" | Needs ADR-0029's pairing: ambiguous cases have no sequence, and the module would depend on analytics |

The first three were measured on the small synthetic logs and give the same counts (9, 5 and 36
variants), because those logs have no unmatched steps. New fixtures must tell them apart.

### C. Where variants are computed, and whether tables are needed

| Option | For | Against |
| --- | --- | --- |
| **Worker, with grouping, comparisons and clusterings stored (recommended)** | Fast reads whatever the event count; old results stay readable after an algorithm change; invariants are checked before anything is shown; no heavy work in the API; follows ADR-0012, ADR-0030 and ADR-0032 | Nine tables in three additive migrations; one row per case; a comparison takes a short job instead of being instant; a fourth copy of the job pipeline |
| Store the grouping and the comparison definitions, compute the rest on request | Six tables; instant comparisons | The "undetermined" check and the clustering would run in the API process. After a change of the comparison code, an old comparison could be detected as different, but not shown |
| SQL over events on each request, one table for definitions | **Fast enough today:** 0.75 s to rank 1,000,000 events with 100,000 distinct variants, 0.05 s for 140,000. No job for a ranking | Every page and drill-down pays it again. Measured once, on a fast machine, on a log stored in case order. The limits of the row above, and no invariants before display |
| SQL over events, no table | No migration | Cannot meet the roadmap's exit criterion |

**So tables are not needed for speed. They are needed for stable versions, provenance and
reproducibility.** The second option is a fair smaller footprint if instant comparisons matter more
to the owner than permanent ones.

### D. Distance

| Measure | Verdict |
| --- | --- |
| **Levenshtein over steps** | Recommended: a true metric, explained by a list of changes, exact in 1.5 µs for 10 steps with the standard library |
| With a swap as one change (Damerau) | Also a metric in its full form, and it groups parallel work better: a swapped pair is one change, not two. It has no equally fast exact method in the standard library, and its list of changes is harder to read. **Under the recommendation, variants that differ by one swap meet at a limit of 2, not 1** |
| Longest common subsequence | A replaced step costs two |
| Share of common activities, or of neighbouring pairs | Ignores order or repetition; a value cannot be shown as a change |
| Percentage of the length | A limit nobody can check by reading; short sequences behave differently |

### E. Clustering

| Method | Verdict |
| --- | --- |
| **Around a representative** | Recommended. Widest distance inside a cluster at a limit of 1: 2 |
| Linking every near pair | Chains: at a limit of 2, all 179 onboarding variants become one cluster with members 8 steps apart |
| k-means, k-medoids, density-based | A number of clusters or a density nobody can justify, or random starts |
| A library for distances | A new dependency for work that takes 0.3 s for 1,000 variants of the high-cardinality log |

## 5. Required ADRs

Written for G1, as the framework's workflow expects, and approved there. Nothing is implemented
before that.

| Proposed | Decides |
| --- | --- |
| ADR-0039 Variant semantics | Steps, sequence, same-instant rule, order-compatible cases, ranking, shares, what is counted but not shown |
| ADR-0040 Variant results | Grouping, identity, versions, storage, limits, execution, invariants, provenance |
| ADR-0041 Case filters and comparisons | Filter contract, periods, undetermined cases, difference classes, stored outcomes |
| ADR-0042 Variant similarity and clusters | Distance, list of changes, representative rule, threshold, scope rule and budgets |

No accepted ADR changes. Two differences have to be said in the new records: ADR-0039 leaves events
out of a sequence, which ADR-0018 rejected for the map. ADR-0041 and ADR-0042 let the check and the
clustering state a scope instead of refusing, unlike ADR-0022 and ADR-0023.

## 6. Proposed data and API contracts

### Tables

| Migration | Table | Content |
| --- | --- | --- |
| 1, grouping | `variant_job` | The lease columns every job has, and the kind of computation; one live job per cache key |
| | `variant_result` | Dataset and fingerprint, algorithm and version, typed configuration, checksum, counts, library versions |
| | `variant_activity` | The activity names behind the numbers |
| | `variant` | Variant ID, position, rank, tied, cases, order-dependent cases, step count, steps as whole numbers |
| | `variant_case` | Variant, first and last event time, step count, flags for order-dependent and for other events, and the division into instants when order-dependent; indexed by variant |
| 2, comparison | `variant_comparison` | Result, both normalised filters, version, totals, checksum |
| | `variant_comparison_item` | Variant, class, cases and order-dependent cases per side, and for an undetermined variant one that it could be |
| 3, clustering | `variant_clustering` | Result, version, budgets, scope, checksum |
| | `variant_cluster_member` | Limit, variant, representative, distance |

Rows are immutable (triggers) and go with their dataset. The case table is the largest: about 175,000
rows for a million ITSM events. The event table and its indexes do not change.

### Identity and versions

- **Cache key of the grouping:** dataset fingerprint, algorithm `variants`, `ALGORITHM_VERSION`,
  `RESULT_SCHEMA_VERSION` and the normalised configuration. Comparisons and clusterings add the result ID,
  their own version, and every filter, limit and budget that can change them.
- **Variant ID:** a UUIDv5 of the step rule, the same-instant rule and the activity names, so a sequence has
  the same ID in every result and dataset.
- **Checksum:** content only. The same log as CSV, JSON or XES gives the same checksum.
- **Library versions** are recorded beside each result, not in its checksum. That meets ADR-0012's
  third rule, which analytics results do not meet yet.

### API (paths under `/api/v1`; generated contracts change)

| Method and path | Returns |
| --- | --- |
| `POST /datasets/{id}/variants` | 202 and a job, or 200 if the result exists |
| `GET /variant-jobs/{id}` | Kind, status, timings, result |
| `GET /datasets/{id}/variants` | Results, newest first, paged |
| `GET /variant-results/{id}` | Identity, configuration, totals, order-dependent cases, what is not a step |
| `GET /variant-results/{id}/variants` | The ranking, with an optional filter as query parameters; paged |
| `GET /variant-results/{id}/variants/{variant}` | One variant; its steps are paged |
| `GET /variant-results/{id}/cases` | Cases by variant, filter outcome, order-dependent, without a step, or with other events; paged. Events come from the existing `GET /datasets/{id}/events?case_id=` |
| `GET /variant-results/{id}/variants/{variant}/difference?from={variant}` | The changes, step by step; refused above 200 steps |
| `POST /variant-results/{id}/comparisons` | 202 and a job, or 200 if it exists |
| `GET /variant-comparisons/{id}` | Definition, totals per class and side, checksum |
| `GET /variant-comparisons/{id}/variants?change=` | `common`, `only_in_a`, `only_in_b`, `undetermined` or `not_checked`; paged |
| `GET /variant-comparisons/{id}/cases?side=&variant=` | The cases behind any count: side A, B, both, neither, or borderline for A or B; paged |
| `POST /variant-results/{id}/clusterings` | 202 and a job, or 200 if it exists |
| `GET /variant-clusterings/{id}/clusters?max_edits=1` | Representatives with members, and the scope; paged |

Lists send at most the first 30 steps of a sequence with its full length. Errors follow ADR-0009
and never repeat a submitted value: unknown activities in a filter give a count. Every list runs
under `PULSE_PROVENANCE_TIMEOUT_MS`. In demo mode every `POST` is refused (decision D11).

### Settings

`PULSE_VARIANTS_MAX_EVENTS` (1,000,000), `PULSE_VARIANTS_LEASE_SECONDS`,
`PULSE_VARIANTS_MAX_ATTEMPTS`, `PULSE_VARIANTS_COMPARISON_MAX_STEPS` (5,000,000),
`PULSE_VARIANTS_CLUSTER_MAX_VARIANTS` (1,000) and `PULSE_VARIANTS_CLUSTER_MAX_STEPS` (200).

## 7. Acceptance criteria and test strategy

### Functional

| # | Criterion | Evidence |
| --- | --- | --- |
| AC-1 | `itsm-tiny` gives the hand-written variants: under the recommendations three (INC-1 with INC-4, INC-2, INC-3), and INC-1 is order-dependent | The roadmap's criterion, as a literal test |
| AC-2 | Every hand-calculated fixture agrees with the engine and with the reference | Expected values committed before the engine |
| AC-3 | Two computations give one checksum, also from CSV, JSON and XES | Integration test |
| AC-4 | A stored comparison opens with the same numbers and the same case lists after a newer grouping *and* a newer comparison version exist | Integration test |
| AC-5 | Every displayed number of cases or variants equals the rows of its list: ranking, sides, both, neither, borderline, undetermined, without steps, with other events. (Events by lifecycle value are shown beside the number of cases that have them) | Reconciliation test over all pages |
| AC-6 | Rewriting the same-instant order of a log never changes *which cases* have no order-compatible case on the other side. Example: INC-1 with its two 09:00 events swapped, against INC-4 | Fixture, and a property test against the slow definition |
| AC-7 | A one-sided variant is new or disappeared exactly when it holds such a case, and *not checked* exactly when the limit was reached before it | The same property test, in both directions |
| AC-8 | No cluster member is farther from its representative than the limit, and the scope counts add up | Property test and invariant |
| AC-9 | Every limit refuses, with the limit and what fits; clustering and the check state their scope | Tests at and above each limit |

### Non-functional

These are **targets to confirm in the first benchmark**, on the machine of the earlier reports. The
computation targets start from what analytics needs for the same logs. A miss is reported to the
owner, not tuned away.

| Measure | ITSM, 1,000,000 events, 175,000 cases | High-cardinality, 1,000,000 events, 98,000 cases, nearly all distinct |
| --- | --- | --- |
| Grouping, end to end | ≤ 6 s (analytics: 5.8 s) | ≤ 14 s (analytics: 13.7 s) |
| Comparison of two halves, end to end | ≤ 3 s | ≤ 8 s |
| Peak memory of an attempt | ≤ 1.0 GiB (analytics: 1,002 MiB) | ≤ 1.0 GiB (analytics: 856 MiB) |
| Unfiltered ranking, stored comparison, clusters, cases: first page | ≤ 100 ms | ≤ 100 ms |
| Filtered ranking: first page | ≤ 500 ms | ≤ 1 s |

A comparison of a log with dates only, 1,000,000 events, may take 20 s: the check can then use its
whole limit. Clustering at both budgets (1,000 variants of 200 steps, none alike) may take 60 s; the
measured distances put it near 42 s. The high-cardinality log has 1,003,536 events, so its benchmark raises the
limit, as Phase 04's did.

### Accessibility and end to end

- WCAG 2.2 A and AA rules with axe on every state, at 1440, 390 and 320 CSS pixels. As before, this is
  automated evidence and not a claim of conformance (RB-9).
- Everything works with the keyboard alone; sequences wrap, so no table scrolls sideways at 320.
- One path from import to variants, a variant's cases, a comparison opened again from its link,
  and clusters. States: empty, running, refused, undetermined, failed load, unreadable link, deleted dataset.
- **The suite runs when each interface change is merged**, not at the end (a Phase 04.1 lesson).

### Test strategy

- **Hand-calculated fixtures** (`datasets/synthetic/variant-fixtures/`): ranking and ties; rework
  and loops; same-instant order; lifecycle gaps, overlaps and start-only activities; cases without
  steps; periods, their boundaries and tied first or last steps; comparisons; clusters.
- **Independent reference:** standard library only, from the ADR text. It tries every order of the
  instants, both for order-dependent and for order-compatible cases, uses the textbook distance, and
  forms clusters without the engine's shortcuts.
- **Property tests:** the variants partition the cases; the written order of events at different
  instants never matters; swapping A and B mirrors a comparison; comparing a filter with itself
  shows no difference; the distance is a metric; results do not depend on the hash seed.
- **Reconciliation with discovery, in tests only:** where every event is a step, the pairs inside the
  variants must add up to the transitions of the activity graph.
- **Regression:** a pinned checksum per computation, and deliberate breaks for the ranking tie, the
  undetermined rule in both directions, the period boundary, the tied last step and the cluster limit.
- **Displayed fields are tested against real API responses**, not hand-made ones.
- **Existing datasets:** tiny and the three small ones in every run. Medium means generated logs of
  100,000 and 1,000,000 events. **The large tier (10,000,000) cannot be imported:** imports stop at
  2,000,000 records, so it is covered by a refusal test.
- **New benchmarks:** ITSM, order-to-cash, high-cardinality, an adversarial log for clustering, and a
  date-only log, which is also the worst case for the undetermined check.

## 8. Risks and dependencies

| Risk | Effect | Response |
| --- | --- | --- |
| Exports with arbitrary order at one instant | Too many variants in the ranking; shares of common variants move | Order-dependent cases on every row, "undetermined", and D1's second rule later |
| Logs with dates only | Nearly every difference is undetermined | Correct, and said on the page |
| Unfinished cases at the end of the log | Cut-off sequences look like new variants in the latest period | `ends_with`, and a note on every period comparison |
| Memory at the event limit is an estimate | A killed worker | Measure before fixing the limit; begin at 1,000,000 |
| The check on a hostile log | Slow comparisons | The limit on compared steps; the rest is "not checked" |
| Storage: a row per case, and up to a row per variant for each comparison | Growth, and nothing removes old results (TB-06) | Decision D11 |
| Fourth copy of the job pipeline (TB-13) | A lease fix must be made four times | Decision D8 |
| New read endpoints without rate limits (RB-8) | Load in a public demo | Bounded queries, heavy work only in the worker; RB-8 stays a release blocker |
| Clusters read as facts | "These are the same process" | The limit, the scope and the difference are always shown |
| No CI since the billing lock (EX-1) | Only local evidence | As in Phase 04.1 |
| A new fixture with a tie at its last instant | An existing analytics test scans every committed log and may need it listed | Known; noted in the codebase map |

**Dependencies:** none new in Python or JavaScript. TB-20 touches the same tables, and the
nested-cursor half of TB-18 the same lists (decision D9). Every other backlog item stays open and
unchanged.

## 9. Preliminary execution plan

It becomes the plan and task specs at G1. Routes come from `agent_routing.py`, per task.

| # | Task | Role | Needs |
| --- | --- | --- | --- |
| T1 | Plan, task specs, ADR-0039 to ADR-0042 and the glossary; **owner gate G1** | architect | G0 |
| T2 | Hand-calculated fixtures: events and expected values, committed first | qa-engineer | G1 |
| T3 | The independent reference | qa-engineer | T2 |
| T4 | Grouping engine: sequences, ranking, order-dependence, invariants | engineer | T2 |
| T5 | Shared fixes: keyboard access to scrolling tables (TB-20), nested cursors (TB-18, that half) | engineer | G1 |
| T6 | Migration 1, job, grouping results, ranking, case list, API | engineer | T4, T5 |
| T7 | Benchmark of the grouping; **its limit reported to the owner** | qa-engineer | T6 |
| T8 | Case filters and comparisons: engine, migration 2, API | engineer | T7 |
| T9 | Distance and clusters: engine, migration 3, API | engineer | T8 |
| T10 | Benchmark of comparisons and clusters; **limits reported to the owner** | qa-engineer | T9 |
| T11 | Interface: request, ranking with filters, variant, cases; end-to-end suite | engineer, Unslop | T8 |
| T12 | Interface: comparison; end-to-end suite | engineer, Unslop | T11 |
| T13 | Interface: clusters; end-to-end suite | engineer, Unslop | T9, T12 |
| T14 | Threat model, module map, operations notes | architect | T10 |
| T15 | QA: reconciliation, mutants, accessibility | qa-engineer | T10, T13 |
| T16 | Security audit, and independent review of the whole branch | security-auditor, independent-reviewer | T14, T15 |
| T17 | Fix round, acceptance report, map refresh, final gates (G2) | architect, coordinator | T16 |

- T3 and T4 run in parallel **without seeing each other's code**, so that the reference stays independent.
- The three migrations are serial, and only one API test session runs at a time.
- Nothing is built on the grouping's limit before T7 has measured it.
- **Clustering (T9, T13) can be postponed** without changing the grouping or a comparison.
- New fixtures are scanned for secrets before they are merged.

## 10. Decisions requiring owner approval

| # | Decision | Recommendation |
| --- | --- | --- |
| **D1** | Same-instant events | Source order, shown, with "undetermined" in comparisons. With dates only, it confirmed none of the truly new variants in the measured logs (0 of 3 and 0 of 28), because such a log cannot show them. An unordered rule can follow if such logs matter |
| **D2** | What a step is | Completed activities only. Events left out are counted and their cases can be opened. The glossary's "variant" is made precise |
| **D3** | Tables | Yes: nine tables in three additive migrations, with comparisons and clusterings stored. Smaller option: six tables, with comparisons computed on request |
| **D4** | Case filters in this phase | Period, first step, last step; not a replacement for ADR-0028's completeness. **Left out:** event attributes, comparing two datasets or two versions of a log, and saving a filter outside a comparison |
| **D5** | Default period basis | `started`: later events never move a case to another period |
| **D6** | Distance, clustering, threshold | Levenshtein; representatives; 1 step by default, up to 3. A swap counts as two |
| **D7** | Limits to begin with | 1,000,000 events; 5,000,000 compared steps per comparison; clustering for 1,000 variants of up to 200 steps. All confirmed by T7 and T10. Above 1,000 variants, clustering leaves out the rare ones and says so |
| **D8** | TB-13, the copied job pipeline | Accept a fourth copy now, one for all three computations, and plan the extraction as its own hardening item before Phase 06. The alternative is to extract it first, which touches three working modules |
| **D9** | TB-20 and the nested-cursor half of TB-18 | Take both into this phase: its tables and lists depend on them |
| **D10** | Gates | The plan and the four ADRs approved together at G1, before any implementation. An owner check after each benchmark (T7, T10) |
| **D11** | Demo and storage | Demo visitors read prepared results, comparisons and clusterings, and cannot make new ones. Results accumulate until their dataset is deleted; retention stays with TB-06 |

**If G0 is approved,** the next step is G1: the plan, the task specs and the four proposed ADRs, for
another approval. Implementation starts only after that.
