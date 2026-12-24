# ADR-0045: A case conforms when every admissible order of its steps is a run of the model, and deviates when none is

- Status: Proposed
- Date: 2026-12-24
- Approved by the owner at G1 (2026-12-24) as the basis of Phase 06; every point that this text puts to the owner
  at G1 was decided as recommended ([record](../engineering/ai-engineering/phase-06/g1-decision.md)). The status
  stays *Proposed* until the phase is accepted.

## Context

A conformance check says whether a case followed a reference model (ADR-0044). Events of a case that share an
instant have no recorded order: ADR-0014 keeps their source order as "a deterministic convention, not a claim about
causal order". A check is made of order, so the convention could decide the answer (TB-17).

The owner decided the semantics at G0 (2026-12-24, [record](../engineering/ai-engineering/phase-06/g0-decision.md)):
conforming when **all** admissible orders fit, deviating when **none** fits, undetermined when they disagree or when
the evaluation cannot be completed; the three are mutually exclusive, their counts and denominators are shown, an
uncertain case is never silently conforming, and a completed case that violates the model is told apart from an
incomplete observation and from a computational limit.

Measured on the three committed logs, which hold no deviation
([G1 measurements](../engineering/ai-engineering/phase-06/evidence/g1-measurements.txt), section 3):

| Clean cases | ITSM | Order-to-cash | Onboarding |
| --- | --- | --- | --- |
| As recorded, to the second: conforming; undetermined | 70; 30 | 100; 0 | 100; 0 |
| Clock rounded to the hour | 0; 100 | 18; 82 | 100; 0 |
| Dates only | 0; 100 | 0; 100 | 2; 98 |

No clean case is deviating in any row. The 30 ITSM cases are incidents created by monitoring: "Register incident"
and "Categorise" share a second, and the model allows only one of the two orders.

## Decision

### What is checked

- A **step** is a completed activity, and the **form** of a case is its instants in time order, each with its steps
  as a multiset: both exactly as ADR-0039 defines them. Events that are not steps are counted and never assessed.
- An **admissible order** of a case is a sequence of all its steps that keeps the time order of its instants and
  puts the steps inside each instant in any order. A case whose instants each hold one activity has one admissible
  order. The order in which the source wrote the events is one of the admissible orders, and decides nothing below
  but one thing.
- **The verdict, its reason, the mark, the cost and the alignment are functions of the form**, and so are the
  fitness figures and every total. Two cases with the same form get the same of each.
- **The one thing that belongs to the source** is which event a deviation names: a deviation row holds the positions
  of events in the source file ("Events", below). The same case written in another order has the same deviations,
  and they can name other positions.
- A **case without a step** has no form. It is not assessed: it has no verdict, and it is counted beside the three
  verdicts, as ADR-0039 counts it beside the variants.
- An activity of the log that the model does not name is a step like any other. No run holds it.

**Made exact during implementation** (coordinator, 2026-12-24, on a question of the engine's author). "Exactly as
ADR-0039 defines them" includes that record's last sentence on forms: a case that is not order-dependent has one
possible sequence, so its form is written with one step per instant. A case with one activity twice at one instant
and a case with that activity at two instants therefore have **one form**, with instants of one step each, as the
stored variant grouping has. A case that is order-dependent keeps its instants as recorded, also an instant that
holds one activity twice. Verdict, mark, cost and points are the same under either way of writing; only the number
of forms and their instants column depend on it.

### The three verdicts

For a case with at least one step, with the runs of ADR-0044:

| Verdict | When |
| --- | --- |
| `conforming` | **Every** admissible order is a run |
| `deviating` | **No** admissible order is a run |
| `undetermined` | Some admissible order is a run and another is not (reason `order`), or the check of the case was not completed (reason `limit`, ADR-0046) |

Each case with a step has exactly one verdict. A case whose check was not completed is undetermined with the reason
`limit`, whatever a completed check would have said. An undetermined case always carries its reason, and the two
reasons are counted apart everywhere.

### A deviating case that may be incomplete

The log does not say whether a case is finished. So a deviating case carries one of two marks:

| Mark | When | What it says |
| --- | --- | --- |
| `may_be_incomplete` | Some admissible order is the beginning of a run | In at least one admissible order every step so far can be explained, and in no order does the case reach an end of the model. It may be unfinished, or its last steps may be missing |
| `cannot_be_completed` | No admissible order is the beginning of a run | In no admissible order can the recorded steps be explained as the beginning of a run, whatever comes later |

Neither mark says that the steps of the case fit the model: for a form with several admissible orders that would
state as fact what one order supports. The pages use these words.

The mark depends on the form only. Both marks are counted wherever deviating cases are counted, and each opens onto
its cases. A case that may be incomplete is a deviating case in every count, and so in case fitness. Whether it is
deviating with this mark, or undetermined, is **put to the owner at G1**: the approved D7 asks that it is told
apart and leaves the way open. Measured over every single skipped step of the three logs, `may_be_incomplete` marks 100 of 530 deviating
skips in ITSM, 100 of 600 in order-to-cash and 100 of 791 in onboarding: as many as there are cases, since skipping
a case's last step leaves the beginning of a run. No swapped and no repeated step is marked so (G1 measurements,
section 3).

### How a verdict is found

The definition above is normative. This walk is equivalent and never tries the orders one by one.

A **point** of a form is "all earlier instants read, and some of the steps of one instant read": the instant and the
multiset of its steps already read. The point where an instant is fully read is the point where the next one begins.
A form of *L* steps with one activity in each instant has *L* + 1 points.

1. Start with the pair of the first point and the model's start state.
2. From a pair (point, state), each step of the instant that is not yet read leads to the next point. If the state
   allows the step's activity, the pair of that point and the following state is **reachable**. If it does not, an
   order has **failed**.
3. At the last point: the case is `conforming` when no order failed and every reachable state may end; `deviating`
   when no reachable state may end, with `may_be_incomplete` when some pair of the last point is reachable and
   `cannot_be_completed` when none is; otherwise `undetermined` with the reason `order`.

The walk uses the multiset of each instant and never an order of it. The number of reachable pairs of a form, the
first pair included, is the unit of the check's budget (ADR-0046). With A, B and C in parallel and all three at one
instant, 8 pairs are reachable and the case is conforming.

### Alignments: what a deviating case would need

An **alignment** of a form with the model is a list of moves. Each move has a kind and an activity:

| Move | Log | Model |
| --- | --- | --- |
| `synchronous` *a* | Reads one step of activity *a* | Takes *a* |
| `extra` *a* | Reads one step of activity *a* | Does not move |
| `missing` *a* | Reads nothing | Takes *a* |

An alignment is **valid** when the activities of its synchronous and extra moves, in their order, are an admissible
order of the form, and the activities of its synchronous and missing moves, in their order, are a run. Its **cost**
is the number of its extra and missing moves. The **cost of a form** is the least cost of a valid alignment, over
every admissible order. It is 0 exactly when some admissible order is a run, and never more than the steps of the
form plus the shortest run of the model.

Among the valid alignments of least cost, the **canonical alignment** is the first in this order: two alignments are
compared move by move from the start, and at the first place where they differ the one with the smaller move comes
first. A move is smaller by its kind, `synchronous` before `extra` before `missing`, and then by its activity name
in UTF-8 byte order. Two different alignments of least cost always differ at some place, because neither can be the
beginning of the other, so the canonical alignment is unique.

An alignment is computed for deviating forms only. Its extra and missing moves are the **deviations** of every case
with that form. Read in words, the rule keeps a recorded step where it can, calls a recorded step extra before it
supposes one that was not recorded, and places a missing step as late as the model allows.

Worked examples (G1 measurements, section 4b). The ITSM model is the document of ADR-0044. The onboarding model
is: Sign contract, then Create employee record, then in parallel "Create accounts, then one or more Grant access
rights", "Prepare workplace" and "Order equipment, then Deliver equipment", then First working day.

| Model and case | Verdict | Canonical alignment |
| --- | --- | --- |
| ITSM; …, Resolve, Resolve, Close | deviating, cannot be completed | Cost 1: the second Resolve is `extra`. Calling the first one extra, or a Reopen missing between them, costs 1 as well |
| ITSM; Register and Categorise at one instant, then Assign, Resolve; no Close | deviating, may be incomplete | Cost 1: Register, Categorise, Assign, Resolve synchronous, then Close `missing`. The same whichever of the two was written first |
| Onboarding; no "Prepare workplace" | deviating, cannot be completed | Cost 1: "Prepare workplace" is `missing` between "Deliver equipment" and "First working day", the last of the five places where it fits |
| A, then either B, C, D, E or F; the case A, B | deviating, may be incomplete | Cost 2: A synchronous, B `extra`, F `missing`. Completing B, C, D, E would cost 3 |
| A, B and C in parallel; A and B at one instant, then A | deviating, cannot be completed | Cost 2: A, B synchronous, the second A `extra`, C `missing` |

**A deviation is a convention where the cost is a fact.** The cost of a case is exact. Which step is named, and
where a missing step is placed, is the rule's choice whenever several alignments are equally short. The page says so
on every list of deviations, as it says that an order inside an instant is not recorded.

**Events.** A case's synchronous and extra moves are matched to its events instant by instant: within an instant,
the steps of one activity are taken in source order (ADR-0014). That again is a convention, and it only chooses
which of several equal steps is named. An extra step names its event. A missing step has no event (ADR-0012, rule
2): it names the case, and the events of the nearest moves before and after it that read a step, where they exist.

An event is named by its position in the source file, so this part of a result belongs to the file and not to the
form. An ITSM case by the hour, with Register, then Categorise, then Assign and Resolve in one hour and no Close, is
deviating with Close missing after Resolve, however it was written. Written "Assign, Resolve", the Resolve is the
fourth record of the case; written "Resolve, Assign", it is the third. The deviation is the same and names another
position.

### Fitness

With *C* conforming, *D* deviating and *U* undetermined cases, and *S* = *C* + *D* + *U* the cases with a step:

- **Case fitness** is *C* divided by *C* + *D*: the share of the decided cases that conform. It is shown with *C*,
  *D* (and how many of them may be incomplete), *U* by reason, *S* and the cases without a step. The page also
  states the range over all cases with a step: at least *C* of *S* conform, and at most *C* + *U* of *S*.
- **Alignment fitness** of one case is 1 − cost ÷ (its steps + the shortest run of the model). For a result it is
  1 − (the sum of the costs) ÷ (the sum of those worst costs), over the conforming cases, whose cost is 0, and the
  deviating cases whose alignment was computed. It is a ratio of sums, not a mean of ratios.
- Undetermined cases are in neither figure. A deviating case whose alignment was not computed (ADR-0046) counts in
  case fitness and is left out of alignment fitness. Both are counted beside the figure.
- **When no case is in a figure's population, the figure does not exist.** The API sends no number, and the page
  says that no case could be decided. It never shows 0 or 1.
- The API sends the whole numbers behind every figure and no rounded value.

### Per activity

For each activity: how many extra and how many missing deviations name it, and in how many cases, over the
deviating cases whose alignment was computed. The result also lists the activities of the log that the model does
not name, and the activities of the model that no step of the log has.

### Not decided here

Precision is not defined by this record. The owner deferred it beyond v1.0 at G1 (2026-12-24, TB-30 in the
technical backlog; alternatives, below). Rules on data, time and resources are
not conformance in this phase.

## Alternatives considered

- **Conforming when the written order fits, with a mark when another order would not** (the brief's
  recommendation, D6). The owner chose the stricter reading: a case that only some orders explain is undetermined.
  In the clean ITSM log that is 30 of 100 cases.
- **Deviations in the written order.** This is what the owner approved as D5 at G0, where the least cost over
  every order stood under "not in this phase". The verdict would not depend on the written order, but the number of
  deviations would. Measured: with the clock rounded to the hour, 28 changed ITSM cases need more deviations as
  written than in their best admissible order, and 66 with dates only; none to the second, and none in the other two
  logs. Taking the least over every admissible order makes the cost, the alignment and alignment fitness functions
  of the forms. Only the positions of the events that a deviation names still belong to the source file. **This
  changes an approved decision and is put to the owner at G1.**
- **A case that may be incomplete as `undetermined`**, with a third reason, instead of `deviating` with a mark.
  The log cannot tell an unfinished case from one whose last step is missing, so this reading claims less. It also
  never reports a skipped last step. The owner's definition of deviating, "no admissible order fits", covers these
  cases, so they stay deviating and are told apart by the mark. This is put to the owner at G1. **Choosing this
  alternative is not a switch:** it needs a correction round before the first task starts, in this record (the
  verdict table, the marks, both fitness populations), the roadmap's exit sentence, the words of the interface, the
  `reason` column with its check constraint, the format of the hand verdicts and the first acceptance criterion.
- **A case without a step as deviating or undetermined.** Its only order is the empty one, which is the beginning
  of every run. Rejected: ADR-0039 keeps such cases out of every denominator, and a case of which nothing was
  completed has shown nothing to assess.
- **`missing` before `extra` in the order of moves.** It would read "a Reopen was not recorded" for two Resolve in
  a row. Rejected: an extra step names an event, and a missing one names nothing.
- **Costs other than 1, or a move that replaces one activity by another.** No evidence supports other weights, and
  a replacement is one extra and one missing step.
- **Token-based replay.** Outside Phase 06 by the owner's decision (D3). It needs a Petri net and, by the
  literature (not measured here), can report missing tokens for a sequence that fits.
- **Precision in this phase.** Proposed for deferral, for four reasons of unequal weight (G1 measurements,
  section 6, and the G0 brief):
  1. *Its population empties.* It is computed from conforming cases only: 70, 100 and 100 of 100 to the second;
     0, 18 and 100 by the hour; 0, 0 and 2 with dates only. This is the strong reason.
  2. *Its definition is open* for a conforming case with several admissible orders, where "what the case did next"
     is not recorded. So far that is a gap in the definition more than in the numbers: by the hour on onboarding,
     three readings give 1,185 of 1,322, 1,504 of 1,677 and 1,892 of 2,102, which is 0.896, 0.897 and 0.900. They
     part only with dates only, where they rest on 2 cases.
  3. *It tells little about a declared model.* At G0 the three scenario models scored between 0.897 and 0.986.
     Only the directly-follows graph stood apart, at 0.526 on onboarding, and graphs as models are outside this
     phase.
  4. *Its scope* is a slice of its own: a record, a table and migration, API, a page section, fixtures and a
     reference function (plan, section 13).

  The proposal: precision is deferred beyond v1.0, with a backlog row. It is worth taking up if models discovered
  from a log are ever added, because that is where the figure has something to tell. Such models stay in no
  roadmap phase; this proposal does not place them in one.

## Consequences

- A log with a coarse clock gives few conforming cases: none in two of the three logs with dates only. That is what
  such a log supports, and the page says so.
- The ITSM scenario shows 30 undetermined cases in 100 at full precision. The demo will show them.
- Conformance does not reproduce the sequence of the variant explorer for a case with same-instant steps. Where the
  page shows such steps, it shows them as one instant.
- The glossary gets entries for reference model, run, admissible order, verdict and alignment. "Token-based replay"
  stays in it, as not built and not planned; the token-based fitness formula leaves it. "Undetermined" now has three
  meanings in Pulse: a status of case completeness (ADR-0028), a class of a variant comparison (ADR-0041) and this
  verdict. The glossary names all three.
- Changing any rule here is a new algorithm version (ADR-0046).
