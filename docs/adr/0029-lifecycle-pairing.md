# ADR-0029: Lifecycle pairing: which start and which complete form one execution

- Status: Accepted with qualifications (architectural review 04, 2026-12-18)
- Date: 2026-12-14

## Context

Processing time needs to know when an execution began and when it ended. XES records this
as lifecycle transitions (`start`, `complete`, and others) on separate events. Nothing in
an event says which `start` a `complete` closes. When executions of the same activity
overlap in a case, or a start or a complete is missing, a pairing rule decides the
durations. A rule that guesses invents data. Matching by activity name alone assumes that
there is never more than one execution of the activity at a time.

## Decision

**Which activities.** Only *lifecycle-recorded* activities take part: those with at least
one `start` event in the log. For any other activity the log records when executions
ended, never when they began, so its processing and waiting times are **unavailable**
(`no_start_events`). They are never computed from completions alone.

**What takes part.** Events of a lifecycle-recorded activity with lifecycle `start`,
`complete`, or none. An event without lifecycle counts as a `complete`, as in XES.
`suspend` and `resume` are noted (below). Other transitions (`schedule`, `assign`,
`withdraw`, `ate_abort` and the rest) are not pairing events; an aborted execution's
start is therefore never completed.

**Order.** Per case and activity, events are taken in time order. At the same instant,
completes first close the executions already open; then the starts; then any further
completes. An execution cannot end before it begins. An execution already open ends
before another begins at that instant, so back-to-back executions recorded to the second
stay sequential: complete at 10:00, start at 10:00. A complete written before its own
start at the same instant still pairs with it, with a duration of 0. Within each kind, the
source order is kept. (A first rule that put every start before every complete at an
instant turned back-to-back executions into overlaps; the code review of the phase found
it, and the `lifecycle-ties` fixture holds the corrected rule.)

**Clusters.** A *cluster* runs from a start until every start in it has a complete, counted
as executions open: +1 at a start, -1 at a complete.

- **At most one open at a time:** each start pairs with the complete that follows it.
- **Two or more open at once:** the log does not say which complete ends which start.
  - Under `resources: disambiguate` (the default), resources may settle it. This happens
    when every event of the cluster names a resource and each resource's own events
    alternate start, complete. The pairs are then made per resource.
  - Otherwise every event of the cluster is **ambiguous** (`overlapping_executions`).

**Resources.** Under `disambiguate`, a start and a complete recorded by two different
resources are not taken to be one execution. Both are ambiguous (`resources_differ`):
they may be two executions each missing an end, or one handed over. Under `ignore`,
resources are never consulted: such a pair is paired as a hand-over, and overlapping
executions stay ambiguous.

**Interruptions.** A `suspend` or `resume` of the activity in the case makes every cluster
of it ambiguous (`suspended_or_resumed`). Without a defined treatment, the time from start
to complete would include the interruption.

**Unpaired events.** A complete with no open start is `missing_start`. A start never
completed is `missing_complete`. Neither has a duration.

**Accounting.** Each row of the result is one paired execution or one event that could not
be paired. So `2 × paired + missing_start + missing_complete + ambiguous` equals the start
and complete events of the recorded activities; an invariant checks it. Processing time
*considers* every row and is *eligible* for the paired ones. Its exclusions are
`missing_start`, `missing_complete` and `ambiguous`.

**Waiting.** For a paired execution: the time from the latest earlier *finished* execution
in the case, of any activity, to its start, in canonical order. The execution's own
complete never counts, even when the source wrote it first. With nothing finished earlier
in the case, there is no waiting time (`first_in_case`). With work in parallel, the
earlier completion need not be what the execution waited for. The measure is the case's
recorded idle time before the start, not a dependency.

## Alternatives considered

- **First in, first out** (or last in, first out) for overlaps. Either produces a duration
  for every complete, and neither is supported by the events: the two give different
  durations for the same log. Rejected: ambiguity is reported instead.
- **Matching by activity name only.** It treats every activity as one execution at a time.
  It holds for many logs and silently fails for the rest. Kept as the special case of a
  cluster with one execution open.
- **Inferring missing starts** from the previous event of the case. That is the
  inter-event time again, presented as processing time. Rejected.

## Consequences

- Logs whose overlapping executions carry resources get processing times. Logs without
  resources get them only where executions do not overlap, and the ambiguous remainder is
  counted and listed.
- The rule is independent of the graph projection (ADR-0018). It works on activities and
  lifecycle values, so both projections of a log give the same executions.
- An independent reference implementation, written separately and compared under
  property-based tests, holds the engine to these rules.

## Review 04 qualifications (2026-12-18)

Accepted at the [final architectural review of Phase 04](../engineering/ai-engineering/readiness/phase-04-review.md) with these
qualifications. Backlog entries are in the [technical backlog](../engineering/technical-backlog.md).

- Its same-instant order (a start before its own complete) governs. ADR-0028's
  completeness check is aligned with it under TB-02, mandatory before Phase 05.
  *Done on 2026-12-21* by
  [ADR-0038](0038-completeness-tie-at-last-instant-follows-lifecycle-pairing.md), which reads
  this record's pairing and does not change it.
- Tests do not yet assert the earlier event a waiting time cites
  (`previous_event_id`), and the property test leaves waiting times and ambiguity
  reasons out of the comparison with the reference implementation (TB-12).
