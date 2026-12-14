# Domain modules

Nine modules make up the Pulse backend. Each one is created under
`apps/api/src/pulse/modules/<module>/` in the phase that implements it
([roadmap](../roadmap.md)). **Phase 00 implements none of them.** This document fixes
their responsibilities and boundaries before any are written, following
[ADR-0002](../adr/0002-modular-monolith.md).

## Dependency graph

An arrow means "depends on, through its public interface". The graph is acyclic and
must stay that way.

```mermaid
flowchart BT
    WS["Workspace Management"]
    EL["Event Log Management"]
    IN["Data Ingestion"]
    PD["Process Discovery"]
    PA["Process Analytics"]
    PV["Process Variants"]
    CC["Conformance Checking"]
    OI["Organizational Intelligence"]
    SI["Simulation"]

    EL --> WS
    IN --> EL
    PD --> EL
    PA --> EL
    PV --> EL
    OI --> EL
    CC --> EL
    CC --> PD
    SI --> PD
    SI --> PA
```

Platform code (`pulse.config`, `pulse.database`, `pulse.errors`, `pulse.observability`)
sits beneath every module and depends on none of them.

## Modules

### 1. Workspace Management

- **Responsibility:** the unit of isolation. Workspaces group event logs and results.
  There are no users or memberships; in demo mode, workspaces are seeded and read-only
  ([ADR-0013](../adr/0013-public-demo-without-accounts.md)).
- **Owns:** `workspace`.
- **Public interface:** create, list and rename workspaces; resolve the current
  workspace.
- **Does not:** know anything about events.

### 2. Event Log Management

- **Responsibility:** the canonical, immutable store of events. It is the single read
  path for every analytics module.
- **Owns:** `event_log`, `event_log_version` (immutable snapshots), `case`, `event`,
  `activity`, attribute storage, and provenance (source file hash, row or XML position).
- **Public interface:** create a log version from validated canonical events; read
  events for a version as a Polars `LazyFrame` with filters (time window, attributes,
  variants); look up provenance for any event.
- **Rules:** versions are never mutated. A correction creates a new version, so
  every past result stays reproducible.

### 3. Data Ingestion

- **Responsibility:** turn uploaded files (CSV, XES; OCEL 2.0 later) into canonical
  events. That covers parsing, column mapping, timestamp and timezone normalisation,
  validation, and an import report of rejected rows with reasons.
- **Owns:** `upload`, `import_job` (job state of record,
  [ADR-0006](../adr/0006-asynchronous-processing-celery-redis.md)), `column_mapping`.
- **Depends on:** Event Log Management (it writes only through that module's interface).
- **Runs in:** the worker. The API accepts the upload and enqueues the job.
- **Security-sensitive:** parses untrusted files; see the
  [threat model](../security/threat-model.md).

### 4. Process Discovery

- **Responsibility:** build process models from an event log version: the
  directly-follows graph and miners such as the inductive miner, all implemented
  natively on Polars and NetworkX, with event-level traceability
  ([ADR-0004](../adr/0004-licensing-and-process-mining-engine.md)).
  Models can be exported as Petri nets (PNML) and BPMN.
- **Owns:** `process_model` (its structure, the algorithm, its parameters and the source
  version).
- **Depends on:** Event Log Management.

### 5. Process Analytics

- **Responsibility:** performance and frequency measures: case throughput time, waiting
  and processing time per activity, rework, bottlenecks, and arrival rates, each with
  the written definition from the [glossary](glossary.md).
- **Owns:** `analysis_result` rows for its measures, with provenance.
- **Depends on:** Event Log Management.

### 6. Process Variants

- **Responsibility:** group cases by their activity sequence, rank variants, compare
  variant sets between filters or periods, and cluster near-identical variants with a
  documented distance measure.
- **Owns:** variant results with provenance.
- **Depends on:** Event Log Management.

### 7. Conformance Checking

- **Responsibility:** compare an event log version against a reference model:
  token-based replay and alignments, fitness, precision, and deviations per case.
- **Owns:** `conformance_run` and per-case deviation results.
- **Depends on:** Event Log Management, and Process Discovery (or an imported reference
  model, which is stored through Discovery's interface).

### 8. Organizational Intelligence

- **Responsibility:** the resource perspective: handover-of-work and working-together
  networks (NetworkX), workload over time, and resource-activity profiles. For ITSM,
  reassignment ("ping-pong") between assignment groups.
- **Owns:** organisational analysis results with provenance.
- **Depends on:** Event Log Management.
- **Privacy:** resource identifiers are personal data in many logs. This module must
  support pseudonymised views; see the threat model.

### 9. Simulation

- **Responsibility:** what-if analysis. A discrete-event simulation parameterised from a
  discovered model and empirical distributions (arrival rates, processing times,
  routing probabilities, resource capacity). The simulation is seeded, and its outputs
  are labelled as simulated, never mixed with observed results.
- **Owns:** `simulation_scenario`, `simulation_run`.
- **Depends on:** Process Discovery, Process Analytics, Event Log Management.

## Shared rules for analytics modules

Discovery, Analytics, Variants, Conformance, Organizational Intelligence and Simulation
all follow [ADR-0012](../adr/0012-deterministic-traceable-analytics.md):

- Read events only through Event Log Management, pinned to one event log version.
- Run work over a few seconds in the worker, with job state in PostgreSQL.
- Store results with provenance: log version, filters, algorithm, parameters, library
  versions and seed.
- Make every reported figure expandable to its contributing cases and events.
