# Organisation fixtures

Small event logs whose organisational analysis was **worked out by hand** from
[ADR-0047](../../../docs/adr/0047-organisational-measures-over-steps-and-recorded-places.md) (and ADR-0039 for what a
step is), before any engine existed (Phase 07). They are the ground truth for the network engine. No program computed
an expected value. An `expected.json` changes only with a reviewed change of the records.

## The files

A folder holds `expected.json` and, except `tiny`, `events.csv` with the columns of
[`itsm-tiny`](../itsm-tiny/). `tiny` names the committed `../itsm-tiny/events.csv`, which is not changed. A **record**
is the position of an event among the data rows of its file, from 1 (ADR-0014).

## Names of the expected values

The names are those of the [data model](../../../docs/engineering/ai-engineering/phase-07/data-and-api.md),
section 1. A member `why` says in words how the value beside it follows: an object with one member for each value, or
one sentence for a row that states one fact. A test drops every `why`.

| Member | Holds |
| --- | --- |
| `totals` | The count columns of `organization_result` |
| `bounds` | `at_least` (`handovers`) and `at_most` (`handovers` plus `order_not_recorded`) |
| `cases_of_class` | The cases that hold at least one pair of each class |
| `resources`, `pairs` | The rows of `organization_resource` (with `name`) and of `organization_pair` (with resource numbers `a` and `b`) |
| `cases` | The columns of `organization_case`; `other_event_records` (the events that are not steps); `places`; `neighbouring` (the class of every neighbouring pair) |
| `cases[].places[]` | `recorded: true` with `resource` (`null` for a step without a resource), or `recorded: false` with `possible`, the values that the admissible orders put there |
| `handovers` | The rows of `organization_handover` |

## The fixtures and the rule each one pins

| Fixture | Pins |
| --- | --- |
| `tiny` | The committed `itsm-tiny`: the four counts of its 20 neighbouring pairs with their cases, and its 5 handovers with their records |
| `one-instant` | Two resources at one instant; one resource twice at one instant (recorded); an instant without any resource; one resource and a step without one at one instant (not recorded); a step without a resource is never skipped; a possible return through a shared instant |
| `range-of-handovers` | A, A+B, A (every order holds one handover each way and none is counted, and the case returns); a middle instant with two other resources (the orders hold different handovers); A, A+B (0 to 3 is not what every order holds) |
| `missing-resource` | A step without a resource at the start, between two resources and at the end; the same resource before and after one (no return); A, none, B, none, A (returns); a case of one resource, of one step, and without an attributed step |
| `lifecycle` | A start and a complete of one activity by one resource, and by two (the resource of the complete); other lifecycle values; an event without a lifecycle value is a step; a resource that only has events that are not steps is not a resource; a case without a step |
| `returns` | A return over three instants; past two other resources; two teams in parallel; a case that returns to one resource and may return to another |
| `possible-returns` | A+B, A; two instants that both hold the same two resources; three steps inside one instant; A+B alone (no return); a tie of two first appearances |
| `common-cases` | Three resources in common cases; a pair that works together without a handover in one case |
| `numbering` | Byte order of case IDs (`C10` before `C2`) and of names at one instant (`Zulu`, `alpha`, `Étoile`); two names that differ in case are two resources |
| `written-out-of-order` | Time order, not file order; the records of a handover: the last step of the earlier instant and the first of the later one, by source position |

License: CC0-1.0.
