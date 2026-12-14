# ADR-0018: Directly-follows graph semantics and limitations

- Status: Accepted (Phase 02 review, with the corrections of findings F-07 to F-12)
- Date: 2026-12-14

## Context

A directly-follows graph looks simple, but every count depends on choices: event order,
what a node is, how lifecycle events are treated, and where a case begins. Each choice
must be explicit and reproducible, and the graph must not be read as more than it is.

## Decision

**Order.** Each case's events in canonical order: `case_id` in byte order, then
`timestamp`, then `source_sequence` ([ADR-0014](0014-event-storage-ordering-immutability.md)).
Equal timestamps keep their source order. That is a convention, not a claim about which
event happened first; the quality report says where it applies.

**Projection: what a node is.** Every event counts under both policies; none is dropped
or merged into another.

| Projection | Node | Start and complete of one activity |
| --- | --- | --- |
| `activity_lifecycle` (default) | (activity, lifecycle transition); events without one form their own node | Two nodes, joined by an edge |
| `activity` | activity | Two occurrences of one node; a self-loop wherever one directly follows the other |

The projection is part of the configuration, so it enters the model's identity
([ADR-0019](0019-process-model-identity.md)). Provenance applies the same projection
([ADR-0020](0020-provenance-and-drill-down.md)).

**Counts.**

- A node's *occurrences* are the events projected onto it. Its *cases* are the distinct
  cases with at least one such event.
- An edge counts every pair of adjacent events in the same case: one *occurrence* per
  pair. Its *cases* are the distinct cases with at least one such pair. A pair repeated
  within one case adds to occurrences but not to cases.
- A node's *starts* and *ends* count the cases whose first or last event it is. These are
  the observed boundaries of what the log recorded, not necessarily where the business
  process began or ended.
- No transition ever crosses a case boundary.

**Kept as observed:** repeated activities, self-loops, rework loops, single-event cases
(a node with a start and an end, and no edge), disconnected components, and several start
and end activities.

**Invariants** (for N events in C non-empty cases), tested and checked before
publication:

1. node occurrences sum to N;
2. edge occurrences sum to N − C;
3. starts sum to C, and ends sum to C;
4. every edge joins existing nodes;
5. every node and edge occurs at least once;
6. distinct-case counts never exceed occurrences, nor C;
7. for each node, incoming occurrences + starts = occurrences;
8. for each node, outgoing occurrences + ends = occurrences.

**Empty log.** N = C = 0 gives the empty graph, which satisfies every invariant.
Published datasets always hold at least one event, so the service never meets it.

## What a DFG does not say

- **Not causality.** A → B means B was recorded directly after A in some case, nothing
  more.
- **No gateways.** Concurrency and exclusive choice look the same: two activities done
  in parallel appear as A → B and B → A, just like a loop. No BPMN, Petri net or gateway
  semantics are inferred.
- **No time.** Edges carry frequencies, not durations; performance analysis is Phase 04.
- **No simplification.** Every node and edge is kept. Filtering and layout are Phase 03.

The model page states these limits next to the numbers.

## Alternatives considered

- **`activity` as the default.** It reads more simply, but it merges start and complete
  events into one label and turns them into self-loops without the user asking. Rejected
  as the default; available on request.
- **Dropping lifecycle events other than `complete`.** That changes N, and the dropped
  events would be untraceable. Rejected.
- **Tie-breaking by activity name instead of source order.** It invents an order the
  source does not contain. Rejected (ADR-0014).

## Consequences

- Six hand-calculated fixtures (`datasets/synthetic/dfg-fixtures`) and the invariants pin
  these semantics; changing any of them changes results and needs a new algorithm
  version.
- Readers get exactly what the log shows, with no interpretation added. Interpretation
  belongs to later algorithms, each with its own ADR.
