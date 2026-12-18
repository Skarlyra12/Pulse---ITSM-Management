# ADR-0038: The completeness check at a case's last instant follows lifecycle pairing

- Status: Proposed
- Date: 2026-12-18
- Amends: ADR-0028 (tie check at the last instant)

## Context

ADR-0028 declares a case `complete` only when its last event is a finished execution of an
end activity. When several events of a case share the last timestamp, the order between
them is not recorded, so the check counts the events at that instant and those that are a
finished execution (lifecycle `complete`, or none) of an end activity. If some but not all
are, the case is `undetermined` with reason `tied_last_events`. This is
`case_observations` in `engine/temporal.py`; the reference implementation's
`case_statuses` (`engine/reference.py`) states the same rule.

ADR-0029 orders events of one activity that share an instant: completes that close
executions already open go first, then the starts, then any further completes. "An
execution cannot end before it begins." A `start` and its own `complete` at one instant
are therefore ordered, with the complete last.

The two records disagree. An end activity that records its `start` and its `complete` at
the case's last second (the usual shape of a second-resolution log) has two events at the
last instant. The complete is finished and the start is not, so the check calls them
disagreeing and the case is `undetermined`, although ADR-0029 already says which came
last. Throughput leaves such cases out. The outcome is visible and explained, never a
wrong number, but it removes ordinary finished cases from throughput. Architectural
review 04 (finding 2) recorded it as TB-02 and made its correction mandatory before
Phase 05. The owner approved the rule below at G1 of Phase 04.1 (2026-12-18).

ADR-0028 and ADR-0029 are accepted and immutable (ADR-0001, ADR index). A changed decision
gets a new record. This record amends ADR-0028's tie check; the pointer from ADR-0028 to
this record is added when this record is accepted.

## Decision

### Rule

At a case's last instant, a `start` that ADR-0029 pairs with a `complete` at **that same
instant** cannot be the case's last event: an execution cannot end before it begins. Every
other event at the last instant can be the case's last event.

The **candidates** at the last instant are the events that can be last: all of them except
those paired starts. Then:

| Candidates | Status of the end check |
| --- | --- |
| Every candidate is a finished execution of an end activity | passes: `complete` (subject to the start check) |
| No candidate is | `open` |
| Some are, some are not | `undetermined`, reason `tied_last_events` |

The order of the rules is unchanged: `open` first, then `missing_start`, then
`undetermined` (`tied_last_events` before `tied_first_events`). Without a policy, every
case stays `undetermined` (`no_policy`).

A paired start is removed only from the *candidates*. It is not removed from the case: it
still counts in the case's events, in its span and in every other measure.

### Which pairing decides

The pairing is the result's own: the one ADR-0029 produces for this result's lifecycle
pairing policy (`resources: disambiguate` or `ignore`), with no second, separate pairing
rule for completeness. A start is removed from the candidates when, and only when, the
result's pairing makes it one paired execution with a complete at the same instant.
Unpaired and ambiguous starts are never removed.

### Ambiguous pairing

A start and a complete that ADR-0029 marks ambiguous (`overlapping_executions`,
`resources_differ`, `suspended_or_resumed`) are not paired, so the log does not say that
the complete ends that start. The start stays a candidate. At the last instant it is not a
finished execution, so a case with an ambiguous start there and a finished end event is
`undetermined` (`tied_last_events`), and a case with no finished end event is `open`. The
rule never claims an order that the pairing itself declines to claim.

Likewise a start never completed (`missing_complete`), and a start whose complete is at a
different instant, stays a candidate; a complete with no open start (`missing_start`) is a
candidate, as every complete is.

### Resource policy

- Under `disambiguate` (the default), a start and a complete recorded by two different
  resources are not taken to be one execution (`resources_differ`). Both are ambiguous, so
  the start stays a candidate and the case is `undetermined` where the pairing would have
  made it `complete`.
- Under `ignore`, resources are never consulted. The same pair is paired as a hand-over
  and the start is removed from the candidates.
- **Case status can therefore differ between the two policies** for the same events. This
  is intended and is not an inconsistency: the policy is already part of the result's
  identity (ADR-0030), so the two results are two results.
- Pairing that resources settle (ADR-0029: every event of an overlapping cluster names a
  resource and each resource's own events alternate start, complete) is used as it stands.

### Simultaneous events at the last instant

- **Of one activity.** ADR-0029's same-instant order applies. A complete first closes an
  execution already open from an earlier instant; the starts follow; a complete pairs with
  a start of that instant only after every earlier open execution is closed. The start of
  a new execution at the last instant, with no complete left for it, can be last (E4).
  Two completes, or a complete without lifecycle and a `complete`, are both finished
  executions and both candidates.
- **Of several activities.** Events of different activities are unordered, as before: no
  pairing exists between them, so each is a candidate. A finished end event next to any
  event that is not (another activity's complete, an unpaired start, a start of another
  activity) leaves the case `undetermined` (E3).
- Only a start can leave the candidates. A `complete`, an event without lifecycle, and
  every other lifecycle value (`schedule`, `assign`, `suspend`, `resume`, `withdraw`,
  `ate_abort`) is always a candidate. An activity without start events anywhere in the
  log is not lifecycle-recorded (ADR-0029) and has no pairing: all its events are
  candidates, as today.

### Deterministic behaviour

The same events give the same status, whatever their source record order. ADR-0029 puts
each instant in a fixed arrangement (completes closing open executions, starts, remaining
completes) before pairing, so a complete written before its own start at the same instant
pairs with it as if written after (E2). The status depends on which events exist at the
last instant, their activities, lifecycles and, under `disambiguate`, their resources. It
does not depend on the order in which same-instant events were written. The reference
implementation is held to this in the property test, which shuffles events within an
instant.

### Unchanged

- **The first-instant check** (`tied_first_events`). It reads activity names only, never a
  lifecycle, so the events of one activity never disagree there: a start activity's start
  and complete at the first instant are both of a start activity (E7).
- Events of different activities stay unordered.
- Statuses (`complete`, `open`, `missing_start`, `undetermined`) and reasons
  (`no_policy`, `tied_last_events`, `tied_first_events`) keep their names and meanings.
- The observed span, throughput's eligibility rules (a case with two events or more),
  and the accounting invariants (eligible plus excluded equals considered).

### Identity and stored results (ADR-0030)

- `ALGORITHM_VERSION` becomes **1.1.0** (case statuses, and so throughput populations,
  can change for the same events). `RESULT_SCHEMA_VERSION` stays **1**: the tables and
  the shape of the values are unchanged.
- The normalized configuration names the rule in its temporal section
  (`TEMPORAL_POLICY`): a new key `last_instant_tie` with the value
  `"a start paired with a complete at the same instant cannot be last"`. Because the
  configuration is part of the cache key, same inputs under 1.1.0 give a new `cache_key`
  and so a new result ID. The key and its value are fixed by T2; its presence is what
  this record requires.
- Results computed under 1.0.0 stay stored and readable as computed. They are never
  recomputed, altered or migrated (the immutability triggers of ADR-0030 stand), and
  their reported algorithm version stays 1.0.0.
- A 1.0.0 job still live at the upgrade fails with `algorithm_version_mismatch` (the
  worker's existing check) and is requested again; the request produces a 1.1.0 result.
- No migration and no contract change are required.

### Worked examples

Each is one case of the tie-at-end fixture T2 writes. The completion policy declares the
end activity `Close`; E7 also declares the start activity `Open`. "Was" is 1.0.0.

| # | Events of the case at its last instant | Status now | Was | Changes |
| --- | --- | --- | --- | --- |
| E1 | `Close` start and `Close` complete, both at the last instant, written in that order | `complete` | `undetermined` (`tied_last_events`) | yes |
| E2 | The same, the complete written before the start | `complete` | `undetermined` (`tied_last_events`) | yes |
| E3 | E1 plus another activity's complete at that instant | `undetermined` (`tied_last_events`) | `undetermined` | no |
| E4 | An earlier `Close` start; at the last instant a `Close` complete and a new `Close` start | `undetermined` (`tied_last_events`): the complete closes the earlier start, and the new start, with no complete left, can be last | `undetermined` | no |
| E5 | E1 with the start by one resource and the complete by another | `undetermined` (`tied_last_events`) under `disambiguate` (`resources_differ`); `complete` under `ignore` | `undetermined` under both | under `ignore` only |
| E6 | Only a `Close` start at the last instant | `open` | `open` | no |
| E7 | A start activity `Open` has a start and a complete at the first instant; the case ends with a `Close` complete alone | `complete` | `complete` | no |

E3 and E4 stay `undetermined` because a candidate is not finished. E6 stays `open`
because the only candidate is an unfinished start. The seven existing analytics fixtures
produce byte-identical results under 1.1.0 (none has a paired start at its case's last
instant); T2 states this as evidence.

## Alternatives considered

- **The order-only rule** (apply ADR-0029's same-instant order without its pairing: the
  last event at the instant is the last in that order). It claims an order the log does
  not record whenever the pairing itself is ambiguous: in E4 the order would put the new
  start last and pick `open`; in E5 it would pick `complete` under both policies although
  `disambiguate` refuses to pair the two events. It also makes case status ignore the
  resource policy that governs every other duration. Rejected: a status must not be more
  certain than the pairing it relies on.
- **Ignoring every start at the last instant.** It is simple and fixes E1 and E2, but it
  claims an unpaired or ambiguous start was not last. E6 would become `complete`, with a
  start as the only evidence of what ended the case, and E4 and E5 would lose their
  disagreement. Rejected: it turns an unknown into a finding.
- **Keeping the limitation** (ADR-0028's current text, TB-02). Rejected by the owner:
  finished cases leave throughput and the two records disagree about one instant.

## Consequences

- Throughput includes cases whose end activity records its start and complete in the
  same second. Populations under 1.1.0 can be larger than under 1.0.0 for the same log;
  a reader comparing the two must compare results of one algorithm version. T4 shows each
  result's engine version.
- Case status is no longer independent of the resource policy: it can differ between
  `disambiguate` and `ignore`. The result identity already separates them, and the
  conservative direction holds: an ambiguous pairing never makes a case more complete
  than the log supports.
- Case statuses and the pairing are computed together: T2 computes executions before
  case observations. The reference implementation is rewritten from this text, not from
  the engine's code, and the property test compares engine and reference under both
  resource policies.
- Old results of 1.0.0 stay readable and can disagree with new ones for the same log; the
  `algorithm_version` on each result tells them apart.
- ADR-0028's pointer to this record is added when this record is accepted (review of
  Phase 04.1, G3). Until then ADR-0028 and ADR-0029 stand as accepted, and this record
  is *Proposed*; the engine is not changed before it is approved at GX-1.
