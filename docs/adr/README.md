# Architecture decision records

Each record captures one decision: the context that forced it, what was decided, the
alternatives weighed, and the consequences accepted. Records are immutable once accepted.
A changed decision gets a new record that supersedes the old one.

Format: lightweight [MADR](https://adr.github.io/madr/). Copy [template.md](template.md) to
start a new record.

| # | Decision | Status |
| --- | --- | --- |
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](0002-modular-monolith.md) | Modular monolith with explicit domain boundaries | Accepted |
| [0003](0003-monorepo-layout-and-toolchains.md) | Monorepo layout and toolchains | Accepted |
| [0004](0004-licensing-and-process-mining-engine.md) | Apache-2.0 and a native process mining engine | Accepted (revised at review) |
| [0005](0005-persistence-postgresql-sqlalchemy-alembic.md) | PostgreSQL, SQLAlchemy 2 with psycopg 3, Alembic | Accepted |
| [0006](0006-asynchronous-processing-celery-redis.md) | Background processing with Celery on Redis | Accepted |
| [0007](0007-web-frontend-nextjs-server-side-api-access.md) | Next.js web app that calls the API server-side | Accepted |
| [0008](0008-api-contract-openapi-generated-types.md) | OpenAPI as the contract, with generated TypeScript types | Accepted |
| [0009](0009-error-model-rfc9457-problem-details.md) | RFC 9457 Problem Details for every error | Accepted |
| [0010](0010-observability-structured-logging.md) | Structured JSON logging with request correlation | Accepted |
| [0011](0011-health-and-readiness-semantics.md) | Liveness and readiness semantics | Accepted with a restriction |
| [0012](0012-deterministic-traceable-analytics.md) | Deterministic, explainable, traceable analytics | Accepted |
| [0013](0013-public-demo-without-accounts.md) | Public demo without accounts: local and read-only demo modes | Accepted |
| [0014](0014-event-storage-ordering-immutability.md) | Event storage, identity, ordering and immutability | Accepted (Phase 01 review, with corrections) |
| [0015](0015-ingestion-job-lifecycle.md) | Ingestion job lifecycle: state machine, leases, idempotency | Accepted (Phase 01 review, with corrections) |
| [0016](0016-browser-api-proxy.md) | Browser access to the API through a same-origin proxy | Accepted (Phase 01 review, with corrections) |
| [0017](0017-discovery-engine-architecture.md) | Discovery engine architecture | Accepted (Phase 02 review, with corrections) |
| [0018](0018-dfg-semantics-and-limitations.md) | Directly-follows graph semantics and limitations | Accepted (Phase 02 review, with corrections) |
| [0019](0019-process-model-identity.md) | Process model identity, versioning and canonical form | Accepted (Phase 02 review, with corrections) |
| [0020](0020-provenance-and-drill-down.md) | Provenance and drill-down | Accepted (Phase 02 review, with corrections) |
| [0021](0021-discovery-execution-and-caching.md) | Discovery execution lifecycle and caching | Accepted (Phase 02 review, with corrections) |
| [0022](0022-discovery-limits-and-complexity.md) | Discovery resource limits and analytical complexity | Accepted (Phase 02 review, with corrections) |
| [0023](0023-graph-view-and-filter-contract.md) | Graph views are derived from the stored model, bounded, and refused whole | Accepted (Phase 03 review) |
| [0024](0024-graph-layout-elk-in-a-worker.md) | Layout with ELK's layered algorithm in a Web Worker, ordered by the process | Accepted (Phase 03 review, with F-13) |
| [0025](0025-rendering-budgets-and-degradation.md) | Rendering budgets of 300 activities and 1,500 transitions, with explicit degradation | Accepted (Phase 03 review) |
| [0026](0026-explorer-interaction-and-accessibility.md) | Explorer interaction: URL state, keyboard paths, an inspector, a non-graph alternative | Accepted (Phase 03 review, with F-14 and F-17) |
| [0027](0027-view-identity-cursors-and-caching.md) | View identity, no view cursors, and no view caching | Accepted (Phase 03 review, with F-15 and F-16) |
| [0028](0028-temporal-semantics-and-case-completeness.md) | Temporal metric semantics, case completeness and censoring | Accepted (Phase 04 review); tie check at the last instant amended by 0038 |
| [0029](0029-lifecycle-pairing.md) | Lifecycle pairing: which start and which complete form one execution | Accepted (Phase 04 review, with qualifications) |
| [0030](0030-analytics-identity-execution-and-caching.md) | Analytics result identity, versioning, execution and caching | Accepted (Phase 04 review, with qualifications: retention TB-06, memory TB-04) |
| [0031](0031-distribution-statistics-and-bottleneck-indicators.md) | Distribution statistics and bottleneck indicators | Accepted (Phase 04 review, with qualifications) |
| [0032](0032-metric-provenance-and-overlays.md) | Metric provenance, reconciliation, and overlays on graph views | Accepted (Phase 04 review, with TB-01 deferred) |
| [0033](0033-multi-agent-engineering-on-orca.md) | Multi-agent engineering on Orca's native orchestration, with cross-vendor review and human gates | Proposed |
| [0034](0034-least-privilege-agent-permissions.md) | Autonomous engineering with governance: sandboxed autonomy, hard safeguards, approvals at gates | Proposed |
| [0035](0035-repository-knowledge-sources-and-rag-readiness.md) | The repository is the knowledge base; retrieval is prepared for, not built | Proposed |
| [0036](0036-agents-run-on-existing-subscriptions-only.md) | Agents run on the owner's existing subscriptions only | Proposed |
| [0037](0037-adaptive-orchestration-and-engineering-retrieval.md) | Adaptive orchestration and engineering retrieval | Accepted |
| [0038](0038-completeness-tie-at-last-instant-follows-lifecycle-pairing.md) | The completeness check at a case's last instant follows lifecycle pairing | Accepted (Phase 04.1, G3); amends 0028 |
| [0039](0039-variant-semantics-completed-activities-in-source-order.md) | A variant is the sequence of a case's completed activities, in source order | Accepted (Phase 05, G2) |
| [0040](0040-variant-results-three-stored-computations.md) | Variant results are three stored computations, each with its own identity | Accepted (Phase 05, G2) |
| [0041](0041-case-filters-and-stored-variant-comparisons.md) | Case filters are versioned definitions, and a comparison calls nothing new that an unrecorded order could explain | Accepted (Phase 05, G2) |
| [0042](0042-variant-clusters-around-representatives.md) | Near-identical variants are grouped around a representative, by edit distance | Accepted (Phase 05, G2) |
| [0043](0043-one-runner-for-leased-jobs.md) | The leased job pipelines share one runner in `pulse.leasing`; replaces one consequence of ADR-0021 | Accepted (owner, 2026-12-23) |
| [0044](0044-reference-models-are-declared-block-models.md) | A reference model is a declared block model, imported as Pulse's own JSON document | Accepted (owner, 2026-12-28) |
| [0045](0045-conformance-verdicts-over-admissible-orders.md) | A case conforms when every admissible order of its steps is a run of the model, and deviates when none is | Accepted (owner, 2026-12-28) |
| [0046](0046-conformance-results-per-form-with-budgets.md) | A conformance result is stored per form, and its budgets are part of its identity | Accepted (owner, 2026-12-28) |
| [0047](0047-organisational-measures-over-steps-and-recorded-places.md) | Organisational measures are counted over steps, and a handover only between places whose resource the log fixes | Proposed (Phase 07; approved as the basis for implementation, 2026-12-29) |
| [0048](0048-resource-names-pseudonymised-by-the-api.md) | Resource names are pseudonymised by the API, for the whole deployment, with a keyed code per dataset | Proposed (Phase 07; approved as the basis for implementation, 2026-12-29) |
| [0049](0049-sla-rules-are-declared-documents-and-breaches-are-derived.md) | An SLA rule is a declared document, and a breach is a verdict derived from the first start and the first end that the log records | Proposed (Phase 07; approved as the basis for implementation, 2026-12-29) |
| [0050](0050-organisation-and-sla-results-are-two-stored-computations.md) | The organisational analysis and the SLA evaluation are two stored computations of one module, on one leased job | Proposed (Phase 07; approved as the basis for implementation, 2026-12-29) |

ADRs 0001–0013 were reviewed at the Phase 00 architectural review (2026-12-14). All were
accepted; 0011 with a restriction on rolling deployments; 0004 after revision to
Apache-2.0 and a native engine. New records start as *Proposed* and are accepted at the
review of the phase that introduces them.
