# Roadmap

Pulse is delivered in phases. Each phase ends with an architectural review, and the next
phase starts only after approval. Phases have exit criteria, not dates: a phase is done
when its criteria are demonstrably met.

| Phase | Deliverable | Modules | Status |
| --- | --- | --- | --- |
| 00 | Foundation and architecture | Platform only | Done (conditionally approved 2026-12-14) |
| 01 | Event log ingestion | Event Log Management, Data Ingestion, synthetic data generators | Done (merged 2026-12-14 after review 01) |
| 02 | Native process discovery engine | Process Discovery | Done (merged 2026-12-14 after review 02) |
| 03 | Interactive process explorer | Process Discovery (graph views), web: process explorer | Done (merged 2026-12-14 after review 03) |
| 04 | Performance and bottleneck analysis | Process Analytics, web: analytics and the explorer's time measure | Done (merged 2026-12-18; accepted at review 04 with qualifications) |
| 04.1 | Hardening | Process Analytics | Done (merged and accepted 2026-12-21 at G3) |
| 05 | Process variant explorer | Process Variants, web: variant pages | Done (merged and accepted 2026-12-22 at G2) |
| 06 | Conformance checking | Conformance Checking, web: conformance pages | Done (accepted 2026-12-28 at G2, merged 2026-12-29) |
| 07 | Organizational and SLA intelligence | Organizational Intelligence, web: organisation and SLA pages | Done (accepted at G2 with conditions and merged, 2026-12-31) |
| 08 | Product Design & UX | Web, cross-cutting | Planned; starts after the approval of its design brief |
| 09 | Security, Performance & Accessibility | Cross-cutting | Planned |
| 10 | Deployment & Public Release | Demo mode, deployment | Planned |
| v1.1 | Process simulation | Simulation | Deferred to v1.1 (owner, 2026-12-24; confirmed 2026-12-31) |

**Release scope (owner, 2026-12-24 and 2026-12-31).** The phases before the public release are
08, 09 and 10, in that order. Process simulation, planned as Phase 08 until 2026-12-31, is deferred
to v1.1: no exit criterion of the phases before the release, no release blocker and no demo
scenario depends on it ([record of 2026-12-24](engineering/ai-engineering/phase-06/g0-decision.md);
[record of 2026-12-31](engineering/ai-engineering/phase-07/g2-decision.md)). Every
[release blocker](engineering/exceptions-and-release-blockers.md) and TB-22 stay mandatory for
v1.0, passing remote CI among them.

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

Scope approved at the Phase 00 review.

- **Prerequisites:** import-linter module boundaries; a SQLAlchemy model registry so that
  Alembic drift detection is meaningful; ingestion contracts and contract tests; the
  central backend write guard for demo mode ([ADR-0013](adr/0013-public-demo-without-accounts.md));
  ADRs for event storage, ordering and immutability, and for the ingestion job lifecycle.
- **Canonical event model:** `event_id`, `dataset_id`, `case_id`, `activity`, UTC
  `timestamp`, `source_sequence`, optional `resource`, `lifecycle`, `attributes`, with
  written semantics for identity, ordering ties, provenance, precision, missing
  timezones, duplicates, repeated activities, immutability, versioning and deletion.
- **Formats:** CSV (explicit delimiter and encoding), JSON (documented contract), XES
  (no external entities, no DTDs, bounded nesting), with field mapping. Content is
  validated independently of file extensions; compressed input is out of scope.
- **Ingestion lifecycle:** an explicit state machine (pending → validating → processing
  → completed | failed) in PostgreSQL; idempotent Celery tasks safe under duplicate
  delivery; transactional publication; retries; cleanup of failed staging data;
  protection against two workers processing one job.
- **Data quality report:** deterministic counts, each traceable to source records; strict
  and permissive validation policies; nothing discarded silently.
- **Limits:** upload size, record count, field length, nesting depth and JSON record size.
  Memory is bounded by these limits, not constant: validated events are held in memory
  until loading ([baseline](benchmarks/phase-01-ingestion.md)).
- **API:** ingestion, job status, dataset listing and metadata, paginated events, quality
  reports, dataset deletion in local mode.
- **Web:** select a file, inspect its structure, map fields, set options, start, follow
  real progress, review validation results, explore events.
- **Synthetic generators:** deterministic, seeded generators for IT Service Management,
  Order-to-Cash and Employee Onboarding, with controlled edge cases and hand-verifiable
  fixtures.
- **Benchmarks:** ingestion of 10,000, 100,000 and 1,000,000 events, reporting duration,
  throughput, peak memory and environment. No targets before a baseline exists.

**Exit criteria:** the same log in CSV, JSON and XES imports to identical canonical
events; every event and every report count traces to its source record; malformed and
hostile inputs are rejected with specific reasons; a crash or duplicate delivery never
publishes a partial dataset; demo mode rejects every write.

## Phase 02: Native process discovery engine

Scope as approved at architectural review 01: **the directly-follows graph only**.

- **Process Discovery**, implemented natively
  ([ADR-0004](adr/0004-licensing-and-process-mining-engine.md), ADRs 0017 to 0022): a pure
  Polars engine with an independent reference implementation, explicit semantics and
  invariants, immutable versioned models with deterministic identities and checksums,
  background jobs on the shared lease protocol, paginated provenance for every node and
  edge, and explicit resource limits.
- A minimal web interface: request a model, follow the job, read activity and transition
  tables, drill into their events. The visual explorer is phase 03.
- Ground truth: hand-calculated DFG fixtures, and each scenario's generating model
  declared separately from what a sampled log shows
  ([dataset strategy](architecture/synthetic-dataset-strategy.md)).
- Benchmarks at 10,000, 100,000 and 1,000,000 events and on a high-cardinality log.

Other discovery algorithms (the inductive miner, Petri nets, BPMN, PNML export) need
their own architectural approval and are not part of this phase.

**Exit criteria:** every invariant holds and is enforced by tests; the engine agrees with
the reference implementation and with hand calculations; observed graphs stay within the
generating models; every node and edge count resolves, through the API, to exactly that
many events or event pairs; identical inputs give identical checksums across formats.

## Phase 03: Interactive process explorer

Scope as approved at architectural review 02, ADRs 0023 to 0027:

- **Graph views** derived from the stored model: absolute frequency thresholds on
  activities and transitions, exact counts of what is shown and hidden, stable view
  identities, and rendering budgets. A view over budget is refused whole with a filter
  that fits.
- **The explorer** (React Flow, ELK layout in a Web Worker): zoom, pan, fit, an overview
  map, selection with an inspector, search, observed start and end activities, URL state,
  a list mode as the non-graph alternative, and links from every count to its events.
- **Accessibility and rendering evidence:** keyboard paths, axe audits at desktop and phone
  sizes, and a rendering benchmark from 8 / 12 to the 2,000 / 80,000 stress model.

Filtering cases by their start or end activity, durations, bottlenecks and variants are
not part of this phase.

**Exit criteria:** every number on the map drills down to its events through the existing
provenance API; no view is cut to fit; the map stays responsive within the rendering
budget; keyboard navigation reaches every activity, and every transition through the
inspector or the list.

## Phase 04: Performance and bottleneck analysis

Scope as approved at architectural review 03, ADRs 0028 to 0032:

- **Temporal semantics** in UTC microseconds: inter-event elapsed time per transition,
  observed case span, case throughput under a declared completion policy (complete, open,
  missing start, undetermined), lifecycle-supported processing and waiting time, rework.
  Nothing is presented as processing time without start events behind it.
- **Lifecycle pairing** that reports ambiguity instead of guessing: overlapping
  executions, missing starts and completes, resources that differ, interruptions.
- **Statistics:** count, median, p90, p95, mean, extremes and fixed-bin histograms, with
  exact integer arithmetic; **bottleneck indicators** ranked by a stated statistic with a
  minimum sample, derived on request, never stored, never a cause.
- **Results** named by dataset, model, engine version and policies; immutable; computed by
  leased jobs; every aggregate reconciled with paginated observations that carry event
  IDs.
- **The explorer's time measure:** times on the transitions of the current view, from a
  stored result, with inspection, a list alternative and the provenance of each figure.
- **Ground truth:** seven hand-calculated fixtures, an independent reference implementation
  under property-based tests, and the simulation's own record of the three scenarios.

Arrival rates, business calendars, variants, conformance, SLA rules, organisational
networks, simulation, prediction and causal analysis are not part of this phase.

**Exit criteria:** each metric matches the hand calculations, the independent reference
implementation and the scenarios' ground truth; each figure drills down to the
observations it was computed from, and they reconcile; no duration exists without the
events to support it.

**Review 04 (2026-12-18): accepted as CONDITIONAL GO**, with the dispositions in the
[final review](engineering/ai-engineering/readiness/phase-04-review.md). ADR-0028 to ADR-0032
are accepted with qualifications. The drill-down criterion is partly met: some quality and
lifecycle counts do not drill down yet (TB-01, deferred). Open items are in the
[technical backlog](engineering/technical-backlog.md).

## Phase 04.1: Hardening

A hardening cycle between Phase 04 and Phase 05, and the first engineering cycle run
entirely under the Personal AI Engineering Framework v0.1: planning, agent orchestration,
implementation, independent review, QA, evidence and architectural acceptance
([workflow](engineering/ai-engineering/future-phases.md)).

- **Mandatory scope:** the two corrections review 04 requires before Phase 05: TB-02 (an
  end activity's tied start and complete make a case `undetermined`; ADR-0028) and TB-03
  (the unknown-activity error echoes submitted names; ADR-0009).
- Further [backlog](engineering/technical-backlog.md) items only as the approved brief (G0)
  names them. No Phase 05 work.

**Exit criteria:** TB-02 and TB-03 are corrected, with tests that fail on the old
behaviour; the affected decision records are amended; every delivery gate passes on the
exact delivered commit; the phase is accepted at its architectural review.

**Accepted at G3 (2026-12-21)**, merged as PR #13 (`4b3b55c`). Delivered: TB-02, TB-03, TB-05,
TB-07 and TB-10, and TB-08 in part (a waiting time shows when the earlier step completed, not
which activity it was; TB-21). ADR-0038 is accepted and amends ADR-0028's tie check; the
analytics algorithm version is 1.1.0, and stored 1.0.0 results are served as they were computed.
TB-17 to TB-21 are open in the [backlog](engineering/technical-backlog.md). Evidence, risks and
compatibility limits: the
[closure report](engineering/ai-engineering/phase-04.1/closure-report.md).

## Phase 05: Process variant explorer

Process Variants: variant ranking, comparison between two filters or periods, documented
clustering of near-identical variants.

**Exit criteria:** variant counts on the `tiny` tier match hand-written expectations;
comparison results are reproducible from the stored filter definitions.

**Accepted (owner, G2, 2026-12-22), merged as pull request #15.** Both criteria are met.
Delivered: the ranking of variants with its filters, stored comparisons that keep "new" and
"disappeared" apart from what unrecorded order could explain, and groups of similar variants
with their differences. ADR-0039 to ADR-0042 are accepted. Evidence and open points: the
[closure report](engineering/ai-engineering/phase-05/closure-report.md). TB-13 (one copy of the
job code instead of four) comes before Phase 06, and TB-22 before a public demo.

**Maintenance after Phase 05 (closed by the owner, 2026-12-23).** TB-13 is merged as pull request
#18: the four job pipelines share one runner
([ADR-0043](adr/0043-one-runner-for-leased-jobs.md)). Three routine stack commands run without a
question (FM-01, pull request #17). What Phase 06 meets:
[readiness](engineering/ai-engineering/maintenance/phase-06-readiness.md).

## Phase 06: Conformance checking

Scope as decided by the owner at G0 (2026-12-24,
[record](engineering/ai-engineering/phase-06/g0-decision.md)) and approved at G1 (2026-12-24,
[record](engineering/ai-engineering/phase-06/g1-decision.md)); the records were accepted with
the phase on 2026-12-28
([ADR-0044](adr/0044-reference-models-are-declared-block-models.md),
[ADR-0045](adr/0045-conformance-verdicts-over-admissible-orders.md),
[ADR-0046](adr/0046-conformance-results-per-form-with-budgets.md)):

- **Reference models** that a person declares and imports as a document: sequence, choice,
  parallel work, repetition and optional parts.
- **A verdict per case** over every admissible order of the steps that share an instant:
  conforming when all orders fit the model, deviating when none does, undetermined
  otherwise, with the reason (an unrecorded order, or a computational limit). A deviating
  case that may only be unfinished is told apart.
- **Alignments** that explain each deviating case step by step, **fitness**, and
  **deviations per case**, each opening onto its cases and events.

Models discovered from a log and token-based replay are not part of this phase (owner, G0),
and are in no later phase of this roadmap. Precision was named in the first scope; the owner
deferred it beyond v1.0 at G1 (TB-30 in the
[technical backlog](engineering/technical-backlog.md)), without naming a release for it.

**Exit criteria:** in each of the three noisy synthetic logs, the cases the check calls
deviating are exactly those the independent ground truth calls deviating, and among them
the cases marked "may be incomplete" are exactly those it marks so; the undetermined cases
are exactly those it calls undetermined, each with the same reason; and every other case
with a completed activity is conforming. The ground truth is a verdict per case, written by
hand before the engine: for every case the generator changed, and for every unchanged case
in which two activities share an instant. Not every injected change is a violation, and not
every unchanged case is conforming. The ground truth never gives a computational limit as a
reason, so no case of these logs may be undetermined for that reason.

**Accepted (owner, G2, 2026-12-28: a conditional go, with one wording fix and the final gates
before the merge), merged as pull request #20 on 2026-12-29.** The tests of the exit criterion passed in `make check`, on
the three noisy logs of 100 cases each
([gate table](engineering/ai-engineering/phase-06/evidence/gate-table.md)); the gates on the
final commit are in the acceptance report. Delivered: reference models imported as documents, a verdict per
case over every admissible order with its reason, and alignments, fitness and deviations that
open onto their cases and events. ADR-0044 to ADR-0046 are accepted, with the amendments made to
ADR-0044 and ADR-0046 after G1. The rest of TB-39 (database error texts in the log) is release
blocker RB-10, for Phase 09. The
[benchmark](benchmarks/phase-06-conformance.md) ran on 2026-12-28 with no failure of execution
and missed three of its targets, one of them material: another request during the import of a
model (207.7 ms at most against 100 ms), the import of the slowest accepted model (2.177 s
against 2 s) and the stored result of the ITSM log (65.3 MB against 60 MB). The owner accepted
the three as exceptions the same day, with the targets unchanged
([EX-2](engineering/exceptions-and-release-blockers.md)); RB-8 stays open, and building a model
outside the API process is TB-47. Evidence and open points: the
[closure report](engineering/ai-engineering/phase-06/closure-report.md) and the
[acceptance report](engineering/ai-engineering/phase-06/acceptance-report.md).

## Phase 07: Organizational and SLA intelligence

Organizational Intelligence: handover and working-together networks, workload,
reassignment ("ping-pong") analysis, and pseudonymised resource views. SLA intelligence:
user-defined SLA rules (for example "P1 resolved within 4 hours") evaluated against
events, so each breach is derived and traceable, never an imported flag.

**Exit criteria:** handover counts and SLA breaches on the `tiny` tier match hand-written
expectations; resource names can be pseudonymised in every view.

**Done: accepted at G2 with conditions (owner, 2026-12-31,
[record](engineering/ai-engineering/phase-07/g2-decision.md)) and merged the same day as pull
request #22 ([closure report](engineering/ai-engineering/phase-07/closure-report.md)).** The four
records are accepted
([ADR-0047](adr/0047-organisational-measures-over-steps-and-recorded-places.md),
[ADR-0048](adr/0048-resource-names-pseudonymised-by-the-api.md),
[ADR-0049](adr/0049-sla-rules-are-declared-documents-and-breaches-are-derived.md),
[ADR-0050](adr/0050-organisation-and-sla-results-are-two-stored-computations.md)). Two results
of the last gate stay on record as they were: the
[benchmark](benchmarks/phase-07-organization.md) missed one target, on the first page of two lists
older than this phase right after a fresh import (212.8 and 202.8 ms against 100 ms), accepted as
[EX-3](engineering/exceptions-and-release-blockers.md) with the target unchanged; and the
end-to-end suite, which passes with recorded names, ended on a pseudonymised deployment with 70
passed, 1 failed and 2 not run, on an accessibility check of an older table (TB-20, mandatory
within Phase 08; release blocker RB-11). Evidence and open points: the
[acceptance report](engineering/ai-engineering/phase-07/acceptance-report.md).

The design was approved on 2026-12-29
([record](engineering/ai-engineering/phase-07/g1-decision.md)), with how the exit criteria are
read:

- **Handover counts** are, for `itsm-tiny` and for hand-written fixtures: the neighbouring
  steps of every case in four classes (a handover, the same resource, a resource not recorded,
  an order not recorded), the handovers of every ordered pair of resources, and each handover
  with its two records. A handover is counted only where the log fixes both resources; the
  rest is counted as not recorded, and the result states two bounds.
- **SLA breaches** are the verdict of every case under three hand-written rules on `itsm-tiny`
  and under the rules of the fixtures: met, breached, open, undetermined, not applicable, or
  without a start. A case of which the log does not record whether a rule applies is counted
  on its own and is in no denominator.
- **Pseudonymised in every view** means: with the deployment's setting on, no resource member
  and no resource label of any `GET` answer of the API holds a recorded name, and every page
  that shows a resource says that it shows pseudonyms and that pseudonyms are not anonymity.
  Other fields of a log are not covered.

**Time of an SLA rule is wall-clock time in UTC.** A case without a recorded end is breached
only when its own later events lie beyond the limit, and open otherwise.

**Not built in this phase** (owner, 2026-12-29; rows in the
[technical backlog](engineering/technical-backlog.md)): workload over time and
resource-activity profiles, since workload is steps and cases per resource as totals (TB-48); a
drawing of a network, since the networks are tables (TB-49); returns over chosen activities
(TB-50); and business calendars, working hours and pauses of an SLA clock (TB-51). No count of
this phase is a measure of productivity, utilisation or individual performance, and a recorded
return is by itself neither rework nor inefficiency.

## Phase 08: Product Design & UX

Named by the owner on 2026-12-31
([record](engineering/ai-engineering/phase-07/g2-decision.md)). It starts after its design brief is
approved (Phase 07 is merged); the brief sets its scope and its exit criteria, and none is
written here before it.

Assigned to it by the owner at G2 of Phase 07:

- **TB-20, mandatory:** every table that scrolls sideways can be reached by keyboard, the older
  tables of the analytics and model pages among them
  ([technical backlog](engineering/technical-backlog.md)).
- **TB-53, in its visual acceptance:** a check of what the pages look like, which no gate holds
  today.

## Phase 09: Security, Performance & Accessibility

Named by the owner on 2026-12-31; until then "UX, performance and accessibility".

- Performance budgets measured on the `medium` and `large` tiers (import throughput,
  discovery time, page responsiveness), with profiling-driven fixes.
- WCAG 2.2 AA audit and fixes.
- A content security policy with nonces, and self-hosted API documentation assets.
- Assigned by the owner at G2 of Phase 06 (2026-12-28): database error texts in the log no
  longer quote row data (release blocker RB-10, the rest of TB-39), and the tests that failed
  once and passed when run again are investigated (TB-28), without a weaker assertion.
- Assigned by the owner on 2026-12-31: the cause of the two older pages that took over 200 ms
  right after a fresh import is investigated (TB-56; EX-3 until then).

**Exit criteria:** budgets met and recorded in the repository; automated accessibility
checks pass in e2e; the CSP is enforced without violations in e2e.

## Phase 10: Deployment & Public Release

Named by the owner on 2026-12-31; until then "Public release and portfolio case study".

- **Demo mode** ([ADR-0013](adr/0013-public-demo-without-accounts.md)): seeded, read-only
  demo workspaces for the three scenarios; every write rejected server-side; bounded
  analysis cost; rate limiting.
- **Deployment:** TLS, encrypted and authenticated internal connections (PostgreSQL,
  Redis), a deployment guide, and reset of the demo from its seed.
- **Case study:** a written walkthrough of the architecture, the algorithms, the
  correctness evidence, and the trade-offs, linked from the README.

**Exit criteria:** the public demo works without sign-up; a write attempt in demo mode
returns a problem document and changes nothing; the threat model's demo controls are all
*Implemented*; every public-release blocker in
[exceptions and release blockers](engineering/exceptions-and-release-blockers.md) is
closed, including passing remote CI and the end-to-end suite passing in both modes of resource
names (RB-11).

## After v1.0: process simulation (v1.1)

Deferred by the owner on 2026-12-24, and again on 2026-12-31, when its number, Phase 08, went to
Product Design & UX: not part of Pulse v1.0.

Simulation: scenarios parameterised from observed data, seeded runs, comparison against
the observed baseline, always labelled as simulated.

**Exit criteria:** a scenario with unchanged parameters reproduces the observed
distributions within stated tolerances; the same seed gives identical results.
