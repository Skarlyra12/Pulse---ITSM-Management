# ADR-0038: The completeness check at a case's last instant follows lifecycle pairing

- Status: Proposed
- Date: 2026-12-18
- Amends: ADR-0028 (tie check at the last instant)

> **Amended 2026-12-21** by the owner's G2 decision of Phase 04.1, option C (finding R-2).
> The first text of this record said that case status does not depend on the order in which
> same-instant events were written. That was false under `disambiguate`: when several
> completes of one activity share the instant, which complete ADR-0029 pairs with a start
> follows the source order, and with it whether the start leaves the candidates. ADR-0028
> defines `undetermined` as the outcome that depends on an order the log did not record, so
> the rule now reads: a start leaves the candidates only when **every** order of the events
> of that instant pairs it with a complete there; otherwise it stays a candidate. ADR-0029's
> pairing is not redesigned and no pairing row changes. The version stays 1.1.0 (never
> released); the `last_instant_tie` value changes. Status stays Proposed: the owner decides
> it at G3.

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
Phase 05. The owner approved a pairing-based rule at G1 of Phase 04.1 (2026-12-18), the
first text of this record at GX-1 (2026-12-20) and the rule below at G2 (2026-12-21).

ADR-0028 and ADR-0029 are accepted and immutable (ADR-0001, ADR index). A changed decision
gets a new record. This record amends ADR-0028's tie check; the pointer from ADR-0028 to
this record is added when this record is accepted.

## Decision

### Rule

At a case's last instant T, a `start` leaves the candidates only when **every order of the
events of that instant** makes ADR-0029's pairing (under the result's own resource policy)
join it to a `complete` at T as one paired execution: an execution cannot end before it
begins. If some orders do and others do not, the log does not say, and the start stays a
candidate. The order in which the source wrote the events never decides a status. Every
other event at the last instant can be the case's last event.

The **candidates** at the last instant are the events that can be last: all of them except
those starts. Then:

| Candidates | Status of the end check |
| --- | --- |
| Every candidate is a finished execution of an end activity | passes: `complete` (subject to the start check) |
| No candidate is | `open` |
| Some are, some are not | `undetermined`, reason `tied_last_events` |

The order of the rules is unchanged: `open` first, then `missing_start`, then
`undetermined` (`tied_last_events` before `tied_first_events`). Without a policy, every
case stays `undetermined` (`no_policy`).

A removed start leaves only the *candidates*. It is not removed from the case: it still
counts in the case's events, in its span and in every other measure.

### Which pairing decides

The pairing is the result's own: the one ADR-0029 produces for this result's lifecycle
pairing policy (`resources: disambiguate` or `ignore`), with no second, separate pairing
rule for completeness. A start is removed from the candidates when, and only when, the
result's pairing makes it one paired execution with a complete at the same instant **in
every order of the events of that instant**. Unpaired and ambiguous starts are never
removed, and neither is a start that some orders pair and others do not.

Only the order among the completes of one activity at T can matter. A start at T can pair
with a complete at T only after every execution open from before T is closed, so its
cluster holds events of T only, and orders at earlier instants never matter. The result
status is the status every order agrees on, and `undetermined` (`tied_last_events`) when
orders disagree; a case whose status did not depend on the order keeps its status.

**Equivalent form.** Under `ignore` no order matters: with one start and a complete left
for it, the start is paired in every order; with two or more starts they overlap and are
ambiguous in every order. Under `disambiguate`, let n be the starts of the activity at T,
c its finished events (completes, with or without lifecycle) at T, k the executions of the
activity open before T, m = c - min(k, c) and u = min(n, m). Without an interruption
(ADR-0029: `suspend`, `resume`), a start is paired in every order exactly when m > 0 and
one of these holds:

- n = 1, and the start names no resource or every one of the c finished events names the
  start's resource or none;
- n > 1, every start names a resource and all are distinct, c = u (every complete of the
  instant takes part), all completes name distinct resources that are among the starts'
  resources, and the start's resource is among them;
- n > 1, every start names a resource and all are distinct, u = 1, and all c completes
  name the start's own resource.

The first statement (every order) is normative; this form is its equivalent, checked by
brute force against the reference pairing, and is the shortcut an implementation may use.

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
  made it `complete`. The same holds when only some orders of several completes pair the
  start (E11 to E13, E16, E17).
- Under `ignore`, resources are never consulted. The same pair is paired as a hand-over
  and, with one start and a complete left for it, the start is removed from the candidates
  in every order. Two or more starts of one activity at T overlap and stay ambiguous in
  every order (E15).
- **Case status can therefore differ between the two policies** for the same events. This
  is intended and is not an inconsistency: the policy is already part of the result's
  identity (ADR-0030), so the two results are two results.
- Pairing that resources settle (ADR-0029: every event of an overlapping cluster names a
  resource and each resource's own events alternate start, complete) is used as it stands.

### Simultaneous events at the last instant

- **Of one activity.** ADR-0029's same-instant order applies to each order of the events:
  a complete first closes an execution already open from an earlier instant; the starts
  follow; a complete pairs with a start of that instant only after every earlier open
  execution is closed. The start of a new execution at the last instant, with no complete
  left for it, can be last (E4). Two completes, or a complete without lifecycle and a
  `complete`, are both finished executions and both candidates. Which of several completes
  of the activity comes first is not recorded, so the start is removed only where every
  such order pairs it (E11 to E17).
- **Of several activities.** Events of different activities are unordered, as before: no
  pairing exists between them, so each is a candidate. A finished end event next to any
  event that is not (the complete of an activity that is not an end activity, or a start of
  any activity that some order leaves unpaired there) leaves the case `undetermined` (E3).
- Only a start can leave the candidates. A `complete`, an event without lifecycle, and
  every other lifecycle value (`schedule`, `assign`, `suspend`, `resume`, `withdraw`,
  `ate_abort`) is always a candidate. An activity without start events anywhere in the
  log is not lifecycle-recorded (ADR-0029) and has no pairing: all its events are
  candidates, as today.

### Deterministic behaviour

Case status is independent of the order of same-instant events, under both policies. The
status depends on which events exist at the last instant, their activities, lifecycles and,
under `disambiguate`, their resources, on the executions open before that instant, and on
any suspend or resume of the activity in the case; it does not depend on the order in which
the same-instant events were written. ADR-0029 puts each instant in a fixed arrangement
(completes closing open executions, starts, remaining completes), so a complete written before its own start pairs
with it as if written after (E2); and where the arrangement leaves several completes in
the source order, the status is the one every order agrees on, `undetermined` when they
disagree. The reference implementation is held to this in the property test, which
shuffles events within an instant.

Case status is the only output this record makes independent of the order. Everything else
keeps the canonical order of ADR-0018, ADR-0028 and ADR-0029, unchanged from 1.0.0:

- **Which complete an execution pairs with**, at any instant, and so the paired and
  ambiguous counts and the processing times (TB-17).
- **Waiting times**, also of an execution whose pairing is certain, when another activity
  completes at the instant it starts.
- **The displayed first and last event**; `last_event` stays ADR-0028's canonical last
  event (finding R-6, example E2).
- **Transitions, their elapsed times and the rankings built on them.**

A reader can therefore see a paired execution at T in the executions table of a case that
is `undetermined`: the table shows the pairing of the order the source wrote, the status
declines to rely on it because another order would not pair the same way.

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
  `"a start that every order of its instant pairs with a complete there cannot be last"`.
  Because the configuration is part of the cache key, same inputs under 1.1.0 give a new
  `cache_key` and so a new result ID, and a development result computed before this
  amendment has another key. The version stays 1.1.0 because 1.1.0 was never released or
  merged. The key and this value are fixed by this record.
- Results computed under 1.0.0 stay stored and readable as computed. They are never
  recomputed, altered or migrated (the immutability triggers of ADR-0030 stand), and
  their reported algorithm version stays 1.0.0.
- A 1.0.0 job still live at the upgrade fails with `algorithm_version_mismatch` (the
  worker's existing check) and is requested again; the request produces a 1.1.0 result.
- No migration and no contract change are required.

### Worked examples

E1 to E10 are cases of the tie-at-end fixture T2 writes; E11 to E17 are cases of the
`tie-order` fixture. The completion policy declares the end activity `Close`; E7 also
declares the start activity `Open`. "Was" is 1.0.0.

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
produce identical observations and aggregates under 1.1.0 (none has a paired start at its
case's last instant; the version and the configuration differ, so the results are not
byte-identical); T2 states this as evidence.

#### The `tie-order` fixture (E11 to E17)

Events are of `Close` at the last instant T, unless stated. Statuses are given as
`disambiguate` / `ignore`; "written" is the source order of the completes.

| # | Events | Status | Why |
| --- | --- | --- | --- |
| E11 | Start by R1; completes by R2, then R1 | `undetermined` / `complete` | Written R2 first, the start meets a complete of another resource (`resources_differ`); written R1 first, it pairs. Orders disagree, so the start stays a candidate. Under `ignore` it pairs with the first complete in both orders. |
| E12 | E11 with the completes written R1, then R2 | `undetermined` / `complete` | The source order pairs the start, but the other order does not: the status is the same as E11. |
| E13 | Start by R1; a complete with no resource and one by R2 | `undetermined` / `complete` | A complete with no resource is compatible with R1 and R2 is not: pairs in one order, not the other. |
| E14 | Start by R1; two completes, one by R1 and one with no resource | `complete` / `complete` | Both completes are compatible with R1: the start pairs in every order, and both candidates are finished. |
| E15 | Starts by R1 and R2; completes by R2 and R1 | `complete` / `undetermined` | Two executions overlap. Under `disambiguate` each resource's events alternate start, complete, so the pairs are made per resource in every order; under `ignore` they stay ambiguous (`overlapping_executions`). |
| E16 | Starts by R1 and R2; completes by R1, R2 and R1 | `undetermined` / `undetermined` | Under `disambiguate` the third complete is left over in one order and consumed in another, which breaks R1's alternation: orders disagree. Under `ignore` the starts overlap in every order. |
| E17 | An earlier `Close` start by R1; at T completes by R1 and R2 and a start by R2 | `undetermined` / `complete` | The first complete written closes the earlier start. R1 first leaves R2 for the new start (paired); R2 first closes the R1 start across resources and leaves R1 for the new R2 start (both ambiguous). Under `ignore` the new start pairs in every order. |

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
- **Option A: document the exception.** Keep the earlier rule (the source-order pairing
  decides) and state that, under `disambiguate`, status can follow the source order of
  same-instant completes. Rejected: ADR-0028 defines `undetermined` as the outcome that
  depends on an order the log did not record, so a status that follows that order would
  claim more than the log supports.
- **Option B: change ADR-0029's pairing** so that completes of one instant are taken in a
  canonical order (for example by resource). Rejected: it redesigns an accepted record and
  changes pairing rows, processing and waiting times of results already computed, for a
  problem that completeness can handle by being conservative.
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
- The rule is conservative: where pairing depends on an order the log did not record, the
  case is `undetermined` and throughput leaves it out, as 1.0.0 did. It never makes a case
  more complete than every order supports.
- Case statuses and the pairing are computed together: T2 computes executions before
  case observations. The reference implementation is rewritten from this text, not from
  the engine's code, and the property test compares engine and reference under both
  resource policies.
- Old results of 1.0.0 stay readable and can disagree with new ones for the same log; the
  `algorithm_version` on each result tells them apart.
- ADR-0028's pointer to this record is added when this record is accepted (review of
  Phase 04.1, G3). Until then ADR-0028 and ADR-0029 stand as accepted, and this record
  is *Proposed*.
