# ADR-0020: Provenance and drill-down

- Status: Proposed (Phase 02)
- Date: 2026-12-14

## Context

[ADR-0012](0012-deterministic-traceable-analytics.md) requires every figure to trace back
to source events. A DFG node with a million occurrences cannot carry its event IDs in the
model, and an API response cannot list them all. The brief rules out unbounded arrays of
event IDs inside graph responses.

## Decision

**Query provenance on demand from the event store, with the model's own semantics.**
Nothing per event is stored with the model. Four paginated endpoints answer from the
`event` table:

| Question | Query |
| --- | --- |
| Which events count for this activity? | Events of the dataset with that activity (and lifecycle, under `activity_lifecycle`), in canonical order |
| Which cases contain it? | The same rows, grouped by case, with a count per case |
| Which event pairs count for this transition? | For each source-activity event, the event that directly follows it in its case (a `LATERAL` lookup of the next event in canonical order); kept if it matches the target |
| Which cases contain it? | The same pairs, grouped by case |

The projection and ordering are those of the model, so the pages add up to its counts:
the events of an activity total its occurrences, its cases total its case count, and the
same holds for transitions. A test checks this for every node and edge of four fixtures,
under both projections.

**Bounded and indexed.**

- `ix_event_activity (dataset_id, activity, case_id, timestamp, source_sequence)` serves
  an activity's events already in canonical order; lifecycle is a residual filter.
  `ix_event_trace_order` serves the next-event lookup.
- Keyset pagination only (`limit` ≤ 500): canonical order for events and pairs, case ID
  for cases.
- Every provenance query runs under a statement timeout (`PULSE_PROVENANCE_TIMEOUT_MS`,
  default 5 s). A query that exceeds it ends with `503 provenance-timeout`, never with a
  partial page.

**Cost.** An activity page reads one index range: O(page). A transition page scans
source-activity events until the page is full, with one index lookup each: O(k log N),
where k is at most the source activity's occurrences. The worst case is a rare
transition out of a frequent activity. Measured latencies are in the
[discovery benchmark](../benchmarks/phase-02-discovery.md).

## Alternatives considered

| Option | For | Against |
| --- | --- | --- |
| Event-ID arrays in the model | One read | Unbounded; ruled out by the brief |
| A per-model table of transition occurrences (N − C rows each) | Indexed pages for any edge | Storage and write time proportional to N for every model and projection; duplicates the event store |
| Precomputed "next event" column on `event` | Constant-time adjacency | Ties the event store to one projection; events are immutable once published |

## Consequences

- Every count on a model page links to the exact events behind it.
- Ingestion maintains one more index on `event`. Measured: a 1M-event import went from
  16.9 s to 23.2 s (+37%), paid once per dataset
  ([benchmark](../benchmarks/phase-02-discovery.md#effect-on-ingestion)).
- A rare transition out of a very frequent activity can be slow to page; the timeout
  bounds it, and the error says so. If that becomes common, the per-model table above is
  the next step, decided with measurements.
