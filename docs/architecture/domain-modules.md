# Domain modules

Nine modules make up the Pulse backend. Each one is created under
`apps/api/src/pulse/modules/<module>/` in the phase that implements it
([roadmap](../roadmap.md)). Phase 01 implemented Event Log Management and Data
Ingestion; the others are designed here and built in later phases, following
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

Platform code (`pulse.config`, `pulse.database`, `pulse.errors`, `pulse.observability`,
`pulse.pagination`, `pulse.http_limits`, `pulse.write_guard`, `pulse.dependencies`,
`pulse.celery_app`) sits beneath every module and depends on none of them; import-linter
enforces it.

## Modules

### 1. Workspace Management

- **Responsibility:** grouping of datasets and results, once a feature needs more
  grouping than datasets provide. There are no users or memberships
  ([ADR-0013](../adr/0013-public-demo-without-accounts.md)).
- **Status: deferred.** Phase 01 found no feature that needs workspaces: datasets are
  named and versioned, and the demo can seed datasets directly. Adding workspaces later
  means one migration that adds a `workspace_id` to `dataset`. It is introduced when the
  first feature needs it, not before.
- **Does not:** know anything about events.

### 2. Event Log Management

- **Responsibility:** the canonical, immutable store of events. It is the single read
  path for every analytics module.
- **Owns (implemented, Phase 01):** `dataset` (one imported event log; staging then
  published; versioned by name; source file name, SHA-256, mapping, parser version) and
  `event` (deterministic `event_id`, `source_sequence`, `case_id`, `activity`, UTC
  `timestamp`, `resource`, `lifecycle`, JSON `attributes`). Semantics:
  [ADR-0014](../adr/0014-event-storage-ordering-immutability.md).
- **Public interface (`service.py`):** list and read published datasets; page through
  events in canonical trace order; delete a dataset; `DatasetWriter` to stage, bulk-load
  (COPY), publish and discard. From Phase 02: read events as a Polars frame for analysis.
- **Rules:** published datasets and events are immutable (database triggers). A
  correction is a new version, so every past result stays reproducible.

### 3. Data Ingestion

- **Responsibility:** turn uploaded files (CSV, JSON and XES; OCEL 2.0 later) into
  canonical events. That covers content-based format detection, field mapping, timestamp
  and timezone normalisation, validation, a deterministic quality report, and a
  per-record rejection list.
- **Owns (implemented, Phase 01):** `ingestion_job` (job state of record, leases,
  report; [ADR-0015](../adr/0015-ingestion-job-lifecycle.md)) and `ingestion_rejection`
  (one row per rejected source record and reason). Staged uploads live on a volume, not
  in the database.
- **Depends on:** Event Log Management (it writes only through that module's interface).
- **Runs in:** the worker. The API accepts the upload and enqueues the job.
- **Security-sensitive:** parses untrusted files; see the
  [threat model](../security/threat-model.md).

### 4. Process Discovery

- **Responsibility:** build process models from an event log version, natively and with
  event-level traceability ([ADR-0004](../adr/0004-licensing-and-process-mining-engine.md)).
  Built in Phase 02: the directly-follows graph, on a pure Polars engine
  ([ADR-0017](../adr/0017-discovery-engine-architecture.md) to
  [ADR-0022](../adr/0022-discovery-limits-and-complexity.md)). Further miners and
  exports (Petri nets, BPMN) each need their own approval.
- **Owns:** `discovery_job`, `process_model`, `process_model_activity`,
  `process_model_transition`.
- **Depends on:** Event Log Management's public service (events, dataset identity,
  provenance queries) and the platform's lease protocol (`pulse.leasing`). Never on
  Data Ingestion.

### 5. Process Analytics (built in Phase 04)

- **Responsibility:** temporal measures over a stored process model's events:
  inter-event elapsed time per transition, observed case span, case throughput under a
  declared completion policy, lifecycle-supported processing and waiting time, rework,
  and bottleneck indicators derived on request. Definitions in ADR-0028 to ADR-0031;
  arrival rates are not built yet.
- **Owns:** `analytics_job`, `analytics_result` and its observation tables
  (`analytics_transition`, `analytics_activity`, `analytics_case`, `analytics_execution`,
  `analytics_rework`), immutable, with provenance (ADR-0032).
- **Depends on:** Event Log Management (events with IDs and resources, dataset identity
  and lock) and Process Discovery (the stored model, its node labels, graph views and
  transition provenance), through their public services only. A pure engine
  (`analytics.engine`) imports neither.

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
