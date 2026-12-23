# ADR-0040: Variant results are three stored computations, each with its own identity

- Status: Accepted (G2 of Phase 05, 2026-12-22)
- Date: 2026-12-21
- Amended by: [ADR-0043](0043-one-runner-for-leased-jobs.md) (accepted 2026-12-23), for the
  notes on a fourth copy of the pipeline skeleton: it is shared now.

## Context

A variant explorer needs a ranking, comparisons and clusters, and every number has to open onto its
cases (ADR-0012). Ranking alone does not need storage: grouping a million events by sequence in SQL
took 0.75 s. Storage is needed for three other reasons:

- **Stable versions.** After an algorithm change, a result computed on request can only be recognised as
  different, not shown. ADR-0030 keeps old results readable.
- **Provenance.** "Which cases are in this variant" has no index to answer it, and "a request cannot
  page through a computation" (ADR-0032).
- **Work.** Comparing forms and measuring distances takes seconds. The API must not do it (ADR-0027
  records the cost of a blocked event loop).

The three parts change for different reasons. Raising a clustering budget must not rename every ranking.

## Decision

### Ownership

`pulse.modules.variants` owns everything below. It depends on `event_logs.service` only: the bulk read
(`read_trace_events`), the dataset's identity, and the lock against deletion. It does not depend on
Process Discovery or Process Analytics, and nothing depends on it. Its `engine/` package is pure
computation. Import-linter contracts enforce all of it.

### Three computations

| | Input | Identity (the cache key) |
| --- | --- | --- |
| **Grouping** | A dataset | Dataset fingerprint, algorithm `variant-grouping` and version, schema version, normalised configuration (step rule, same-instant rule) |
| **Comparison** | A grouping | Grouping ID and checksum, algorithm `variant-comparison` and version, schema version, both normalised filters, limit on compared steps |
| **Clustering** | A grouping | Grouping ID and checksum, algorithm `variant-clustering` and version, schema version, both budgets |

- The key is the SHA-256 of canonical JSON, and the ID is the UUIDv5 of the key in a namespace per
  computation, as in ADR-0019 and ADR-0030.
- **A limit that can change an outcome is part of the identity.** A limit that only refuses, such as the event
  limit, is not.
- A comparison and a clustering accept only the grouping versions they declare. Any other is refused
  when requested and again by the worker.
- The **checksum** is the SHA-256 of the canonical JSON of the result's content: every column of its own row except those
  left out below, and a digest of each of its tables. A digest covers the column names and then every row in primary-key
  order, one JSON array a row, with every column except the result's own ID, in the order in which the table is
  defined. That is the method of the analytics results. So **case starts and ends are covered**: periods depend on
  them. A comparison and a clustering contain their grouping's checksum in place of its ID.
- Left out: the IDs of the result, its dataset and its grouping, the cache key and the dataset's fingerprint, the time of creation, and library versions. So one log
  imported as CSV, JSON and XES gives one checksum.
- The versions of Pulse, Python and Polars are stored beside each result and are in neither key nor checksum.
  This meets ADR-0012's third rule for this module.
- Recomputing a stored result must give the stored checksum. If it does not, the job fails and nothing is
  overwritten.

### Execution

One job table with a `kind`, one lease binding, one pipeline and one Celery task serve all three.
The protocol is that of ADR-0021 and ADR-0030: idempotent requests, one live job per cache key,
fencing, a `REPEATABLE READ` snapshot, publication in one transaction that holds the dataset
`FOR KEY SHARE`, and a reconciler. This is a fourth copy of the pipeline skeleton (TB-13).

A comparison and a clustering read only the stored grouping, never events.

### Tables

Nine, in three additive migrations. Whole numbers name activities and variants inside one grouping, so
a sequence costs four bytes a step.

| Table | Rows | Primary key | Other index | Why it exists |
| --- | --- | --- | --- | --- |
| `variant_job` | Requests | `id` | Unique live `cache_key`; `(dataset_id, created_at)` | Leases, progress and errors, which change; results never do |
| `variant_grouping` | Groupings | `id` | Unique `cache_key`; `(dataset_id, created_at, id)` for the paged list | Identity, configuration, totals and checksum of one result |
| `variant_activity` | Activities of the log | `(grouping_id, number)` | Unique `(grouping_id, activity)`, to resolve the names in a filter | Names behind the numbers, and how often each is a step or another event |
| `variant` | Variants | `(grouping_id, number)` | Unique `(grouping_id, position)`: the ranking's order, and a guard against duplicates | The sequence and its counts, once instead of once per case |
| `variant_case` | Cases | `(grouping_id, case_id)` | `(grouping_id, variant_number, case_id)`: a variant's cases in 0.06 ms, and the foreign key | The assignment itself. Filters, comparisons and every drill-down read it |
| `variant_comparison` | Comparisons | `id` | Unique `cache_key`; `(grouping_id, created_at, id)` | Both filter definitions, totals and checksum |
| `variant_comparison_item` | Variants on either side | `(comparison_id, place)` | Unique `(comparison_id, variant_number)` | The outcome as it was computed, in display order |
| `variant_clustering` | Clusterings | `id` | Unique `cache_key`; `(grouping_id, created_at, id)` | Budgets, scope, and what was left out |
| `variant_cluster_member` | Up to 3,000 | `(clustering_id, max_edits, variant_number)` | None: 1,000 rows are read at once | The representative and distance, for each threshold |

Considered and left out, with the measurement: an index on case start (6.5 ms without it, 0.6 ms with it,
for 7 MB per million events), an index on a comparison's class (2.3 ms without it), and a separate
variant UUID (nothing in scope reads it; a variant is named by its grouping and number).

**Relationships.** Everything hangs from the dataset through `ON DELETE CASCADE`: dataset to grouping, grouping
to its rows, comparisons and clusterings, and those to theirs. Each of these foreign keys is the start of an
index, so a deletion never scans. A case also has a foreign key to its variant. Two references are
deliberately *not* foreign keys:

- **Comparison items and cluster members name a variant by number.** A foreign key would repeat the
  grouping's ID on every row. The publishing transaction checks the numbers, no row changes afterwards,
  and both sides leave with the same grouping.
- **A job names its grouping and not its outcome.** It goes with its dataset, and the outcome's ID follows
  from the cache key.

**Immutability.** A trigger refuses every `UPDATE` of the eight result tables. Rows leave only by cascade.

**Retention.** None in this phase: a result stays until its dataset is deleted, and nothing removes old
versions, comparisons or clusterings. TB-06 decides that for all modules together. In demo mode visitors only read
prepared results: every request for a computation is a write, and the write guard refuses it (ADR-0013).

Sizes measured on tables of this shape, indexes included
([evidence](../engineering/ai-engineering/phase-05/evidence/README.md), section 4): about 34 MB for a grouping of a million
ITSM events, 41 MB for 98,000 cases that nearly all differ, about 15 MB for a comparison of 98,000 variants, and 0.4 MB
for a clustering. They grow with cases and variants: a million events in three-step cases, all different, would need
about three times as much.

**Provenance.** A case row names its dataset and case, not its events. ADR-0032 asks for event IDs on every
observation. Here the observation *is* the whole case, whose events are read by its case ID, so a list of IDs would only
repeat them.

### Limits

| Limit | Value | Beyond it |
| --- | --- | --- |
| Events | 1,000,000 (`PULSE_VARIANTS_MAX_EVENTS`) | Refused when requested (`dataset-too-large`) and by the worker |
| Attempts, lease | 3 and 600 s | As for analytics |
| Steps of one sequence | No own limit; bounded by the events | Lists send the first 30 steps and the length; the steps of one variant are paged |

The event limit is an initial value. It stands only once the benchmark has confirmed a million events
within the memory budget; otherwise it is lowered before release.

### Checked before publication

Grouping:

- the cases of all variants, plus the cases without a step, are the dataset's cases, each exactly once;
- the steps of all cases, plus the other events, are the dataset's events;
- numbers and positions are complete, unique and in their defined order, and ranks follow from the counts;
- the order-dependent cases of all variants are the grouping's total.

Comparison:

- the cases of all rows add up, for each side, to the selected cases of its filter, and so do the order-dependent ones;
- selected, borderline, without a step and out add up to all cases, for each side;
- places are complete, every variant with a selected case has one row, only a `common` one is `unsure`, and `could_be`
  is set exactly for `undetermined` and names a variant that the other side holds, borderline cases included.

Clustering, for each threshold:

- every variant that takes part has one row; a representative names itself, at distance 0;
- every member is within the threshold of its representative, which is ranked before it;
- the variants that take part, are too long, are too rare or are left alone add up to all variants.

A violation fails the job (`invariant_violation`) and stores nothing.

## Alternatives considered

- **SQL over events on every request**, with a table for filter definitions. The smallest footprint and
  fast enough today. Rejected for the three reasons in the context.
- **Store the grouping, compute the rest on request** (six tables). Comparisons would be instant. Rejected:
  their outcome could not be shown after a change of the comparison code, and the check would run in
  the API.
- **One result with everything in it.** Fewer tables. Rejected: a new clustering budget would copy every
  case row and orphan the comparisons.
- **Steps as rows** instead of an array: a million rows more, and nothing queries a single step.
- **Extracting the shared pipeline first (TB-13).** Sound, and planned before Phase 06. Rejected inside this
  phase, because it changes three working modules.

## Consequences

- A comparison takes a short job instead of being instant.
- Storage grows with every comparison (TB-06). The page lists existing ones, so that the same question is not
  asked twice.
- Event Log Management does not change, and neither does the event table.
- A lease fix has to be made four times until TB-13 is done.
