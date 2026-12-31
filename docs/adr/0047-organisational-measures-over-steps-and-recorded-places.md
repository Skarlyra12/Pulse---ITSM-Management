# ADR-0047: Organisational measures are counted over steps, and a handover only between places whose resource the log fixes

- Status: Accepted (owner, G2 of Phase 07, 2026-12-31)
- Date: 2026-12-29
- Approved by the owner at the design gate (2026-12-29) as the basis of Phase 07, with guardrails that this text
  carries under "Workload", "Return" and "What is not claimed"
  ([record](../engineering/ai-engineering/phase-07/g1-decision.md)). Accepted with the phase at G2
  ([record](../engineering/ai-engineering/phase-07/g2-decision.md)).

## Context

Phase 07 adds the resource perspective: who hands over to whom, who appears in the same cases, how much each
resource did, and which cases come back to a resource ("ping-pong"). The glossary's planned entry says that R₁ hands
over to R₂ "when an event by R₂ directly follows an event by R₁ in the same case". That leaves open what the earlier
phases had to settle for their own measures:

- **Which events count?** A log can record a start and a complete of one activity (ADR-0029, ADR-0039).
- **What if a resource is missing?** The `resource` field is optional (ADR-0014).
- **In which order?** Events of a case that share an instant have no recorded order. ADR-0014 keeps their source
  order as "a deterministic convention, not a claim about causal order", and ADR-0045 made the rule of the product:
  an order that the log does not record is never implied.

Measured for this record on the committed logs ([output](../engineering/ai-engineering/phase-07/evidence/p07-measurements.txt)
of the [script](../engineering/ai-engineering/phase-07/evidence/p07_measurements.py)):

| | ITSM, 100 cases | Order-to-cash, 100 | Onboarding, 100 |
| --- | --- | --- | --- |
| Steps; of them without a resource | 571; 175 | 636; 130 | 812; 0 |
| Neighbouring pairs: handovers, same resource, resource not recorded, order not recorded | 110, 171, 190, 0 | 306, 0, 230, 0 | 511, 201, 0, 0 |
| The same with the clock rounded to the hour | 66, 144, 128, 133 | 143, 0, 99, 294 | 454, 190, 0, 68 |
| The same with dates only | 2, 11, 3, 455 | 0, 0, 33, 503 | 68, 53, 0, 591 |
| Handovers if steps without a resource were skipped | 110 | 406 | 511 |
| Cases that return to a resource | 1 | 0 | 75 |

Two things stand out. With a coarse clock most pairs cannot be read. And 75 of 100 onboarding cases "return" to a
resource although nobody sent anything back: three teams work on a case at the same time, and their steps alternate.

## Decision

### Steps, resources and places

- A **step** is a completed activity, exactly as ADR-0039 defines it. A start, a suspension and every other event
  that is not a step is counted by lifecycle value and takes no part. So a start and a complete of one activity are
  one step, at the time of the complete, with the resource of the complete.
- The **resource** of a step is the event's `resource` field as imported, compared exactly. A step whose event has
  none has the value "not recorded". A step with a resource is an **attributed step**.
- An **instant** is a timestamp of a case with at least one step, and an **admissible order** a sequence of all
  steps of a case that keeps the time order of its instants (ADR-0039, ADR-0045).
- The steps of a case with *n* steps stand at **places** 1 to *n* in every admissible order: the steps of the first
  instant fill the first places, and so on.
- A place is **recorded** when every admissible order puts a step with the same resource value there. That is so
  exactly when its instant holds one resource value, "not recorded" being a value. An instant with one resource
  twice is recorded; an instant with two resources, or with one resource and a step without one, is not.

### Neighbouring pairs

A case with *n* steps has *n* − 1 pairs of neighbouring places. Each pair has exactly one class:

| Class | When |
| --- | --- |
| `handover` | Both places are recorded, both have a resource, and the two resources differ |
| `same_resource` | Both places are recorded and have the same resource |
| `resource_not_recorded` | Both places are recorded and at least one has no resource |
| `order_not_recorded` | At least one of the two places is not recorded |

- The four counts of a result add up to its steps less its cases with a step.
- A **handover** from A to B is a pair of the first class whose earlier place has A and whose later place has B. The
  **handover network** gives, for every ordered pair of resources, its handovers.
- **The count is a lower bound, and the result says by how much.** Every admissible order holds the *H* handovers
  that are counted. It can hold more only at the *T* pairs whose order is not recorded, so every order holds at
  least *H* and at most *H* + *T*. The result states *H*, *T*, the cases that have such a pair, and the two bounds.
  They are bounds and not values that an order need reach: the last example below has exactly 2 in every order and
  is stated as 0 to 3.
- **The handovers of one pair of resources, and those that one resource gives or receives, are lower bounds in the
  same way** whenever *T* is not 0. No upper bound is stated for them; every page that shows them says so.
- **A step without a resource is counted, never skipped.** With A, then a step without a resource, then B, nothing
  says who had the case in between, so no handover from A to B is counted.
- **Records.** A handover names two events by their position in the source file: the last step of the earlier
  instant and the first step of the later one, each by source position. When an instant holds several steps, that
  choice is a convention among steps of one resource, as in ADR-0045. The same log written in another order of its
  same-instant events has the same handovers, and can name other records.

Read by hand, with instants separated by "|", steps of one instant joined by "+", and "–" for a step without a
resource:

| Case | Classes |
| --- | --- |
| A \| B | One handover, A to B |
| A + A \| B | One pair with the same resource, one handover A to B |
| A \| – \| B | Two pairs with a resource not recorded. No handover |
| A \| A + B | Two pairs whose order is not recorded. Between 0 and 2 handovers are stated; every order holds 1 or 2 |
| A \| A + B \| A | Three pairs whose order is not recorded. Every order holds one handover each way, and none is counted: the stated range, 0 to 3, contains the 2 |

The last line is the price of the rule: it claims less than could be worked out. A count over every order would
need a search per case and pair, and its result could not be checked by reading the log.

**On `itsm-tiny`** (24 steps, 4 cases, 20 pairs): 5 handovers, 7 pairs with the same resource, 8 with a resource not
recorded, 0 with an order not recorded. The handovers are Service Desk L1 to Network Ops (INC-1, records 3 and 4),
to Database Team (INC-2, 8 and 9), to Workplace Support (INC-3, 15 and 16) and to Identity & Access (INC-4, 21 and
23), and Database Team to Network Ops (INC-2, 9 and 10).

### Working together

Two resources **work together** in a case when each has at least one step in it. The network gives, for every pair
of resources, the number of such cases. It needs no order, and it counts a pair whether or not a handover connects
it. On `itsm-tiny`: Service Desk L1 with Network Ops in 2 cases, and with each of the three other groups in 1;
Database Team with Network Ops in 1.

### Workload

For each resource: its steps, and the cases in which it has a step. Its share is its steps over all attributed
steps, sent as two whole numbers. Nothing is counted per period and nothing per activity.

**These counts are not a measure of productivity, of utilisation or of individual performance** (owner, design
gate), and nothing presents them as one. A list of resources may be ordered by a count; it then says that it is
ordered by that count and by nothing else. No result ranks resources, and no page uses a word of merit for one.

### Return

A case **returns** to a resource R when it has a step by R, at a later instant a step by another recorded resource,
and at a later instant again a step by R. It **may return** to R, with the order not recorded, when that holds only
with instants that are not all different: two steps of R and a step of another recorded resource, with the other's
instant not before the first R's and not after the last R's.

- For one resource these are statements about every order: a case returns to R exactly when every admissible order
  holds R, then another recorded resource, then R; it may return exactly when some order does and another does not.
- A step without a resource between two steps of R is no return: nothing says that the case left R.
- **A return is a recorded sequence of steps, and by itself neither rework nor inefficiency** (owner, design gate).
  The roadmap calls the analysis "ping-pong"; no result and no page calls a return that, nor rework, nor a bounce.
- Each case with an attributed step has one class: `returns` when it returns to at least one resource,
  `order_not_recorded` when it only may return, `none` otherwise. A case with steps and no attributed step is
  `no_resource`; a case without a step is counted beside them and has no class.
- The result gives the cases per class, and for each resource the cases that return to it and that may.

| Case | Class |
| --- | --- |
| A \| B \| A | Returns to A |
| A \| B \| C \| A | Returns to A |
| A \| – \| A | None |
| A + B \| A | May return to A |
| A + B \| A + B | May return. Every order returns, to A in some and to B in others, so no return to a named resource is recorded |
| A \| B \| A \| B, two teams in parallel | Returns to A and to B |

### Numbers of resources

The resources of a result are numbered from 1 by first appearance: by the case of their first step in UTF-8 byte
order of the case ID, then by the instant of that step; resources that first appear at one instant of one case are
numbered among themselves by name in UTF-8 byte order. The number does not depend on the source order of
same-instant steps, and it can be worked out by hand.

**The number follows the alphabet in that one tie, and nowhere else.** It is shown where the name must not be
(ADR-0048), so this is stated as a limit: of resources that first appear at one instant of one case, the numbers
give the order of their names among themselves. A tie-break that gave nothing away would have to come from the
key of ADR-0048, which no stored result may depend on, or from a hash, which no fixture could be worked out for by
hand. In the three clean committed logs no two resources first appear at one instant of one case.

### Totals that every result states

Events; steps and events that are not steps, by lifecycle value, with the cases that have such events; attributed
steps; cases, with and without a step; cases with a step that names no resource; the four classes, each with the
cases that have a pair of it, and the two bounds; the three return classes and the cases without a resource.

Every number opens onto cases and events (ADR-0012, rule 2). A number of cases opens those cases. A count of pairs
of a class opens the cases that hold at least one such pair, each with its own count, and is their sum. A count of
handovers of a pair, or of a resource as giver or as receiver, opens those handovers with their records.

### What is not claimed

- A handover is two neighbouring steps of a case that different resources recorded. It is not proof that work was
  passed from one to the other.
- Work done in parallel produces handovers and returns: the steps of two teams alternate in time.
- A return does not by itself mean rework, and it does not mean inefficiency.
- Working together does not say that two resources worked at the same time, or with each other.
- Workload counts recorded steps and cases. It is not productivity, utilisation or individual performance, and it
  does not measure effort, time spent, capacity or the quality of work.
- The uncertainty stays in every figure: a count of handovers is shown with its bounds or as a least number
  wherever the order of some pairs is not recorded, and "may return" is counted apart from "returns".
- No measure names a cause, and none judges a person. A resource can be a person, a team or a system.

## Alternatives considered

- **Every event instead of steps.** A start and its complete by one resource then count as a pair with the same
  resource (100 more on order-to-cash), and two activities worked in parallel with recorded starts would alternate
  twice as often. Rejected: "step" already is the unit of variants and conformance, and one unit is easier to read.
- **Skipping steps without a resource.** It finds 406 handovers instead of 306 on order-to-cash, each across a step
  whose resource is unknown, such as Logistics to Accounts Receivable over an invoice that nobody is recorded for.
  Rejected: it states a neighbour that the log does not show.
- **The source order inside an instant** (ADR-0018, ADR-0039, TB-17). The counts would then depend on how the file
  was written. Rejected for the reason ADR-0045 gave.
- **The least and the most handovers of each pair of resources over every order.** Exact, and a search without a
  simple rule; a reader could not check it by hand. The range of the total is given instead.
- **Pairs through a paired execution** (the resource of a start, ADR-0029). It would make the module depend on
  Process Analytics, and ambiguous executions would have no resource.
- **Returns over chosen activities only,** for example "Reassign". It would keep parallel work out of the count
  for logs that have such an activity. It needs a parameter in the request and in the identity of a result. Not
  built; the page says what a return can come from.
- **Graph measures:** centrality, communities, similarity of profiles. Not in the roadmap. They would bring a
  dependency (NetworkX) for figures that say more about people than a log supports.

## Consequences

- A log with a coarse clock gives few handovers and many pairs whose order is not recorded: 455 of 471 on ITSM with
  dates only. That is what such a log supports, and the page says so.
- The onboarding scenario shows 75 of 100 cases returning to a resource. The page says why before anyone reads it as
  ping-pong.
- The class "order not recorded" does not occur in the three clean committed logs at their recorded precision, so
  hand-written fixtures prove it.
- The glossary's entries "Handover of work" and "Reassignment" are replaced, and it gets entries for place,
  neighbouring pair, working together, workload and return.
- Changing any rule here is a new algorithm version (ADR-0050).
