# ADR-0005: PostgreSQL, SQLAlchemy 2 with psycopg 3, and Alembic

- Status: Accepted (Phase 00 review, 2026-12-14)
- Date: 2026-12-13

## Context

Pulse stores workspaces, event log metadata, import jobs, and later the events
themselves, plus derived models and results. It needs transactions, strong typing,
JSON for heterogeneous event attributes, and room for analytical queries. The API is
async (FastAPI). Workers and migrations are synchronous code.

## Decision

- **PostgreSQL 18** is the system of record.
- **SQLAlchemy 2.x** is the ORM and SQL toolkit. Platform code defines one declarative
  `Base` with a constraint naming convention, so migrations get deterministic constraint
  names.
- **psycopg 3 is the only driver**, for both the async engine (API) and the sync engines
  (Alembic, Celery). `PULSE_DATABASE_URL` accepts `postgresql://` and is normalised to
  `postgresql+psycopg://`; any other driver is rejected at startup.
- **Alembic** owns schema changes. Migrations ship inside the `pulse` package
  (`script_location = pulse:migrations`), so the running image always contains the
  migrations it expects. The database URL is read from validated settings, never from
  `alembic.ini`.
- Migrations run as a **one-shot `migrate` service** before the API and worker start
  (`service_completed_successfully` in Compose), not inside API startup. This avoids
  several replicas racing to migrate, and a failed migration stops the deploy visibly.
- Two checks protect the schema. Both are integration tests that run in CI against a
  fresh database: `alembic check` fails on model changes that lack a migration, and an
  upgrade → downgrade → upgrade round trip must succeed.
- **`alembic check` only sees models that have been imported.** While there are no
  models the drift check passes trivially. Phase 01 must make `migrations/env.py` import
  every module's models, through one registry function in `pulse.database`, and add a
  test that fails if a module's models are missing from it.

Phase 00 ships an empty baseline revision. It gives later migrations a common root and
gives the readiness check a revision to compare against.

## Alternatives considered

- **asyncpg for the API, psycopg2 for sync code.** Two drivers with different type
  handling and error classes, for a small speed gain the API does not need.
- **SQLModel.** It merges API schemas with table models, which couples the HTTP contract
  to storage. Pulse keeps them separate.
- **Raw SQL with a query builder.** Possible, but SQLAlchemy Core gives that anyway, with
  the ORM available where it helps.
- **Columnar storage (DuckDB or Parquet) for events.** It may be right for large event
  volumes. That decision belongs to Phase 01 (Event Log Management), with measurements.
  PostgreSQL stays the system of record either way.

## Consequences

- One driver to configure and understand.
- The readiness check reports `not_ready` while the schema is behind, which turns a
  forgotten migration into a visible deploy failure.
- psycopg is LGPL-3.0, which is compatible with Pulse's license
  ([ADR-0004](0004-licensing-and-process-mining-engine.md)).

## Implementation notes

- 2026-12-14 (Phase 01): `pulse.modules.load_all_models()` discovers every module's
  `models.py`; `migrations/env.py` calls it, so `alembic check` sees every table. A unit
  test asserts that the registry finds all module tables.
