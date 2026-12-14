# Roadmap

Pulse is delivered in phases. Each phase ends with an architectural review, and the next
phase starts only after approval. Phases have exit criteria, not dates: a phase is done
when its criteria are demonstrably met.

| Phase | Theme | Modules | Status |
| --- | --- | --- | --- |
| 00 | Foundation and architecture | Platform only | **In review** |
| 01 | Event logs in | Workspace Management (basic), Event Log Management, Data Ingestion | Next |
| 02 | Seeing the process | Synthetic data generator, Process Discovery, process map UI | Planned |
| 03 | Measuring the process | Process Analytics, Process Variants | Planned |
| 04 | Checking the process | Conformance Checking | Planned |
| 05 | The people perspective | Organizational Intelligence | Planned |
| 06 | What if | Simulation | Planned |
| 07 | Ready for others | Authentication, authorisation, multi-user workspaces, deployment hardening | Planned |

Authentication is deliberately late. Until phase 07, Pulse is a single-user tool that
binds to localhost ([threat model](security/threat-model.md)). If Pulse is to be
deployed anywhere reachable by others earlier, phase 07 moves forward.

## Phase 00: Foundation and architecture

Repository, local stack, CI, platform code (settings, logging, errors, database, health,
worker), web shell, decision records, and the documents in `docs/`. No domain logic.

**Exit criteria:** a fresh clone starts with documented commands; the API, web, worker and
migrations work end to end; lint, type checks and all tests pass locally and in CI; ADRs
and the threat model are reviewed.

## Phase 01: Event logs in

- **Workspace Management:** create and list workspaces (single user, no auth).
- **Event Log Management:** canonical schema (case, event, activity, attributes,
  provenance), immutable versions, Polars read interface. Decide row versus columnar
  storage for events, with measurements, in an ADR.
- **Data Ingestion:** CSV and XES upload; column mapping; timezone handling; validation
  with a per-row rejection report; import as a background job with state in PostgreSQL;
  safe XML parsing and size limits.
- **Web:** upload flow, import progress, and an event log overview (case and event counts,
  time span, activities), all computed from imported events.
- **Enforce module boundaries** with import-linter contracts
  ([ADR-0002](adr/0002-modular-monolith.md)).

**Exit criteria:** a CSV and an XES file of the same hand-written `tiny` log (a few cases,
written in Phase 01 as test fixtures; the Phase 02 generator later reproduces them)
import to identical canonical events; every event links to its source row; malformed
files are rejected with specific reasons; an XXE or entity-expansion XES is refused.

## Phase 02: Seeing the process

- **Synthetic generator** per the [dataset strategy](architecture/synthetic-dataset-strategy.md),
  with the committed `tiny` and `small` ITSM datasets.
- **Process Discovery:** a native DFG on Polars with edge-to-event traceability;
  inductive miner via PM4Py (subject to [ADR-0004](adr/0004-licensing-agpl-and-pm4py.md));
  PNML and BPMN export.
- **Process map UI** with React Flow: frequency and edge filters, drill-down from an edge
  to its cases.

**Exit criteria:** rediscovery of the generating models from noise-free logs; every DFG
edge count drills down to exactly that many event pairs.

## Phase 03: Measuring the process

- **Process Analytics:** throughput, waiting and processing time, rework and bottlenecks,
  per the [glossary](architecture/glossary.md) definitions.
- **Process Variants:** variant ranking, comparison between two filters, documented
  clustering.

**Exit criteria:** each metric matches an independent plain-Python computation on the
`tiny` tier; each figure drills down to its cases.

## Phase 04: Checking the process

Conformance Checking against discovered or imported models: token-based replay,
alignments, fitness, precision, and per-case deviations.

**Exit criteria:** on noisy synthetic logs, the flagged cases equal the injected-deviation
ground truth exactly.

## Phase 05: The people perspective

Organizational Intelligence: handover and working-together networks, workload, ITSM
reassignment analysis, and pseudonymised resource views.

## Phase 06: What if

Simulation: scenarios parameterised from observed data, seeded runs, comparison against
the observed baseline, always labelled as simulated.

## Phase 07: Ready for others

OIDC sign-in, workspace membership and roles, audit logging, a content security policy,
TLS, a production deployment guide, backups, and data retention controls.
