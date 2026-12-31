# Pulse

## Codebase overview

Pulse is an open-source process intelligence platform: it turns event logs into process
models and metrics that trace back to source events. Phase 01 is built: CSV, JSON and XES
ingestion with traceable quality reports (modules `event_logs` and `ingestion`), seeded
synthetic datasets, and the import UI. Phase 02 adds native process discovery (module
`discovery`: a pure Polars directly-follows graph engine, versioned models, provenance,
background jobs on the shared `pulse.leasing` protocol). No PM4Py. Phase 03 adds the
process explorer: bounded graph views over stored models (absolute filters, refused whole
over budget), drawn with React Flow and laid out by ELK in a Web Worker. Phase 04 adds
process analytics (module `analytics`: a pure Polars engine for elapsed time, throughput
under a declared completion policy, lifecycle-paired processing and waiting time, rework
and bottleneck rankings; immutable results with paginated provenance; the explorer's time
measure). Phase 05 adds process variants (module `variants`: grouping of cases into
variants, comparison of two periods, clustering of similar variants). Phase 06 adds
conformance checking (module `conformance`: reference models declared as imported block
documents, a verdict per case over every admissible order of its steps, alignments, fitness
and deviations). Phase 07 adds organisational and SLA intelligence (module `organization`:
steps and cases per resource, handovers with two bounds, returns, SLA rules imported as
documents with a verdict per case) and pseudonymised resource views (`pulse.pseudonyms`, a
deployment setting applied by the API; pseudonymisation, not anonymisation). Six job
pipelines share the leasing protocol.

**Stack:** Python 3.12 (FastAPI, SQLAlchemy 2 + psycopg 3, Alembic, Celery, Polars,
structlog; uv), Next.js 16 / React 19 / TypeScript 5.9 (npm workspaces; React Flow, ELK;
Vitest), PostgreSQL 18, Redis 8, Docker Compose, Playwright with axe-core.

**Structure:** `apps/api` (package `pulse`), `apps/web`, `packages/contracts` (generated
OpenAPI + types), `tests/e2e`, `infrastructure/docker`, `docs/` (architecture, ADRs,
threat model, roadmap).

For detailed architecture, see [docs/CODEBASE_MAP.md](docs/CODEBASE_MAP.md).

## Working rules

- Run `make help` for commands; `make check` before committing, `make e2e` with the stack up.
- Changing an API response model requires `make contracts` and committing the result.
- Changing tables requires a reviewed Alembic migration (`make migration name="..."`).
- Significant decisions get an ADR in `docs/adr/` (see `docs/adr/README.md`).
- No analytics without traceability to source events, and no generative models in the
  engine (ADR-0012). No fake data in the UI.
- Module boundaries are enforced by import-linter; other modules use
  `pulse.modules.<module>.service` only.
- License: Apache-2.0 (ADR-0004). PM4Py is never a dependency.
