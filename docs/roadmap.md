# Roadmap

Pulse is delivered in phases. Each phase ends with an architectural review, and the next
phase starts only after approval. Phases have exit criteria, not dates: a phase is done
when its criteria are demonstrably met.

| Phase | Deliverable | Modules | Status |
| --- | --- | --- | --- |
| 00 | Foundation and architecture | Platform only | **In review** |
| 01 | Event log ingestion | Workspace Management (basic), Event Log Management, Data Ingestion | Next |
| 02 | Process discovery engine | Process Discovery, synthetic data generator | Planned |
| 03 | Interactive process explorer | Web: process map (React Flow) | Planned |
| 04 | Performance and bottleneck analysis | Process Analytics | Planned |
| 05 | Process variant explorer | Process Variants | Planned |
| 06 | Conformance checking | Conformance Checking | Planned |
| 07 | Organizational and SLA intelligence | Organizational Intelligence | Planned |
| 08 | Scenario simulation | Simulation | Planned |
| 09 | UX, performance and accessibility | Cross-cutting | Planned |
| 10 | Public release and portfolio case study | Demo mode, deployment | Planned |

**The demo scenarios.** By the public release, Pulse ships three complete scenarios
built from synthetic data: **IT Service Management** (incidents, escalations,
reassignments, SLA breaches, rework), **Order-to-Cash** (orders, approvals, invoicing,
payments, deviations) and **Employee Onboarding** (hiring, access provisioning,
equipment, dependencies between teams). Together they show that the engine is
domain-agnostic, not an ITSM-only tool
([dataset strategy](architecture/synthetic-dataset-strategy.md)).

**Access model.** Pulse has no accounts. It runs in one of two modes
([ADR-0013](adr/0013-public-demo-without-accounts.md)): **local**, a single-user tool
bound to localhost and the only mode until phase 10, and **demo**, a public deployment
that is read-only on the demo scenarios and needs no sign-up. Hosting real data for
multiple users is out of scope. It would need its own ADR, with authentication.

## Phase 00: Foundation and architecture

Repository, local stack, CI, platform code (settings, logging, errors, database, health,
worker), web shell, decision records, and the documents in `docs/`. No domain logic.

**Exit criteria:** a fresh clone starts with documented commands; the API, web, worker and
migrations work end to end; lint, type checks and all tests pass locally and in CI; ADRs
and the threat model are reviewed.

## Phase 01: Event log ingestion

- **Workspace Management:** create and list workspaces.
- **Event Log Management:** canonical schema (case, event, activity, attributes,
  provenance), immutable versions, a Polars read interface. An ADR decides between row
  and columnar storage for events, with measurements.
- **Data Ingestion:** CSV and XES upload; column mapping; timezone handling; validation
  with a per-row rejection report; import as a background job with state in PostgreSQL;
  safe XML parsing and size limits; deleting an event log.
- **Web:** upload flow, import progress, and an event log overview (case and event counts,
  time span, activities), all computed from imported events.
- **Engineering:**
  - import-linter contracts enforce module boundaries ([ADR-0002](adr/0002-modular-monolith.md));
  - a model registry makes `alembic check` see every module's tables ([ADR-0005](adr/0005-persistence-postgresql-sqlalchemy-alembic.md));
  - contract tests check that the web client's requests and the API's responses
    validate against `packages/contracts/openapi.json`;
  - every write path goes through a single guard, so that demo mode
    ([ADR-0013](adr/0013-public-demo-without-accounts.md)) is a switch, not a code fork.

**Exit criteria:** a CSV and an XES file of the same hand-written `tiny` log (a few cases,
written as test fixtures; the phase 02 generator later reproduces them) import to
identical canonical events; every event links to its source row; malformed files are
rejected with specific reasons; an XXE or entity-expansion XES is refused.

## Phase 02: Process discovery engine

- **Synthetic generator** per the [dataset strategy](architecture/synthetic-dataset-strategy.md),
  with committed `tiny` and `small` datasets for all three scenarios.
- **Process Discovery:** a native directly-follows graph on Polars, with edge-to-event
  traceability; the inductive miner via PM4Py (subject to
  [ADR-0004](adr/0004-licensing-agpl-and-pm4py.md)); PNML and BPMN export. Exposed through
  the API only; the visual explorer is phase 03.

**Exit criteria:** rediscovery of the generating models from noise-free logs in all three
scenarios; every directly-follows edge count resolves, through the API, to exactly that
many event pairs.

## Phase 03: Interactive process explorer

The process map in the web app (React Flow): layout, frequency filters on activities and
edges, and drill-down from any node or edge to the cases behind it.

**Exit criteria:** every number on the map drills down to its cases; the map stays
responsive on the `small` tier of every scenario; keyboard navigation reaches every node.

## Phase 04: Performance and bottleneck analysis

Process Analytics: throughput, waiting and processing time, rework and bottlenecks, per
the [glossary](architecture/glossary.md) definitions, overlaid on the process map.

**Exit criteria:** each metric matches an independent plain-Python computation on the
`tiny` tier; each figure drills down to its cases.

## Phase 05: Process variant explorer

Process Variants: variant ranking, comparison between two filters or periods, documented
clustering of near-identical variants.

**Exit criteria:** variant counts on the `tiny` tier match hand-written expectations;
comparison results are reproducible from the stored filter definitions.

## Phase 06: Conformance checking

Conformance against discovered or imported models: token-based replay, alignments,
fitness, precision, and deviations per case.

**Exit criteria:** on noisy synthetic logs, the flagged cases equal the injected-deviation
ground truth exactly, in all three scenarios.

## Phase 07: Organizational and SLA intelligence

Organizational Intelligence: handover and working-together networks, workload,
reassignment ("ping-pong") analysis, and pseudonymised resource views. SLA intelligence:
user-defined SLA rules (for example "P1 resolved within 4 hours") evaluated against
events, so each breach is derived and traceable, never an imported flag.

**Exit criteria:** handover counts and SLA breaches on the `tiny` tier match hand-written
expectations; resource names can be pseudonymised in every view.

## Phase 08: Scenario simulation

Simulation: scenarios parameterised from observed data, seeded runs, comparison against
the observed baseline, always labelled as simulated.

**Exit criteria:** a scenario with unchanged parameters reproduces the observed
distributions within stated tolerances; the same seed gives identical results.

## Phase 09: UX, performance and accessibility

- Performance budgets measured on the `medium` and `large` tiers (import throughput,
  discovery time, page responsiveness), with profiling-driven fixes.
- WCAG 2.2 AA audit and fixes.
- A content security policy with nonces, and self-hosted API documentation assets.

**Exit criteria:** budgets met and recorded in the repository; automated accessibility
checks pass in e2e; the CSP is enforced without violations in e2e.

## Phase 10: Public release and portfolio case study

- **Demo mode** ([ADR-0013](adr/0013-public-demo-without-accounts.md)): seeded, read-only
  demo workspaces for the three scenarios; every write rejected server-side; bounded
  analysis cost; rate limiting.
- **Deployment:** TLS, encrypted and authenticated internal connections (PostgreSQL,
  Redis), a deployment guide, and reset of the demo from its seed.
- **Case study:** a written walkthrough of the architecture, the algorithms, the
  correctness evidence, and the trade-offs, linked from the README.

**Exit criteria:** the public demo works without sign-up; a write attempt in demo mode
returns a problem document and changes nothing; the threat model's demo controls are all
*Implemented*.
