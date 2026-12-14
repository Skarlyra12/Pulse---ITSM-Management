# ADR-0017: Discovery engine architecture

- Status: Accepted (Phase 02 review, with the corrections of findings F-07 to F-12)
- Date: 2026-12-14

## Context

[ADR-0004](0004-licensing-and-process-mining-engine.md) made process mining algorithms
native: Pulse implements and validates them itself, with no runtime PM4Py. Phase 02 adds
the first algorithm, the directly-follows graph (DFG). The engine must be correct before
it is fast, testable without infrastructure, and free of the ITSM domain. Later phases
will add algorithms on the same foundation.

## Decision

**A Process Discovery module** (`pulse.modules.discovery`) with an explicit public
interface (`service.py`). It reads events only through Event Log Management's public
service and never touches ingestion. import-linter enforces both rules, and also that
Ingestion and Discovery stay independent of each other.

**A pure engine** (`discovery/engine/`): Polars and the standard library, nothing else.
It imports no database, HTTP framework, queue, settings or other Pulse module; an
import-linter contract enforces that too. It takes a Polars frame of events and returns a
`ProcessGraph`. Everything around it is an adapter:

```text
Event Log Management ──COPY──▶ Polars frame ──▶ engine ──▶ ProcessGraph
   (read_trace_events)                      (order, project,     │
                                             aggregate)          ▼
                                            invariants ──▶ publish (one transaction)
```

**Polars, vectorised.** One sort into canonical order, then column shifts mark case
boundaries and adjacent pairs, and hash group-bys count occurrences and distinct cases.
The engine's time and memory per stage are measured in the
[discovery benchmark](../benchmarks/phase-02-discovery.md).

**An independent reference implementation** (`engine/reference.py`): plain Python loops
over sorted tuples. It shares no aggregation code, data structure or identity code with
the engine. Hypothesis compares the two on random logs, and both are checked against
hand-calculated fixtures. It never runs in production.

**Invariants are executable.** `engine/invariants.py` encodes the properties of
[ADR-0018](0018-dfg-semantics-and-limitations.md). Tests show that each check fails on a
deliberately corrupted graph. The pipeline runs them on every model before storing it, so
a model that breaks one is never published.

**NetworkX is not added.** A DFG is an aggregation, not a graph traversal. No operation
in this phase needs a graph library.

## Alternatives considered

| Option | For | Against |
| --- | --- | --- |
| DFG in SQL (`LEAD` over a case window, then `GROUP BY`) | No transfer out of PostgreSQL | Puts algorithm logic in SQL, untestable without a database; later algorithms need the events in memory anyway. Not measured; could return with measurements |
| Plain Python loops as the engine | Simplest to read | Kept as the reference implementation instead, where it is most useful |
| PM4Py | Reference-grade algorithms | Excluded by ADR-0004 (AGPL; the project's purpose is the native engine) |
| A graph library (NetworkX) | Graph operations later | No operation needs it yet; a dependency without a use |

## Consequences

- The engine can be tested in milliseconds, without services: 49 unit and property tests
  run against hand-calculated fixtures and the reference.
- Correctness rests on three independent sources that must agree: hand calculations,
  the reference implementation and the invariants.
- Reading a dataset moves every event into memory once. The cost is linear and measured,
  and bounded by the event limit of [ADR-0022](0022-discovery-limits-and-complexity.md).
- New algorithms will live beside `dfg.py`, under the same contract and the same
  three-way testing.
