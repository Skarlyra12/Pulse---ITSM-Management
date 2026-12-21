# Phase 05: Process variant explorer, G0 architectural brief

- Status: **Proposed**, for the owner's G0 review. Nothing is implemented, and no ADR is written.
- Date: 2026-12-21. Base: `main` at `1139327` (Phase 04.1 closed, pull request #14).
- Route (`scripts/agent_routing.py`): high tier; Architect, then an independent Claude reviewer.
- Inputs: the [roadmap](../../../roadmap.md), the [module map](../../../architecture/domain-modules.md),
  the [codebase map](../../../CODEBASE_MAP.md) (current), ADR-0012, 0014, 0018 to 0023, 0025 to 0032
  and 0038, and the [measurements](evidence/README.md) made for this brief.

**In one paragraph.** A new module, `variants`, groups the cases of a dataset by the sequence of
their completed activities. A worker computes that grouping once per dataset and stores it: the
variants, and which case belongs to which. Ranking, filters and comparisons are then quick
queries over the stored cases, and every number opens onto its cases and events. Near-identical
variants are grouped around a representative, at most a stated number of steps away. Where the
log did not record the order of simultaneous events, the explorer says so and does not call a
variant new because of it. The module needs only Event Log Management, no new dependency, and one
migration. **Section 10 lists the ten decisions this needs from the owner.**

## 1. Functional requirements

### Definitions (they become the glossary entries)

| Term | Definition |
| --- | --- |
| Step | An event that records a completed activity: lifecycle `complete`, or none (the *execution* of ADR-0028) |
| Sequence | The activities of a case's steps, in canonical order: timestamp, then source position (ADR-0014) |
| Variant | All cases with the same sequence. Repeated activities count each time |
| Relative frequency | A variant's cases divided by all cases with at least one step, on the side or filter shown |
| Order-dependent case | A case in which steps of *different* activities share an instant, so another order of the same events would give another sequence |
| Case filter | A normalised, versioned definition of which cases count. It never cuts a case: a case is in or out as a whole |

### Requirements

| # | Requirement |
| --- | --- |
| FR-1 | Rank variants by cases, most first. Ties in cases are ordered by the sequence, activity by activity in byte order, a prefix first. Equal counts share a rank (1, 2, 2, 4) and are marked as tied, as in ADR-0031 |
| FR-2 | Show for each variant its steps, cases, relative frequency, repeated activities and order-dependent cases. The API sends the two whole numbers behind every share |
| FR-3 | Count cases without a step, and the events that are not steps by lifecycle value, so that nothing disappears silently |
| FR-4 | Filter by period and by first or last step |
| FR-5 | Compare two case filters, A and B, on one result: common variants, variants only in A, variants only in B, with both counts, both shares and their difference. For two periods, "only in B" reads as new and "only in A" as disappeared |
| FR-6 | Mark a variant that appears on one side only because of unrecorded same-instant order |
| FR-7 | Store each comparison's definition, so that it can be opened again and gives the same numbers |
| FR-8 | Group near-identical variants around a representative, for a maximum of 1, 2 or 3 differing steps, and show the difference step by step |
| FR-9 | Open every count onto its cases, and every case onto its events |
| FR-10 | Refuse what exceeds a limit, with the limit and what would fit. Never cut a list silently (ADR-0022, ADR-0023) |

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
| Case filters, stored filter definitions | None exist. The only filters are thresholds on graph elements, and ADR-0023 leaves case filters "to a later phase" | New, with its own ADR |
| Distance or clustering | None | New, with its own ADR |
| Paged lists, cursors, problem errors, polling page, paged tables | Reusable | `decode_cursor` can fail on a deeply nested cursor (TB-18) |
| Wide tables | Not reachable by keyboard when they scroll sideways (TB-20) | A sequence is a wide cell, so this phase meets it directly |
| Ground truth for variants | None in any fixture or scenario | New fixtures. The synthetic scenarios also never have unmatched or overlapping steps |

**Three rules pull in different directions, and this phase has to settle them:**

1. The roadmap asks for "stored filter definitions", while views and rankings are derived and not
   stored (ADR-0027, ADR-0031). Proposed: store the *definition* and derive the numbers.
2. The glossary says "sequence of activities", while the default graph has separate nodes for start
   and complete (ADR-0018).
3. The order inside one instant is "a deterministic convention, not a claim about causal order"
   (ADR-0014), but a sequence is made of order (TB-17).

## 3. Proposed architecture

```mermaid
flowchart LR
    U[Browser] -->|request, read| API[variants API]
    API -->|job| Q[(Redis)] --> W[Worker]
    W -->|read_trace_events, identity, lock| EL[Event Log Management]
    W --> E[variants engine<br/>pure Polars and Python]
    E --> W -->|one transaction| DB[(variant tables)]
    API -->|ranking, filters, comparison,<br/>clusters, cases| DB
```

### Module

`pulse.modules.variants` depends on `event_logs.service` only, as the module map says. Its
`engine/` package is pure, like those of discovery and analytics. New import-linter contracts
enforce both. It does **not** need a process model: a variant is a property of the log.

### Computation, once per dataset and algorithm version

1. Read the events and sort them in canonical order.
2. Keep the steps, number the activities in byte order, and collect one list of numbers per case.
3. Group equal lists. Lists are compared exactly; a hash never decides equality.
4. For each case, record its first and last event time, its step count, whether it is
   order-dependent, and its *arrangement*: the same steps with those of one instant sorted. Two
   cases with one arrangement differ at most in unrecorded order.
5. Rank, cluster, check the invariants, and publish in one transaction.

**Invariants, checked before publishing:** variant cases plus cases without steps equal the
dataset's cases; the steps over all variants equal the finished events; ranks are complete and
unique; every clustered variant is within its limit of its representative.

### Same-instant events and TB-17

**Recommended: keep the source order for the sequence, and never build a claim on it.**

- The sequence uses the platform's canonical order, so it agrees with the process map.
- Every variant shows how many of its cases are order-dependent, and the result shows the total.
- **A comparison is conservative**, in the spirit of ADR-0038. If every case of a variant that is
  missing on the other side has an arrangement that *does* occur there, it is reported as
  "same steps, different same-instant order", not as new or disappeared.
- The rule is named in the configuration (`same_instant: source_order`), so a second rule can be
  added later as a new result.

Measured on synthetic logs whose second period was exported in another order: with times
rounded to the day, a plain comparison reports 352 new variants where 3 are truly new, and this
label removes 332 of them. **It does not remove all: 17 false ones remain**, because their
arrangement never occurred in the first period. On logs with real clock times, the label rarely
matters.

TB-17 stays open for pairing, waiting times and transitions.

### Lifecycle, rework, and incomplete or ambiguous events

- **Activities, not lifecycle pairs.** A step is a completed activity. That matches the glossary
  and the definition of an execution, and a start event does not double every activity.
- **No pairing is needed**, so overlapping or ambiguous executions (ADR-0029) cannot change a
  variant, and the module does not depend on Process Analytics. A step takes its place when it
  *completes*.
- **Unmatched events.** A complete without a start is a step. A start without a complete is work in
  progress: not a step, but counted (FR-3). A log that records only starts gives no variants, and
  the page says why.
- **Rework stays visible.** Repetitions are kept as observed (ADR-0014, ADR-0018): one reassignment
  and two are different variants, one step apart, so they can share a cluster.

### Case filters and comparison

A filter is `{period, starts_with, ends_with}`, each part optional.

- A period is `[from, to)` in UTC, with a basis: `started` (first event), `ended` (last event) or
  `within` (both).
- `starts_with` and `ends_with` list activities of the first or last step. `ends_with` is how a
  reader leaves out cases that had not finished when the log was exported.
- Every part is answered from the stored cases, so no filter reads events.
- The definition is normalised (UTC microseconds, sorted names, defaults spelled out).

A comparison is `(result, filter A, filter B, contract version)`. Its ID is derived from that
content. It stores the definition and a checksum of the outcome. The numbers are computed on
request and must always match the checksum, because the result and its cases never change. Cases
that are on both sides are counted and shown. Differences in share are ordered by whole-number
cross products, never by rounded percentages. An empty side has no shares.

### Clusters of near-identical variants

- **Distance:** the number of steps to insert, remove or replace (Levenshtein). It is the measure
  whose value can be read as a list of changes.
- **Clustering:** in rank order, each variant joins the nearest representative within the limit
  (ties go to the higher-ranked one) or becomes a representative itself. The order is total, so
  the outcome is deterministic. **Every member is within the limit of its representative**, and
  two members are at most twice the limit apart.
- **Threshold:** a whole number of steps, 1 (default), 2 or 3. The worker stores all three, so
  changing it needs no new job. Clusters for different limits are not nested, and the page says so.
- **Bounded work.** At most 1,000 variants, each of at most 200 steps, are clustered. If more
  exist, only variants with at least *m* cases take part, where *m* is the smallest number that
  fits. Variants with equal counts are never split. The result states *m* and the variants and
  cases covered.
- When nearly every case is its own variant, no such *m* exists. Clustering is then *unavailable*,
  with the reason.

### Complexity and memory

N events, C cases, V variants, S steps over all distinct variants (S ≤ N), K clustered variants.

| Part | Time | Memory or storage | Bound |
| --- | --- | --- | --- |
| Read and sort | O(N log N) | O(N) | Event limit, 1,000,000 to begin with |
| Group | O(N) | O(N) | The same |
| Rank | O(V log V) comparisons | O(V) | V ≤ C |
| Cluster | O(K²) distances | O(K) | K ≤ 1,000: at most 499,500 distances |
| Stored result | | C case rows, V variant rows, S whole numbers | Grows with the log, not with V² |
| Filter or comparison | O(C) | | Statement timeout, 5 s |

**Logs where most cases differ** are the design case, not an exception. The generated
high-cardinality log has 5,000 variants in 5,000 cases. The result then has as many variant rows as
case rows, the list is paged, "variants that cover 80% of cases" tells the reader that a ranking
says little, and clustering is unavailable. Nothing grows faster than the log.

### User interface (tables and text; no drawing)

- Entry points on the dataset page and, as a link, on the model page.
- **Ranking:** rank, sequence, cases, share. The sequence is an ordered list that wraps, shows the
  first 12 steps, and expands.
- **Variant:** all steps, its cases, and its difference from its representative.
- **Comparison:** two filter forms with the state in the URL, a summary in words, then one table
  that can be filtered by common, new, disappeared or order only.
- **Clusters:** the representative, its members, and each difference written as "added" or
  "missing", never by colour alone.

Unslop is routed to the interface tasks after G1. No screen is designed in this brief.

## 4. Alternatives and trade-offs

### A. Same-instant order

| Option | For | Against |
| --- | --- | --- |
| **Source order, disclosed, with a conservative comparison (recommended)** | Agrees with the map. Clean when the export order is meaningful: 16 variants in a log where the other rules give 30 | An arbitrary export order inflates the ranking: 587 variants instead of 33 on a daily clock. Disclosed, not removed |
| Steps of one instant as one unordered step | Claims nothing | Splits equal behaviour by chance of the clock. `itsm-tiny` gives 4 variants instead of 3. Disagrees with the map. Distances and display become harder |
| Sort one instant by activity name | Simple, independent of the export | Invents an order, which ADR-0018 rejects |
| Source order without a word | Simplest | A false "new variant" has no warning |

The second option is the better rule for logs that only have dates. It can be added later under
its own configuration value (decision D1).

### B. What a step is

| Option | For | Against |
| --- | --- | --- |
| **Completed activities (recommended)** | One step per execution; matches the glossary; no pairing | Work in progress is counted, not shown in the sequence |
| Every event, by activity | Matches one graph projection | Each start and complete pair reads as a repetition |
| Activity and lifecycle | Matches the default graph | Twice as long, and variants differ by logging style |
| Paired executions, ordered by start | Closest to "what was worked on" | Needs ADR-0029's pairing: ambiguous cases have no sequence, and the module would depend on analytics |

The synthetic logs cannot tell these apart: each gives 9, 5 and 36 variants under every option.
New fixtures must.

### C. Where variants are computed, and whether tables are needed

| Option | For | Against |
| --- | --- | --- |
| **Worker and stored result (recommended)** | Fast reads whatever the event count; cases of a variant are a key lookup; old results stay as computed after an algorithm change; invariants are checked before anything is shown; follows ADR-0012, 0030 and 0032 | One migration with six tables, one row per case, and a fourth copy of the job pipeline |
| SQL on each request, one table for definitions | **Fast enough today:** 0.75 s to rank 1,000,000 events with 100,000 distinct variants, 0.05 s for 140,000 events. No job | Every page, filter and drill-down pays it again. Measured warm, on one fast machine, on a log stored in case order. After an algorithm change an old comparison cannot be reproduced. No checksum or invariants |
| SQL on each request, no table at all | No migration | Cannot meet the roadmap's exit criterion |

**So the tables are not needed for speed alone. They are needed for versioning, provenance and
reproducibility.** If the owner prefers the smallest possible footprint, the second option can
deliver the ranking, but not the clustering or stable versions.

### D. Distance

| Measure | Verdict |
| --- | --- |
| **Levenshtein over steps** | Recommended: a true metric, explained by an edit list, exact in 1.5 µs for 10 steps with the standard library |
| With swaps as one change | Groups parallel work better, but is not a metric, so the "twice the limit" guarantee is lost |
| Longest common subsequence | A replaced step costs two; harder to read |
| Share of common activities, or of neighbouring pairs | Ignores order or repetition; a value cannot be shown as a change |
| Percentage of the length | A limit nobody can check by reading; short sequences behave differently |

### E. Clustering

| Method | Verdict |
| --- | --- |
| **Around a representative** | Recommended. Widest distance inside a cluster at one step: 2 |
| Linking every near pair | Chains: at two steps, all 179 onboarding variants become one cluster with members 8 steps apart |
| k-means, k-medoids, density-based | A number of clusters or a density nobody can justify, or random starts |
| A library for distances | A new dependency for work that takes 0.3 s for 1,000 variants |

## 5. Required ADRs

Written at G1 or as the first task, and approved before any implementation (GX-1).

| Proposed | Decides |
| --- | --- |
| ADR-0039 Variant semantics | Steps, sequence, same-instant rule and its disclosure, ranking, shares, what is counted but not shown |
| ADR-0040 Variant results | Identity, algorithm and schema versions, storage, limits, execution, invariants, provenance |
| ADR-0041 Case filters and comparisons | Filter contract, periods, stored definitions, difference classes, reproducibility |
| ADR-0042 Variant similarity and clusters | Distance, representative rule, threshold, scope rule and budgets |

No accepted ADR changes. ADR-0027 and ADR-0031 keep their rule: the numbers of a comparison are
derived, and only the definition is stored.

## 6. Proposed data and API contracts

### Tables (one migration)

| Table | Key | Content |
| --- | --- | --- |
| `variant_job` | `id` | The lease columns every job has; one live job per cache key |
| `variant_result` | `id` | Dataset and fingerprint, algorithm and version, typed configuration, checksum, counts, clustering scope, library versions |
| `variant_activity` | `(result, number)` | The activity names behind the numbers |
| `variant` | `(result, position)` | Variant ID, rank, tied, cases, order-dependent cases, step count, steps as whole numbers, and per limit the representative and distance |
| `variant_case` | `(result, case)` | Variant, arrangement, first and last event time, step count, order-dependent; indexed by variant |
| `variant_comparison` | `id` | Result, both normalised filters, contract version, outcome checksum |

Rows are immutable (triggers) and go with their dataset. The case table is the largest: one row
per case, about 175,000 for a million ITSM events. No change to the event table or its indexes.

### Identity and versions

- **Cache key:** dataset fingerprint, algorithm `variants`, `ALGORITHM_VERSION`,
  `RESULT_SCHEMA_VERSION`, and the normalised configuration. The clustering budgets are part of it,
  because they change the result.
- **Variant ID:** a UUIDv5 of the step rule and the activity names, so a sequence has the same ID in
  every result and dataset.
- **Checksum:** content only. The same log as CSV, JSON or XES gives the same checksum.
- **Library versions** are recorded beside the result, not in its checksum. That meets ADR-0012's
  third rule, which analytics results do not meet yet.

### API (paths under `/api/v1`; generated contracts change)

| Method and path | Returns |
| --- | --- |
| `POST /datasets/{id}/variants` | 202 and a job, or 200 if the result exists |
| `GET /variant-jobs/{id}` | Status, timings, result |
| `GET /datasets/{id}/variants` | Results, newest first, paged |
| `GET /variant-results/{id}` | Identity, configuration, totals, order-dependent cases, what is not a step, clustering scope |
| `GET /variant-results/{id}/variants` | The ranking, with the filter as query parameters; paged |
| `GET /variant-results/{id}/variants/{variant}` | One variant; its steps are paged |
| `GET /variant-results/{id}/variants/{variant}/cases` | Its cases, with times; paged. Events come from the existing `GET /datasets/{id}/events?case_id=` |
| `GET /variant-results/{id}/clusters?max_edits=1` | Representatives with members and coverage; paged |
| `GET /variant-results/{id}/variants/{variant}/difference?from={variant}` | The changes, step by step |
| `POST /variant-results/{id}/comparisons` | 201 and the comparison, or 200 if it exists |
| `GET /variant-comparisons/{id}` | Definition, summary, checksum |
| `GET /variant-comparisons/{id}/variants?change=` | `common`, `only_in_a`, `only_in_b` or `order_only`; paged |

Lists send at most the first 30 steps of a sequence with its full length. Errors follow ADR-0009
and never repeat a submitted value: unknown activities in a filter give a count. Every list runs
under `PULSE_PROVENANCE_TIMEOUT_MS`. In demo mode every `POST` is refused, so the demo shows stored
results and comparisons.

### Settings

`PULSE_VARIANTS_MAX_EVENTS` (1,000,000), `PULSE_VARIANTS_LEASE_SECONDS`,
`PULSE_VARIANTS_MAX_ATTEMPTS`, `PULSE_VARIANTS_CLUSTER_MAX_VARIANTS` (1,000) and
`PULSE_VARIANTS_CLUSTER_MAX_STEPS` (200).

## 7. Acceptance criteria and test strategy

### Functional

| # | Criterion | Evidence |
| --- | --- | --- |
| AC-1 | `itsm-tiny` gives the hand-written variants: under D1's recommendation three (INC-1 with INC-4, INC-2, INC-3), and INC-1 is order-dependent | The roadmap's criterion, as a literal test |
| AC-2 | Every hand-calculated fixture agrees with the engine and with the reference | Fixtures written before the engine |
| AC-3 | Two computations give one checksum, also from CSV, JSON and XES | Integration test |
| AC-4 | A stored comparison, opened again, gives the same numbers and checksum, also after a later algorithm version exists | Integration test |
| AC-5 | Every count equals the rows of its list, for ranking, comparison and clusters | Reconciliation test over all pages |
| AC-6 | A variant that differs only in same-instant order is never reported as new or disappeared when its arrangement exists on the other side | Fixture and property test |
| AC-7 | No cluster member is farther from its representative than the limit | Property test and invariant |
| AC-8 | Every limit refuses, with the limit and what fits | Tests at and above each limit |

### Non-functional

These are **targets to confirm in the first benchmark**, on the machine of the earlier reports. They
start from what analytics needs for the same logs. A miss is reported to the owner, not tuned away.

| Measure | Target | Analytics today |
| --- | --- | --- |
| Compute, ITSM, 1,000,000 events | ≤ 6 s | 5.8 s |
| Compute, high-cardinality, 1,000,000 events | ≤ 14 s | 13.7 s |
| Peak memory of an attempt at the limit | ≤ 1.0 GiB (the child limit is 1.25 GiB) | 1,002 MiB |
| Clustering at its limit, adversarial (1,000 variants of 200 steps) | ≤ 60 s, in the worker | none |
| First page of any list | ≤ 100 ms | 2 to 10 ms |
| Filtered ranking or comparison, 175,000 cases | ≤ 500 ms | none |

### Accessibility and end to end

- WCAG 2.2 A and AA rules with axe on every state, at 1440, 390 and 320 CSS pixels. As before, this is
  automated evidence and not a claim of conformance (RB-9).
- Everything works with the keyboard alone; sequences wrap, so no table scrolls sideways at 320.
- One path from import to variants, a variant's cases, a comparison opened again from its link,
  and clusters. States: empty, refused, failed load, unreadable link, deleted dataset.
- **The suite runs when each interface change is merged**, not at the end (a Phase 04.1 lesson).

### Test strategy

- **Hand-calculated fixtures** (`datasets/synthetic/variant-fixtures/`): ranking and ties; rework
  and loops; same-instant order; lifecycle gaps, overlaps and start-only activities; cases without
  steps; periods and their boundaries; comparisons; clusters. Each is written before the code.
- **Independent reference:** standard library only, from the ADR text. It finds order-dependence by
  trying the orders of each instant, uses the textbook distance, and forms clusters without the
  engine's shortcuts.
- **Property tests:** the variants partition the cases; the written order of events at different
  instants never matters; swapping A and B mirrors a comparison; comparing a filter with itself
  shows no difference; the distance is a metric; results do not depend on the hash seed.
- **Reconciliation with discovery, in tests only:** where every event is a step, the pairs inside the
  variants must add up to the transitions of the activity graph.
- **Regression:** a pinned checksum, and deliberate breaks for the ranking tie, the same-instant
  label, the period boundary and the cluster limit.
- **Displayed fields are tested against real API responses**, not hand-made ones.
- **Existing datasets:** tiny and the three small ones in every run. Medium means generated logs of
  100,000 and 1,000,000 events. **The large tier (10,000,000) cannot be imported:** imports stop at
  2,000,000 records, so it is covered by a refusal test.
- **New benchmarks:** ITSM, order-to-cash, high-cardinality, an adversarial log for clustering, and a
  date-only log.

## 8. Risks and dependencies

| Risk | Effect | Response |
| --- | --- | --- |
| Exports with arbitrary order at one instant | Too many variants in the ranking | Disclosure, the conservative comparison, and D1's second rule later |
| Unfinished cases at the end of the log | Cut-off sequences look like new variants in the latest period | `ends_with`, and a note on every period comparison |
| Memory at the event limit is an estimate | A killed worker | Measure before fixing the limit; begin at 1,000,000 |
| Long sequences | Slow distances and unreadable rows | The 200-step limit for clustering, paged steps |
| A row per case for every result | Storage grows, and nothing removes old results (TB-06) | One result per dataset and version; retention stays a separate decision |
| Fourth copy of the job pipeline (TB-13) | A lease fix must be made four times | Decision D8 |
| New read endpoints without rate limits (RB-8) | Load in a public demo | Bounded queries; RB-8 stays a release blocker |
| Clusters read as facts | "These are the same process" | The limit and the difference are always shown, with a statement of what a cluster is not |
| No CI since the billing lock (EX-1) | Only local evidence | As in Phase 04.1 |
| A new fixture with a tie at its last instant | An existing analytics test scans all committed logs and may need it listed | Known; noted in the codebase map |

**Dependencies:** none new in Python or JavaScript. TB-20 touches the same tables, and TB-18 the same
cursors (decision D9). Every other backlog item stays open and unchanged.

## 9. Preliminary execution plan

It becomes the plan and task specs at G1. Routes come from `agent_routing.py`, per task.

| # | Task | Role | Needs |
| --- | --- | --- | --- |
| T1 | ADR-0039 to ADR-0042 and glossary; **owner gate GX-1** | architect | G1 |
| T2 | Hand-calculated fixtures and the independent reference | qa-engineer | T1 |
| T3 | Engine: sequences, ranking, order-dependence, invariants | engineer | T1 |
| T4 | Migration, job, results, ranking, cases, API | engineer | T3 |
| T5 | Distance and clusters, engine and API | engineer | T4 |
| T6 | Benchmark on ITSM and high-cardinality logs; **limits reported to the owner** | qa-engineer | T5 |
| T7 | Case filters and comparisons, engine and API | engineer | T4 |
| T8 | Interface: request, ranking, variant, cases; then the end-to-end suite | engineer, Unslop | T4 |
| T9 | Interface: comparison and clusters; then the end-to-end suite | engineer, Unslop | T5, T7, T8 |
| T10 | Threat model, module map, operations notes | architect | T7 |
| T11 | QA: reconciliation, mutants, compatibility, accessibility | qa-engineer | T9 |
| T12 | Security audit | security-auditor | T10, T11 |
| T13 | Independent review of the whole branch | independent-reviewer | T11 |
| T14 | Fix round, acceptance report, map refresh, final gates (G2) | architect, coordinator | T12, T13 |

- T2 and T3 run in parallel **without seeing each other's code**, so that the reference stays independent.
- T5 and T7 both touch the API, so they are merged one after the other. Only one API test session
  runs at a time.
- **Clustering is separable.** If T6 shows a problem, T5 and its page can be postponed without
  touching ranking or comparison.
- New fixtures are scanned for secrets before they are merged.

## 10. Decisions requiring owner approval

| # | Decision | Recommendation |
| --- | --- | --- |
| **D1** | Same-instant events | Source order, disclosed, with the conservative comparison. Add the unordered rule later if date-only logs matter |
| **D2** | What a step is | Completed activities only |
| **D3** | Tables or computation on request | Worker and stored results: one migration, six tables |
| **D4** | Case filters in this phase | Period, first step, last step. No event attributes |
| **D5** | Default period basis | `started`: later events never move a case to another period |
| **D6** | Distance, clustering and threshold | Levenshtein, representatives, 1 step by default, up to 3 |
| **D7** | Limits to begin with | 1,000,000 events; clustering for 1,000 variants of up to 200 steps; both confirmed by T6 |
| **D8** | TB-13, the copied job pipeline | Accept a fourth copy now, and plan the extraction as its own hardening item before Phase 06. The alternative is to extract it first, which touches three working modules |
| **D9** | TB-20 and the cursor part of TB-18 | Take both into this phase: its tables and lists depend on them |
| **D10** | Four ADRs approved before implementation (GX-1), and an owner check after T6 | Yes |

**If G0 is approved,** the next step is G1: the plan, the task specs and the four proposed ADRs, for
another approval. Implementation starts only after that.
