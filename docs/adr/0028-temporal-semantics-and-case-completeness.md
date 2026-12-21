# ADR-0028: Temporal metric semantics, case completeness and censoring

- Status: Accepted (architectural review 04, 2026-12-18); its known limitation TB-02 is
  corrected by ADR-0038
- Date: 2026-12-14
- Amended by: [ADR-0038](0038-completeness-tie-at-last-instant-follows-lifecycle-pairing.md)
  (accepted 2026-12-21), for the tie check at a case's last instant. Results of algorithm
  version 1.1.0 and later follow it; stored 1.0.0 results keep the check described here.

## Context

Phase 04 measures time. An event log records instants at which something was observed.
It does not record how long work took, unless the source says when work began and ended.
It does not say whether a case was finished when the log was extracted. Two analyses of
the same log can disagree on "how long cases take" only because they define it
differently. Each measure needs a definition that names the events it comes from, and a
statement of what it cannot show.

## Decision

**Clock and unit.** Every duration is computed from timestamps in UTC as a whole number of
**microseconds**, in 64-bit integers. Sums use 128-bit integers. No floating point is
involved between a timestamp and a statistic. The API returns integer microseconds; the
interface formats them.

**Order.** Events are taken in the canonical order of discovery (ADR-0014, ADR-0018): case
by UTF-8 bytes, then timestamp, then source position. Records out of time order in the
source are put in time order, so every interval is from an earlier event to a later one.
**No duration is ever negative**; a checked invariant refuses any result where one would
be.

**Measures, and what each is.**

| Measure | Definition | What it is not |
| --- | --- | --- |
| Inter-event elapsed time | Time from an event to the next event of the same case: one value per adjacent pair, grouped by the model transition that counts that pair | Processing time of either activity, or a dependency between them |
| Observed case span | First to last event of a case with two events or more | Throughput: an open case may continue after the log ends |
| Case throughput | The observed span of the cases a declared policy calls complete, with two events or more | Defined without a policy |
| Activity processing time | From a `start` to the `complete` paired with it (ADR-0029) | Available for an activity without start events |
| Waiting time | From the latest earlier finished execution in the case to a paired start (ADR-0029) | What the execution waited *for*: with parallel work the earlier completion may be unrelated |
| Rework | An activity executed more than once in a case; an execution is an event without lifecycle, or with `complete` (the XES default) | A judgement that the repetition was wasteful |

Nothing is inferred beyond these: no causality, no dependency, no processing time from an
interval between observations.

**Edge cases.**

- *Equal timestamps:* two events of a case at the same instant are 0 µs apart. Their
  order is the source order. Results count the events that share an instant with another
  event of their case, so the reader knows where order was not observed.
- *Single-event cases:* their span is 0 and says nothing about duration. Spans and
  throughput leave them out and count them (`single_event`).
- *Duplicate-looking events:* events identical to another of their case in activity,
  lifecycle, time and resource. They are kept, as imported, and counted.
- *Out-of-order source records:* put in time order; never negative.
- *Open cases:* see completeness, below.

**Completeness is declared, never assumed.** The last event of a case is not proof that
the business process finished. A **completion policy** is part of each request:

- *End activities* (any number). A case is complete when its last event is a *finished*
  execution of one of them. A `start` of an end activity does not finish the case.
- *Start activities* (optional, only with end activities). A complete case must also
  begin with one of them. A case that does not may have begun before the log did.

Each case gets one status:

| Status | When |
| --- | --- |
| `complete` | Both checks pass |
| `open` | The last event is not a finished end activity: right-censored, abandoned, or neither; the log cannot tell |
| `missing_start` | The first event is not a declared start activity |
| `undetermined` | No policy is declared; or events tied at the first or last instant disagree about the check (`tied_last_events`, `tied_first_events`), so the outcome depends on an order the log did not record |

Rules apply in that order: `open` first, then `missing_start`, then `undetermined`. Without
a policy, case throughput is **unavailable** (`no_completion_policy`), never computed over
all cases. The observed span is always available, and is labelled as observed.

**Every aggregate states its population.** Each measure reports how many observations it
*considered*, how many were *eligible* and make its distribution, and how many were
*excluded*, by reason. Eligible plus excluded equals considered; an invariant checks it.
Missing data is never treated as zero: a measure with nothing eligible has no
distribution, and an unavailable measure says why.

## Alternatives considered

- **The last event as the case's end.** It is simple and common, and it reports open cases
  as fast, finished ones, which biases throughput towards short. Rejected.
- **Completion by an inactivity horizon** (a case idle for longer than *t* before the
  extraction is complete). It is a heuristic, and its threshold would be a hidden
  assumption about the process. It may be added later as a declared policy, never as a
  default.
- **Seconds as floating point.** Rounding varies between platforms, and sums of millions of
  values lose precision. Rejected for integer microseconds.

## Consequences

- Throughput needs a decision from the reader: which activities end a case. The interface
  offers the observed end activities to choose from, and the result states its policy.
- Logs without lifecycle data give spans, inter-event times and rework, and no processing
  or waiting time. The interface says so.
- Each policy names a different result (ADR-0030). Changing the policy is a new
  computation, not an edit.

## Review 04 qualifications (2026-12-18)

Accepted at the [final architectural review of Phase 04](../engineering/ai-engineering/readiness/phase-04-review.md) with these
qualifications. Backlog entries are in the [technical backlog](../engineering/technical-backlog.md).

- **Known limitation (TB-02): an end activity's tied start and complete make the case
  `undetermined`.** The completeness check counts only finished events as ends at the
  last instant. When a case's end activity records a start and a complete at the same
  last timestamp, the two disagree, so the case is `undetermined` with reason
  `tied_last_events` and leaves throughput. ADR-0029 already orders a start before its
  own complete at the same instant; this record's tie check does not use that order
  yet. The outcome is visible and explained, never a wrong number. **The correction is
  mandatory before Phase 05**, carried by Phase 04.1.
  *Corrected on 2026-12-21:* under
  [ADR-0038](0038-completeness-tie-at-last-instant-follows-lifecycle-pairing.md) (algorithm
  version 1.1.0), a start that every order of that instant pairs with a complete there no
  longer counts as a possible last event. Where the order would decide, the case stays
  `undetermined`.
