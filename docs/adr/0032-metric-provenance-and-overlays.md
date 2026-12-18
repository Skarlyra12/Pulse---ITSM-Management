# ADR-0032: Metric provenance, reconciliation, and overlays on graph views

- Status: Accepted with TB-01 deferred (architectural review 04, 2026-12-18)
- Date: 2026-12-14

## Context

ADR-0012 requires every number to lead back to its source events. A distribution's
evidence is a set of observations: cases, executions, pairs of events. Showing times on
the explorer means joining analytics to a graph view. That join must be scoped, so that it
never describes elements outside the view, and bounded, so that it never ships every
metric of a large model.

## Decision

**Observations are stored with the result**, so each aggregate's evidence is exactly what
it was computed from:

| Table | One row per | Behind |
| --- | --- | --- |
| `analytics_case` | case: first and last event (IDs, activities, times), span, status and reason, rework executions | Case throughput, observed span, completeness, case rework |
| `analytics_execution` | paired execution, or lifecycle event that could not be paired: start and complete events (IDs, times, resources), duration, the earlier completion and waiting time, status and reason | Processing and waiting times |
| `analytics_rework` | activity executed more than once in a case, and how often | Activity rework |

**Pairs are not stored.** The evidence of a transition's elapsed time is discovery's own
provenance of that transition (ADR-0020). It uses the same adjacency, and the elapsed time
of each pair is computed as it is listed. This avoids storing one row per adjacent pair,
up to two million per result.

**Drill-down** is paginated with scoped keyset cursors (Phase 02, F-10):

- cases, filterable by status and rework, by case ID or longest span first;
- an activity's executions, filterable by status;
- an activity's rework cases;
- a transition's event pairs with their elapsed times.

Every row carries the IDs of its events. No response holds an unbounded list of event IDs.

**Reconciliation** is tested, not assumed. An integration test pages through every
provenance list of a result and checks:

- the counts reproduce the aggregates;
- the values reproduce every distribution, through the independent reference statistics.

This covers case statuses, throughput and spans, each transition's pairs, each activity's
executions by status, and rework counts.

**Overlays.** `GET /analytics/{id}/overlay` takes a graph view's thresholds and returns the
metrics of exactly the activities and transitions that view shows, in its order. It is
scoped by three identities:

- the analytics result (ID and checksum);
- the model (ID and graph checksum);
- the view (`view_id`, ADR-0027).

The view is computed as `GET /models/{id}/graph` computes it, and refused the same way
when too large. Nothing outside it is sent. Overlays are not part of the graph-view
payload, whose size and benchmarks are unchanged. A `view_id` names the view, never the
overlay: the overlay's identity is the analytics result's (ADR-0027, F-15).

**In the explorer**, the time measure takes its result from the URL (`analytics`), or the
model's newest result. A result whose model is not the one explored is refused with a
message, never drawn.

## Alternatives considered

- **Storing every adjacent pair with its elapsed time.** Pair drill-down could then sort by
  duration, at the cost of up to two million rows per result. It duplicates evidence
  discovery already provides. Deferred until sorting pairs by duration is needed.
- **Recomputing cases and executions on request.** Lifecycle pairing needs a whole case's
  events, and a request cannot page through a computation. Rejected in favour of stored
  observations.
- **Metrics inside the graph-view response.** That widens every view, analytics or not, and
  ties the view contract to analytics versions. Rejected.

## Consequences

- Results take storage proportional to cases and lifecycle events. Persistence is measured
  in the Phase 04 benchmark.
- An overlay request recomputes its view, so it costs as much as the view (ADR-0027, F-16),
  plus two indexed reads.

## Review 04 qualifications (2026-12-18)

Accepted at the [final architectural review of Phase 04](../engineering/ai-engineering/readiness/phase-04-review.md) with these
qualifications. Backlog entries are in the [technical backlog](../engineering/technical-backlog.md).

- **Not every displayed figure drills down yet (TB-01, deferred by the owner).** The
  result page's quality and lifecycle counts have no observation list; rework rows
  carry no event IDs, although the decision says every row carries the IDs of its
  events; the UI lists no executions for an activity without lifecycle events. The
  reconciliation test covers cases, transitions, one activity's executions and rework,
  on one dataset. The README and the threat model were corrected to say so.
- **The explorer's waiting ranking is model-wide.** It lists elements hidden by the
  current filter and labels them so, although this record's context says the explorer
  never describes elements outside the view. Accepted as designed: the ranking is a
  model-level figure, and the labels keep it apart from the view's own figures.
- The activity page shows a waiting time without the earlier execution it was
  measured from (TB-08).
