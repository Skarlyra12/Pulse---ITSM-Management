# ADR-0039: A variant is the sequence of a case's completed activities, in source order

- Status: Accepted (G2 of Phase 05, 2026-12-22)
- Date: 2026-12-21

## Context

Phase 05 groups cases that "ran the same way". The glossary says a variant is "the set of cases
whose traces have the same sequence of activities". That leaves three questions open, and each
one changes the numbers:

- **Which events count?** A log can record a start, a suspension and a completion of one activity. An
  event without a lifecycle value is common, and means a completion (XES, ADR-0028).
- **In which order?** Events of a case that share an instant have no recorded order. ADR-0014 keeps
  their source order as "a deterministic convention, not a claim about causal order". A sequence is
  made of order, so the convention decides which variant a case belongs to (TB-17).
- **What is the denominator** of "12% of cases", when some cases have nothing that counts?

Measured for this record ([evidence](../engineering/ai-engineering/phase-05/evidence/README.md)): on
`itsm-tiny`, the source order gives three variants, and refusing an order inside an instant gives
four. With an arbitrary export order and dates only, one synthetic log has 587 variants instead of
33.

## Decision

### Steps

A **step** is an event whose lifecycle is `complete`, or that has no lifecycle value. It is the
*execution* of ADR-0028. Nothing else is a step:

| Lifecycle value | Step | Why |
| --- | --- | --- |
| none | yes | XES's default is a completion. In a log without lifecycle values, every event is a step |
| `complete` | yes | The activity finished |
| `start`, `schedule`, `assign`, `reassign`, `suspend`, `resume` | no | Work announced or in progress |
| `autoskip`, `manualskip`, `withdraw`, `ate_abort`, `pi_abort` | no | The activity did not complete |
| `unknown` | no | The source says it does not know |

- The rule is applied event by event. A log may mix both forms, and an activity with a bare event
  *and* a `complete` event has two steps. That is ADR-0028's rule for executions, and rework counts
  the same way.
- **No pairing is involved.** Overlapping, unmatched or ambiguous lifecycle events (ADR-0029) do not
  change a variant. A `complete` without a start is a step. A start without a `complete` is not.
- A step takes its place at the time it completed, not when it started.

### Sequence and variant

The **sequence** of a case is the list of its steps' activity names, ordered by timestamp, then source
position (the canonical order of ADR-0014). Names are compared exactly, as they were imported.
Repeated activities are kept, next to each other or not: one repetition and two are two variants.

A **variant** is the set of cases with the same non-empty sequence. Equality compares the sequences
themselves. A hash may speed it up but never decides it.

### Same-instant order

An **instant** is a timestamp, to the microsecond, at which a case has at least one step.

- A case is **order-dependent** when one of its instants holds steps of two different activities. Then
  another order of the same events would give another sequence. Steps of one activity at one instant
  do not make a case order-dependent.
- The **form** of a case is its list of instants in time order, each with its steps as a multiset. It is
  what the log recorded, without the convention. A case that is not order-dependent has only one possible
  sequence, so its form is written with one step per instant.
- Two cases are **order-compatible** when some order inside their instants gives both the same
  sequence. The definition is over all orders. This walk is equivalent, and linear in the steps:

  ```text
  if the two forms have a different number of steps: not compatible
  repeat until both are used up:
      take the next instant of a form whenever nothing is left of its current one
      let S be what is left with fewer steps, and L the other (equal sizes: either)
      if S is not contained in L, counting repetitions: not compatible
      remove S from L and from itself
  compatible
  ```

  Whichever instant ends first has to lie inside what remains of the other. The relation is
  symmetric, but **not transitive**: it is asked of pairs of cases and never used to group them.

The sequence keeps the source order, so it agrees with the process map. Every variant and every result
shows its number of order-dependent cases. What a comparison may claim is ADR-0041's subject.
The rule's name, `source_order`, is part of the configuration, so another rule can be added as a new
result.

### Ranking

Variants are ordered by cases, most first, and then by their sequence: activity names compared one by
one in UTF-8 byte order, with a sequence before any longer one that begins with it. The order is total.

- **Position** is the place in that order: 1, 2, 3, 4. It is unique.
- **Rank** is one plus the number of variants with more cases: 1, 2, 2, 4. Variants with equal counts are
  marked as tied, as in ADR-0031.
- **Number** is a variant's place when all sequences of the result are sorted, whatever their counts.
  It never changes with a filter, so a filtered ranking orders by cases and then by number.

### Counting, exclusions and denominators

Every event and every case is accounted for:

- events = steps + events that are not steps, the latter by lifecycle value;
- cases = cases with at least one step + **cases without a step**.

**Relative frequency** is a variant's cases divided by the cases *with at least one step* in the same
selection. Cases without a step have no sequence, so they are in neither number. Their effect is
always shown: the result states both totals, so a reader sees that "40% of 90 cases with a completed
activity" is 36% of all 100. Shares are sent as two whole numbers and never rounded by the API.

Also stated on every result: the activities that never appear as a step, the cases that have events
other than steps, and the order-dependent cases. Each number of cases opens onto those cases.

## Alternatives considered

- **Every event is a step, by activity.** Nothing is left out, but each start and complete pair reads as
  a repetition.
- **Activity and lifecycle value.** It matches the default graph (ADR-0018). Sequences double in
  length, and cases differ because of how they were logged, not how they ran.
- **Paired executions, ordered by start.** Closest to "what was worked on", but ambiguous cases would
  have no sequence, and the module would depend on Process Analytics.
- **Steps of one instant as one unordered step.** It claims nothing. It also separates equal behaviour
  by chance: two cases that ran A then B differ when one was fast enough to share a second. It
  disagrees with the map. It suits logs with dates only and can be added later.
- **Sorting an instant by activity name.** It invents an order the source does not contain. ADR-0018
  rejected it for the same reason.

## Consequences

- **This differs from ADR-0018 on purpose.** That record refused to drop lifecycle events from the
  *map*, because the dropped events would be untraceable. Here they are counted, listed by value and
  reachable through their cases. A map and a variant list of one log can therefore show different
  totals; the page states its rule.
- A log that records only starts has no variants. The page says why instead of showing an empty list.
- An arbitrary export order still splits variants in the ranking. It is shown, not removed. TB-17 stays
  open for the outputs of ADR-0018 and ADR-0029.
- The glossary gets entries for step, sequence, form, order-dependent and order-compatible, and a
  precise "variant".
- Changing any rule here is a new algorithm version (ADR-0040).
