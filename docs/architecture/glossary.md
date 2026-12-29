# Glossary

Terms as Pulse uses them in code, API and interface. Where a term names a metric, its
definition is the specification the implementation must match
([ADR-0012](../adr/0012-deterministic-traceable-analytics.md)). Definitions marked
*(planned)* belong to modules not yet built and may be refined in their phase's ADR,
never silently.

## Event data

**Event**
: One recorded occurrence: an activity happened for a case at a time. Minimum
  attributes: case ID, activity, timestamp. Optional: resource, lifecycle transition, and
  any number of other attributes. Every event in Pulse keeps its **provenance**.

**Case**
: One instance of the process being studied, such as one incident, one order or one
  change request. Identified by the **case ID** column of the event log. Each event
  belongs to exactly one case (single-case-notion logs; see *Object-centric event log*).

**Activity**
: The name of a step, such as `Assign to group` or `Resolve`. Activities are labels;
  events are occurrences of them.

**Timestamp**
: When an event happened, stored as UTC with microsecond precision. The timezone of the
  source is recorded during import. A timestamp without a timezone is interpreted in a
  timezone the user declares, never guessed.

**Lifecycle transition**
: The phase of an activity an event records, such as `start` or `complete` in the XES
  lifecycle extension. When only `complete` exists, processing time cannot be separated
  from waiting time; Pulse reports that limitation instead of inventing a split.

**Resource**
: Who or what performed an event: a person, a team (for example an ITSM assignment
  group) or a system. Often personal data; see the
  [threat model](../security/threat-model.md).

**Attribute**
: Any further field. *Case attributes* are constant for a case, such as priority or
  category. *Event attributes* vary per event.

**Event log**
: A set of events about one process, imported as a unit. In Pulse an event log has
  immutable **versions**. Analyses always run against one version.

**Event log version**
: An immutable snapshot of an event log. Corrections create a new version, so every
  past result remains reproducible. Implemented as a **dataset**.

**Dataset**
: One imported event log: invisible while *staging*, immutable once *published*.
  Importing the same name again creates version *n + 1*
  ([ADR-0014](../adr/0014-event-storage-ordering-immutability.md)).

**Source sequence**
: The 1-based position of a record in its source file: the data row of a CSV, the
  element of a JSON array, the event of an XES file in document order. It identifies
  the event together with its dataset, and breaks timestamp ties.

**Quality report**
: The deterministic summary of an import: records read, events accepted, records
  rejected (by reason, each traceable to its source sequence), distinct cases and
  activities, duplicate candidates, ambiguous orderings, repeated activities, time span
  and warnings.

**Validation policy**
: *Strict*: any rejected record fails the import and nothing is published.
  *Permissive*: valid events are published and every rejected record is reported.
  Records are never dropped silently.

**Duplicate candidate**
: Events of a dataset that are identical in every canonical field. They are reported and
  kept, because two real occurrences can look identical.

**Ambiguous ordering**
: Events of one case that share a timestamp. Pulse orders them by source sequence, a
  deterministic convention that does not establish which happened first.

**Provenance**
: For an event: the source file (name and SHA-256), and the row (CSV) or element
  position (XES) it came from. For a result: the event log version, filters, algorithm,
  parameters, library versions and seed.

**Trace**
: The time-ordered sequence of events of one case. Ties in timestamp are broken by
  source order, which is recorded so that ordering is deterministic.

**Variant**
: The set of cases with the same non-empty *sequence* (see [Variants](#variants)). Its
  *frequency* is the number of those cases; its share is that number divided by the
  cases with at least one step in the same selection.

**XES**
: IEEE 1849 XML format for event logs.

**Object-centric event log (OCEL 2.0)**
: An event log where an event can relate to several objects of several types (an order
  and its items). Supported in a later phase; flattening it to one case notion loses
  information and causes *convergence* and *divergence* distortions.

## Variants

Built in Phase 05 ([ADR-0039](../adr/0039-variant-semantics-completed-activities-in-source-order.md)
to [ADR-0042](../adr/0042-variant-clusters-around-representatives.md)). *Variant* is defined
above.

**Step**
: An event whose lifecycle is `complete`, or that has none. Other events (`start`,
  `suspend`, `unknown` and the rest) are counted but are not steps.

**Sequence**
: The activity names of a case's steps, ordered by timestamp, then source sequence.
  Repetitions are kept.

**Order-dependent case**
: A case with steps of two different activities at one instant: the log does not record
  which came first, so another order would give another sequence.

**Form**
: A case's instants in time order, each with its steps as a multiset: what the log
  recorded, without the source-order convention.

**Order-compatible**
: Two cases are order-compatible when some order of the steps inside their instants gives
  both the same sequence. The relation is not transitive and never groups cases.

**Case filter**
: A period in which a case starts (`from` inclusive, `to` exclusive), the activities its
  first step may be, and those its last step may be; a case has to satisfy every part
  given. A case's *start* is its earliest event, of any lifecycle. Its outcome is
  *selected*, *borderline*, *without steps* or *out*; only selected cases are counted.

**Borderline case**
: A case that a filter cannot decide, because several activities share its first (or
  last) instant and only some of them are named.

**Undetermined**
: A variant on one side of a comparison whose every case there is order-compatible with
  some selected or borderline case of the other side. It is reported neither as new nor
  as gone.

**Representative**
: The variant around which a cluster is formed, ranked before all its members. Every
  member is within the threshold (1, 2 or 3 operations: add, remove or replace a step) of
  it; two members can be up to twice the threshold apart.

## Process models and discovery

**Directly-follows relation**
: Activity `B` directly follows `A` in a trace when an event of `B` is the next event
  after an event of `A` in that trace.

**Directly-follows graph (DFG)**
: Nodes are activities; an edge `A → B` carries the number of times `B` directly follows
  `A` within a case (its *occurrences*) and the number of cases where it does (its
  *cases*). Pulse records each node's observed starts and ends as counts on the node
  rather than as artificial start and end nodes. Every count links to the events or event
  pairs that produced it ([ADR-0018](../adr/0018-dfg-semantics-and-limitations.md)).

**Projection**
: The rule that turns an event into a graph node. `activity_lifecycle` (the default)
  keys a node by activity and lifecycle transition; `activity` by activity alone, so a
  start and a complete event of one activity become two occurrences of one node, and a
  self-loop wherever one directly follows the other.

**Observed start and end**
: A case's first and last recorded events. They mark where the log begins and ends the
  case, not necessarily where the business process did.

**Process discovery**
: Building a process model from an event log without a prior model.

**Petri net / workflow net**
: Places, transitions and arcs with token semantics. A workflow net has one source and
  one sink place. A **marking** is a distribution of tokens over places. Pulse does not
  build Petri nets or PNML: a *reference model* is a block model, and nets need their own
  architectural approval.

**Process tree**
: A block-structured model (sequence, exclusive choice, parallel, loop) that the
  inductive miner produces. It is always sound.

**BPMN**
: Business Process Model and Notation, for export to modelling tools.

**Inductive miner** *(planned)*
: A discovery algorithm that recursively splits the log on the strongest cut. It
  guarantees sound models and, in its infrequent variant, filters noise with a stated
  threshold.

## Conformance

Built in Phase 06. The definitions follow
[ADR-0044](../adr/0044-reference-models-are-declared-block-models.md) to
[ADR-0046](../adr/0046-conformance-results-per-form-with-budgets.md), which are proposed
until the owner accepts them. They use *step* and *form* as defined under
[Variants](#variants); an *instant* is a timestamp at which a case has a step.
*Undetermined* has three meanings in Pulse, and here it is the third: a status of case
completeness in Process Analytics (ADR-0028), a class of a variant comparison (above), and
the verdict of a case.

**Conformance checking**
: Comparing the cases of a log with a reference model.

**Reference model**
: A model that a person declares and imports as a document: one block, built from
  activities, sequences, choices, parallel blocks, repetitions and optional blocks. It is
  not discovered from a log. Activity names are compared exactly: a name with outer
  whitespace never matches a step, because the import of a log trims names
  ([TB-35](../engineering/technical-backlog.md)).

**Run**
: A sequence of activity names that a reference model allows from its start to its end. A
  *beginning* of a run is a sequence that some continuation completes to a run.

**Admissible order**
: A sequence of all the steps of a case that keeps the time order of its instants and
  puts the steps inside each instant in any order. The order in which the source wrote the
  events is one of them. It decides no verdict, cost or alignment; only the source
  positions of the events that a deviation names belong to it.

**Verdict**
: Of a case with at least one step: *conforming* when every admissible order is a run,
  *deviating* when none is, *undetermined* otherwise, with its reason: `order` when some
  orders are runs and others are not, `limit` when the check was not completed. A
  deviating case *may be incomplete* when some admissible order is the beginning of a run.
  A case without a step is not assessed. The pages write "Conforming"; "Deviating, may be
  incomplete" or "Deviating, cannot be completed" (no admissible order is the beginning of
  a run); "Undetermined, order not recorded"; "Undetermined, not checked: limit for one
  form" or "limit for all checks"; and "Not assessed". Deviations that are not listed are
  written "not listed: limit for one explanation" or "limit for all explanations".

**Alignment**
: A list of moves that pairs the steps of a case with a run: *synchronous* (both agree),
  *extra* (a recorded step the run has no place for) or *missing* (a step the run requires
  that was not recorded). Its cost is the number of extra and missing moves. For a
  deviating case Pulse keeps the canonical alignment of least cost over every admissible
  order; its extra and missing moves are the case's *deviations*. A form too large for the
  alignment budget keeps its verdict and has no alignment: its deviations are *not listed*.
  An alignment is one explanation with the fewest changes; another can be equally short. A
  deviation shows a difference between the record and the model, not that the work went
  wrong: a step can happen without being recorded.

**Fitness**
: *Case fitness* is the conforming cases divided by the conforming and deviating cases.
  *Alignment fitness* is one minus the sum of the costs divided by the sum of the worst
  costs, a case's worst cost being its steps plus the shortest run of the model.
  Undetermined cases are in neither figure and are counted beside both. The possible range
  of conforming cases, counting every undetermined case either way, is C to C plus U of S
  cases with a step (C conforming, U undetermined). It is a second statement beside the
  case fitness, never one number with it (owner, G1).

**Token-based replay**
: Replaying each trace on a Petri net, counting produced, consumed, missing and
  remaining tokens. Not built and not planned: outside Phase 06 by the owner's decision
  (2026-12-24), and in no roadmap phase.

**Precision** *(not built)*
: How little behaviour the model allows beyond what was observed, from 0 to 1. Its
  definition under the verdicts above is open; the owner deferred it beyond v1.0 at the
  G1 of Phase 06 (2026-12-24, TB-30).

## Performance (Process Analytics)

Built in Phase 04 ([ADR-0028](../adr/0028-temporal-semantics-and-case-completeness.md) to
[ADR-0031](../adr/0031-distribution-statistics-and-bottleneck-indicators.md)). Durations are
calendar time from UTC timestamps, in whole microseconds; business calendars are not
supported. Every measure states how many observations it considered, how many it measured,
and what it left out, and why.

**Inter-event elapsed time**
: For two consecutive events of a case, the time from the first to the second, grouped by
  the transition that counts the pair. It is the time *between observations*: not the
  processing time of either activity, and not a dependency between them.

**Observed case span**
: First to last event of a case with two events or more, whether or not the case is
  complete. An open case may continue after the log ends.

**Completion policy**
: The declared end activities (and, optionally, start activities) that make a case
  *complete*. Without one, no case is known to be complete. Statuses: complete, open,
  missing start, undetermined.

**Throughput time (case duration)**
: The observed span of the cases the completion policy calls complete. It is unavailable
  without a policy. Open cases are never mixed in.

**Processing (service) time**
: From a `start` to the `complete` paired with it under the lifecycle pairing rule
  ([ADR-0029](../adr/0029-lifecycle-pairing.md)). Undefined for an activity without start
  events, and for any start or complete that cannot be paired without guessing.

**Waiting time**
: From the latest earlier finished execution in the case to a paired start. Defined only
  where start events exist. With only completions, the time between events is reported as
  inter-event elapsed time, never as waiting.

**Rework**
: An activity executed more than once in a case. An execution is an event without
  lifecycle, or with `complete`. *Rework rate* of an activity: the share of its cases that
  executed it more than once.

**Bottleneck indicator**
: A transition ranked high by a stated statistic of its elapsed time, the median by
  default, among transitions with at least a stated number of pairs. It shows where cases
  were observed to spend time, not what caused the delay.

## Organisation (Organizational Intelligence)

**Handover of work** *(planned)*
: Resource `R₁` hands over to `R₂` when an event by `R₂` directly follows an event by `R₁`
  in the same case and `R₁ ≠ R₂`. The handover network weights each edge by its count.

**Reassignment ("ping-pong")** *(planned, ITSM)*
: A case passing back to an assignment group it already left, for example `A → B → A`.

## Simulation

**Simulation scenario** *(planned)*
: A model plus parameters (arrival rate, routing probabilities, processing-time
  distributions, resource capacity), each derived from a named event log version or set
  explicitly by the user. Simulation results are always labelled as simulated.

## Synthetic data

**Ground truth**
: For a synthetic log, what is known about it independently of the code under test: the
  model that generated it, the simulation's own record and, for the noisy logs of Phase 06,
  the generator's label of every change it injected and a hand-written verdict on the
  cases that need one (every other case with a step is conforming). It lets tests assert
  exact expected results. See the
  [synthetic dataset strategy](synthetic-dataset-strategy.md).

**Noise**
: Changes injected at a known rate: skipped, swapped, repeated or inserted steps. A
  change is not always a deviation: it can leave a case that the model allows.

## Scenario vocabulary (for the reference datasets)

### IT Service Management

**Incident**
: An unplanned interruption or reduction in the quality of a service.

**Service request**
: A user request for something standard, such as access or equipment.

**Change**
: Addition, modification or removal of something that could affect services.

**Assignment group**
: The team responsible for a ticket at a given time. It acts as the *resource* in
  ITSM logs.

**SLA**
: Service-level agreement, a target such as "resolve P1 incidents within 4 hours".
  Breaching an SLA is a derived, traceable fact about a case, never an imported flag
  taken on trust.

### Order-to-Cash

**Order-to-Cash (O2C)**
: The process from a customer's order through delivery, invoicing and payment.

**Credit check**
: Verification that the customer may buy on credit; it decides whether the order proceeds
  or waits for approval.

**Dunning**
: Reminders sent for overdue payments, a typical loop in O2C logs.

### Employee Onboarding

**Onboarding case**
: One new hire, from signed contract to a productive first day.

**Provisioning**
: Granting accounts, access rights and equipment. Several teams do it in parallel, and
  waiting between them is the typical bottleneck.
