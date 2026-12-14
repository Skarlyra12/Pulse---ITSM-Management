# Architecture decision records

Each record captures one decision: the context that forced it, what was decided, the
alternatives weighed, and the consequences accepted. Records are immutable once accepted.
A changed decision gets a new record that supersedes the old one.

Format: lightweight [MADR](https://adr.github.io/madr/). Copy [template.md](template.md) to
start a new record.

| # | Decision | Status |
| --- | --- | --- |
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Proposed |
| [0002](0002-modular-monolith.md) | Modular monolith with explicit domain boundaries | Proposed |
| [0003](0003-monorepo-layout-and-toolchains.md) | Monorepo layout and toolchains | Proposed |
| [0004](0004-licensing-agpl-and-pm4py.md) | License Pulse under AGPL-3.0-or-later so it can build on PM4Py | **Proposed, needs a decision** |
| [0005](0005-persistence-postgresql-sqlalchemy-alembic.md) | PostgreSQL, SQLAlchemy 2 with psycopg 3, Alembic | Proposed |
| [0006](0006-asynchronous-processing-celery-redis.md) | Background processing with Celery on Redis | Proposed |
| [0007](0007-web-frontend-nextjs-server-side-api-access.md) | Next.js web app that calls the API server-side | Proposed |
| [0008](0008-api-contract-openapi-generated-types.md) | OpenAPI as the contract, with generated TypeScript types | Proposed |
| [0009](0009-error-model-rfc9457-problem-details.md) | RFC 9457 Problem Details for every error | Proposed |
| [0010](0010-observability-structured-logging.md) | Structured JSON logging with request correlation | Proposed |
| [0011](0011-health-and-readiness-semantics.md) | Liveness and readiness semantics | Proposed |
| [0012](0012-deterministic-traceable-analytics.md) | Deterministic, explainable, traceable analytics | Proposed |
| [0013](0013-public-demo-without-accounts.md) | Public demo without accounts: local and read-only demo modes | Proposed |

All Phase 00 records stay *Proposed* until the Phase 00 architectural review. Approving
the Phase 00 pull request accepts them, except 0004, which needs an explicit choice of
option.
