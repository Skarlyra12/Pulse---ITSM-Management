# ADR-0022: Discovery resource limits and analytical complexity

- Status: Accepted (Phase 02 review, with the corrections of findings F-07 to F-12)
- Date: 2026-12-14

## Context

Discovery reads every event of a dataset, and its result grows with the number of
distinct activities and transitions. Hostile or merely unusual logs, such as millions of
events, thousands of activities, dense transition graphs or very long cases, must not
exhaust a worker, the database or the browser. A limit must never quietly produce a
smaller, wrong graph.

## Decision

**Every limit is explicit, and exceeding one is an error with a stable code.** Graph
elements are never dropped to fit; filtering belongs to Phase 03.

| Limit | Default | Checked | Exceeded |
| --- | --- | --- | --- |
| `PULSE_DISCOVERY_MAX_EVENTS` | 2,000,000 (the ingestion record limit) | At request time and again by the worker | `422 dataset-too-large`; job `too_many_events` |
| `PULSE_DISCOVERY_MAX_ACTIVITIES` | 5,000 | After grouping nodes, before building edges | Job `too_many_activities` |
| `PULSE_DISCOVERY_MAX_TRANSITIONS` | 100,000 | After grouping edges, before building the model | Job `too_many_transitions` |
| Page size of every list | 1–500 (default 100) | API validation | `422` |
| `PULSE_PROVENANCE_TIMEOUT_MS` | 5,000 | Statement timeout on each provenance query | `503 provenance-timeout` |
| `PULSE_DISCOVERY_MAX_ATTEMPTS` | 3 | On claim | Job `attempts_exhausted` |

**Responses are bounded by pagination, not by truncation.** A model response holds its
identity and totals; activities, transitions and provenance come in keyset pages. The
largest response is one page.

**Complexity**, for N events, C cases, V activities and E distinct transitions:

| Stage | Time | Memory |
| --- | --- | --- |
| Retrieval (`COPY` into Polars) | O(N) | O(N): the CSV buffer, then the frame |
| Ordering | O(N log N) | O(N) |
| Projection, boundaries, adjacent pairs | O(N) | O(N) |
| Node and edge aggregation (hash group-by, distinct cases) | O(N) expected | O(V + E) groups, plus distinct-case sets |
| Invariants, identities, canonical serialization | O((V + E) log(V + E)) | O(V + E) |
| Persistence (`COPY`) | O(V + E) | O(1) streamed |
| Activity provenance page | O(page) index range | O(page) |
| Transition provenance page | O(k log N), k ≤ the source activity's occurrences | O(page) |

Long cases add no superlinear cost: adjacency is a shift over the ordered frame, not a
per-case loop. Dense graphs are bounded by E ≤ min(V², N − C) and by the transition limit.
Distinct-case counts need hash sets; their size is bounded by the number of (element,
case) pairs, at most N.

**Concurrent workloads** share the worker pool with ingestion. Peak memory per discovery
is measured (about 0.48 KiB per event above the process base; 587 MiB at 1M events) and
added to the [resource budget](../operations/resource-budget.md), with the same sizing
rule: concurrency × peak + main process < container limit.

## Alternatives considered

- **Truncating to the top-K activities or transitions.** It hides behaviour and breaks
  the invariants. Rejected for this phase: filtering is an explicit, interactive operation
  in Phase 03, applied to a complete model.
- **Streaming aggregation without materialising events.** It would make memory O(V + E),
  but ordering needs the whole log, or a database-side ordering that is measured
  separately. The measured footprint does not justify it yet; it is the next step if
  larger logs are needed.

## Consequences

- A dataset that is too large or too rich is refused with a message that names the limit
  and the actual value (for example *4 distinct activities exceed the limit of 3*).
- The defaults fit the measured high-cardinality stress log (2,000 activities, 80,000
  transitions); raising them is a configuration change, documented with its memory cost.
