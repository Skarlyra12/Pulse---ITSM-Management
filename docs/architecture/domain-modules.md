# Domain modules

Nine modules make up the Pulse backend. Each one is created under
`apps/api/src/pulse/modules/<module>/` in the phase that implements it
([roadmap](../roadmap.md)). Built so far: Event Log Management and Data Ingestion
(Phase 01), Process Discovery (Phase 02), Process Analytics (Phase 04), Process Variants
(Phase 05), Conformance Checking (Phase 06) and Organizational Intelligence (Phase 07, implemented and
awaiting the owner's acceptance). The others are designed here and built in later phases, following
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
    SI --> PD
    SI --> PA
```

Platform code (`pulse.config`, `pulse.database`, `pulse.errors`, `pulse.observability`,
`pulse.pagination`, `pulse.http_limits`, `pulse.write_guard`, `pulse.dependencies`,
`pulse.celery_app`, `pulse.pseudonyms`) sits beneath every module and depends on none of them;
import-linter enforces it.

`pulse.pseudonyms` (Phase 07, [ADR-0048](../adr/0048-resource-names-pseudonymised-by-the-api.md),
proposed) decides how a recorded resource is shown: by its name, or by a keyed code per dataset
when the deployment sets `PULSE_RESOURCE_NAMES=pseudonymised`. Every schema of every module that
sends a resource takes its label from it (`resource_label`, and `resource_labels` for the rows of
one dataset), and it serves `GET /api/v1/presentation`, which says which of the two is in force.
It is pseudonymisation, not anonymisation; what it does not cover is listed in the
[threat model](../security/threat-model.md#b13-organisational-analysis-sla-rules-and-pseudonymised-resource-views-phase-07).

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
  Phase 07 adds two such reads and changes nothing else: `read_resource_events`, the
  columns of `read_trace_events` and each event's `resource` (text or null); and
  `read_attribute_events`, the same columns and, for each of at most four named attributes,
  its text and whether the event records it. A number or a boolean is read in the text form
  that PostgreSQL writes; a list or an object is recorded and has no text; an attribute that
  the event does not have is not recorded. The attribute names reach SQL as parameters. Both
  are synchronous reads in the caller's `REPEATABLE READ` snapshot, like `read_trace_events`.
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

### 6. Process Variants (built in Phase 05)

- **Responsibility:** group a dataset's cases by the sequence of their completed
  activities, rank the variants (also under a case filter), compare the variants of two
  filters, and group near-identical variants by edit distance. A comparison does not call
  a variant new or gone when an unrecorded order could explain it. Definitions in
  [ADR-0039](../adr/0039-variant-semantics-completed-activities-in-source-order.md) to
  [ADR-0042](../adr/0042-variant-clusters-around-representatives.md); no filter on
  attributes, and no comparison of two datasets.
- **Owns:** `variant_job`; a grouping (`variant_grouping`, `variant_activity`, `variant`,
  `variant_case`), a comparison (`variant_comparison`, `variant_comparison_item`) and a
  clustering (`variant_clustering`, `variant_cluster_member`). Results are immutable,
  have their own identity and checksum, and leave only with their dataset. A case row
  names its case, whose events are its provenance. A filtered ranking, the case lists,
  the variants a clustering left out and the difference of two variants are derived per
  request and not stored.
- **API:** under `/api/v1`: `datasets/{id}/variants`, `variant-jobs`,
  `variant-groupings` (activities, ranking, a variant, its steps and difference, cases),
  `variant-comparisons` and `variant-clusterings`. Three `POST`s request work: a
  grouping, a comparison and a clustering.
- **Runs in:** the worker, on the shared lease protocol. Only a grouping reads events; a
  comparison and a clustering read the stored grouping. The API computes a difference
  itself, within a step budget.
- **Pages:** ranking with filter, one variant, cases, comparison and its cases, similar
  variants, and job progress.
- **Depends on:** Event Log Management's public service only (events, dataset identity
  and lock), not on Process Discovery or Process Analytics; no module imports it. A pure
  engine (`variants.engine`) uses Polars and the standard library only.

### 7. Conformance Checking (built in Phase 06)

- **Responsibility:** compare the cases of an event log version with a reference model
  that a person declares and imports: a verdict per case over every admissible order of
  its same-instant steps (conforming, deviating or undetermined, with the reason),
  alignments that explain the deviating cases, fitness, and deviations per case. Definitions
  in [ADR-0044](../adr/0044-reference-models-are-declared-block-models.md) to
  [ADR-0046](../adr/0046-conformance-results-per-form-with-budgets.md), accepted by the
  owner on 2026-12-28. Models discovered from a log, token-based replay and precision are not
  built.
- **Owns:** seven tables in two migrations: the reference models (`reference_model`), which
  belong to no dataset; `conformance_job`; and the immutable results, `conformance_result` with
  `conformance_activity`, `conformance_form` (the stored unit: one row per distinct form),
  `conformance_case` and `conformance_deviation`. A result is identified by dataset, model,
  versions and the four budgets, carries a checksum and leaves only with its dataset. A model
  is immutable, and is deleted only while no result and no live job names it.
- **API:** sixteen operations under `/api/v1`: reference models (import, list, one, delete,
  results of a model); `datasets/{id}/conformance` (request a check, results of a dataset);
  `conformance-jobs/{id}`; and `conformance-results/{id}` with seven reads behind it
  (activities, forms, one form, its steps, its alignment, cases, deviations of a case). Demo
  mode refuses the import, the deletion and the check request and serves the reads.
- **Pages:** eight, and a section "Conformance" on the dataset page: the list of reference
  models and one model; the job of a check; a result, with its forms; and behind a result
  one form, the activities, the cases and one case.
- **Runs in:** the API reads a model document off the event loop. A check is the fifth job on
  the shared lease protocol (`pulse.leasing`) and runs in the worker.
- **Limits and budgets:** eleven settings, four for an import (bytes, blocks, depth, built
  states), three for the job (events, lease, attempts) and four budgets (pairs of a check and
  size of an alignment, each per form and per result). A budget that is reached gives
  `undetermined` or deviations that are not listed, with its scope.
- **Depends on:** Event Log Management's public service only (events, dataset identity
  and lock). Not on Process Discovery: a declared model is not a discovered one, and the
  module never receives Discovery's ORM rows or engine types. No module imports it. A pure
  engine (`conformance.engine`) uses Polars and the standard library only; import-linter
  enforces these boundaries.

### 8. Organizational Intelligence (built in Phase 07)

Implemented, and awaiting the owner's acceptance of the phase. The definitions are in
[ADR-0047](../adr/0047-organisational-measures-over-steps-and-recorded-places.md) to
[ADR-0050](../adr/0050-organisation-and-sla-results-are-two-stored-computations.md), which the
owner approved as the basis of the phase on 2026-12-29 and which stay proposed until the phase
is accepted.

- **Responsibility:** the resource perspective of an event log version, and SLA rules that a
  person declares and imports. Two stored computations:
  - The *organisational analysis* counts over the completed activities (steps) of a dataset:
    the neighbouring pairs of steps in four classes (handover, same resource, resource not
    recorded, order not recorded); the handovers of every ordered pair of resources, each
    with its two records; the cases in which two resources both have a step (working
    together); the steps and the cases of each resource, as totals; and the cases that return
    to a resource, apart from those that may. A handover is counted only between places whose
    resource is the same in every admissible order, so the result states a least number and a
    bound: at least *H* handovers and at most *H* plus the pairs whose order is not recorded.
    A step without a resource is counted and never skipped.
  - The *SLA evaluation* gives every case one verdict under one rule: met, breached, open,
    undetermined, not applicable or without a start. The clock runs in wall-clock time in UTC
    from the first completed start to the first completed end after it. A case of which the
    log does not record whether the rule applies is outside the applicable cases, in no
    denominator, and counted on its own.
- **What the figures are not.** The steps and cases of a resource are counts of what was
  recorded: not a measure of productivity, of utilisation or of individual performance, and
  no result ranks resources. A return is a recorded sequence of steps, by itself neither
  rework nor inefficiency; work done in parallel produces handovers and returns. A handover is
  two neighbouring steps that different resources recorded, not proof that work was passed on.
  A breach says that the record holds no end within the limit, not why. No verdict is
  attributed to a resource.
- **Not built:** NetworkX and the graph measures it would serve (centrality, communities,
  similarity of profiles); the two networks are counts per pair of resources, which Polars
  groups (ADR-0050). Workload over time and resource-activity profiles (TB-48), a drawing of a
  network (TB-49), returns over chosen activities (TB-50), business calendars, working hours
  and pauses of an SLA clock (TB-51), editing a rule in the browser, and a breach per resource.
- **Owns:** nine tables in one additive migration (`c9b4e2d7a1f5`): `organization_job`, one
  request of either kind; the immutable analysis, `organization_result` with
  `organization_resource` (the number and the name of each resource, and its counts),
  `organization_pair` (each pair with a common case: the handovers each way and the common
  cases), `organization_case` (the classes of its neighbouring pairs, its resources as
  numbers, its return class) and `organization_handover` (the two records behind every
  handover); the rules, `sla_rule`, which belong to no dataset; and the immutable evaluation,
  `sla_result` with `sla_case` (the verdict of every case and the records it rests on).
  Triggers refuse every update of the eight tables that are not the job. A result is
  identified by the dataset's fingerprint, the algorithm and its version, the schema version,
  the configuration and, for an evaluation, the rule's checksum; it carries a checksum and
  leaves only with its dataset. A rule is identified by the checksum of its canonical
  document, is immutable, and is deleted only while no result and no live job names it. Every
  total that a page shows is a stored column, or a sum or difference of stored columns;
  nothing is counted per request. The name of a resource has no index and no constraint, and
  leaves the API only through `pulse.pseudonyms`.
- **API:** sixteen operations under `/api/v1`: `datasets/{id}/organization` (request an
  analysis, analyses of a dataset); `organization-jobs/{id}`, the job of either kind;
  `organization-results/{id}` with four lists behind it (resources, pairs, cases, handovers);
  `sla-rules` (import, list, one, delete); `datasets/{id}/sla` (request an evaluation,
  evaluations of a dataset); and `sla-results/{id}` with its cases. Four are writes: the two
  requests, the import and the deletion; demo mode refuses them and serves the twelve reads.
  The seventeenth operation of the phase, `GET /presentation`, belongs to `pulse.pseudonyms`.
  A resource is addressed by its number in a result, never by its name, and is sent as that
  number and a label. Every list is a keyset page under `PULSE_PROVENANCE_TIMEOUT_MS`, and a
  page ends before the row that would take its answer above 1,048,576 bytes. The API sends
  whole numbers and no share, ratio or percentage.
- **Pages:** ten, and the sections "Resources and handovers" and "Service levels" on the
  dataset page: an analysis, one resource, the handovers, the cases and one case of an
  analysis; the job of either computation; the list of SLA rules and one rule; an evaluation
  and its cases. The networks are shown as a list of pairs and, for at most 12 resources, a
  matrix; nothing is drawn. Every page that shows a resource says so when the deployment
  shows pseudonyms.
- **Runs in:** the worker, as the sixth job on the shared lease protocol (`pulse.leasing`),
  with one job table and one pipeline for both kinds. The lease is renewed at every stage
  boundary and while the engine works. The API reads a rule document itself, off the event
  loop, in one pass over at most 16,384 bytes at the default limit.
- **Limits:** eight settings, none of them part of an identity, because each one only
  refuses. Six for the module: the events of a dataset (`PULSE_ORGANIZATION_MAX_EVENTS`,
  1,000,000, refused at the request and in the worker), the resources of an analysis
  (`PULSE_ORGANIZATION_MAX_RESOURCES`, 5,000, at most 50,000), the pairs of resources with a
  common case (`PULSE_ORGANIZATION_MAX_PAIRS`, 100,000, at most 1,000,000), the lease and the
  attempts of a job (`PULSE_ORGANIZATION_LEASE_SECONDS`, 600, and
  `PULSE_ORGANIZATION_MAX_ATTEMPTS`, 3, at most 10) and the bytes of a rule document
  (`PULSE_SLA_RULE_MAX_BYTES`, 16,384, at most 262,144). Two for the presentation of
  resources: `PULSE_RESOURCE_NAMES` (`recorded` by default, or `pseudonymised`) and
  `PULSE_RESOURCE_PSEUDONYM_KEY`, a secret that only the API process reads. Without a setting
  of their own: the pairs of resources summed over the cases may not pass 100 times the pairs
  limit; a rule has at most 4 conditions of at most 50 values and a limit of 1 to 315,360,000
  seconds. A limit refuses the whole analysis and nothing is stored: the job fails with
  `too_many_resources` or `too_many_resource_pairs`, never with a smaller network.
- **Depends on:** Event Log Management's public service only (the two reads above, dataset
  identity and lock), and no other module; no module imports it. A pure engine
  (`organization.engine`) uses Polars and the standard library only, and its analysis and its
  evaluation do not import each other; import-linter enforces these boundaries.
- **Privacy:** resource identifiers are personal data in many logs. The stored tables hold
  the names; pseudonymised views replace them in what the API sends and are not
  anonymisation. See the threat model, boundary B13.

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
