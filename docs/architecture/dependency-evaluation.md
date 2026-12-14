# Dependency evaluation

Versions and licenses were checked against PyPI and the npm registry on **2026-12-13**.
Pinned versions come from `apps/api/uv.lock` (64 Python packages) and
`package-lock.json` (438 npm packages). Re-run the commands under
[How this was checked](#how-this-was-checked) before relying on these numbers later.

## Summary of findings

| # | Finding | Effect on the stack |
| --- | --- | --- |
| 1 | **PM4Py 2.7.23.16 is AGPL-3.0-or-later** | Licensing decision required; see [ADR-0004](../adr/0004-licensing-agpl-and-pm4py.md). Not installed in Phase 00 |
| 2 | **TypeScript 7.0.2 is the latest release, but `eslint-config-next` 16.5.1 requires `>=4.8.4 <6.1.0` and `openapi-typescript` 7.13.0 requires `^5.x`** | Pinned to TypeScript **5.9.3**; Dependabot ignores major updates |
| 3 | **ESLint 10 is the latest release, but `eslint-plugin-react`, `-import` and `-jsx-a11y` (pulled in by `eslint-config-next`) declare peer support only up to ESLint 9** | Pinned to ESLint **9.39.5**; Dependabot ignores major updates |
| 4 | **Starlette 1.10 deprecates `httpx` in its test client in favour of `httpx2`**, caught by the test suite's `filterwarnings = error` | Tests use `httpx2` 2.18.1 (BSD-3-Clause, maintained by the Pydantic organisation) |
| 5 | **NetworkX 3.7 excludes Python 3.14.1 (`!=3.14.1, >=3.12`)** | Python **3.12** is the baseline in images and CI; 3.13 is also compatible |
| 6 | **PM4Py depends on pandas; Pulse's data layer is Polars** | Convert at the PM4Py call boundary only. Algorithms that need event-level traceability run natively on Polars |
| 7 | **PM4Py prints a license banner and tqdm progress bars to stdout** | Must be silenced in workers so the JSON logs stay parseable ([ADR-0010](../adr/0010-observability-structured-logging.md)) |
| 8 | **SQLAlchemy 2.1 no longer installs `greenlet` by default** | Depends on `sqlalchemy[asyncio]` for the async engine |

### Evidence for the future analytics stack (finding 1, 5, 6)

PM4Py, Polars and NetworkX are not dependencies yet; they arrive with the phases that use
them. To confirm they will fit, the full future set (the Phase 00 dependencies plus
`pm4py`, `polars` and `networkx`) was resolved and installed in a scratch environment on
Python 3.12.16:

- `uv pip compile` resolved 62 packages without conflicts, including pm4py 2.7.23.16,
  polars 2.2.0, networkx 3.7, pandas 3.1.2, numpy 2.5.5 and scipy 1.18.1.
- A smoke test ran `pm4py.discover_dfg` on a two-case log
  (`Register → Triage → Resolve`, `Register → Resolve → Close`) and returned exactly the
  hand-derived directly-follows graph: four edges, each with count 1; start
  `{Register: 2}`; end `{Resolve: 1, Close: 1}`. The inductive miner produced a net with
  5 places and 6 transitions, and token-based replay of the same log gave fitness 1.0.

## Runtime dependencies

### API and worker (Python 3.12)

| Package | Locked | License | Role | Alternatives considered |
| --- | --- | --- | --- | --- |
| FastAPI | 0.168.0 | MIT | HTTP framework, OpenAPI generation | Litestar (comparable, smaller ecosystem); Django REST (heavier, sync-first) |
| Starlette | 1.10.0 | BSD-3-Clause | ASGI toolkit under FastAPI | — |
| uvicorn[standard] | 0.56.0 | BSD-3-Clause | ASGI server (uvloop, httptools) | Granian, Hypercorn |
| Pydantic | 2.14.4 | MIT | Validation, response models | — |
| pydantic-settings | 2.16.4 | MIT | Environment configuration | dynaconf (more features than needed) |
| SQLAlchemy[asyncio] | 2.1.10 | MIT | ORM / SQL toolkit | SQLModel, raw SQL ([ADR-0005](../adr/0005-persistence-postgresql-sqlalchemy-alembic.md)) |
| Alembic | 1.20.1 | MIT | Schema migrations | — |
| psycopg[binary] | 3.3.10 | LGPL-3.0-only | PostgreSQL driver, sync and async | asyncpg plus psycopg2 (two drivers) |
| redis | 8.2.0 | MIT | Redis client (readiness, Celery transport) | — |
| Celery[redis] | 5.7.0 | BSD-3-Clause | Background jobs | RQ, Dramatiq, arq, Procrastinate ([ADR-0006](../adr/0006-asynchronous-processing-celery-redis.md)) |
| structlog | 26.1.0 | MIT OR Apache-2.0 | Structured logging | stdlib plus python-json-logger |

### Planned analytics dependencies (not installed yet)

| Package | Version checked | License | Phase | Notes |
| --- | --- | --- | --- | --- |
| PM4Py | 2.7.23.16 | **AGPL-3.0-or-later** | Process Discovery | Findings 1, 6, 7 |
| Polars | 2.2.0 | MIT | Event Log Management | Columnar, lazy, multi-threaded; event data layer |
| NetworkX | 3.7 | BSD-3-Clause | Organizational Intelligence | Handover and social networks; finding 5 |
| @xyflow/react (React Flow) | 13.1.0 | MIT | Process Discovery (UI) | Peer `react >= 18`, compatible with React 19.3 |

### Web (Node 24)

| Package | Locked | License | Role |
| --- | --- | --- | --- |
| next | 16.5.1 | MIT | Framework, server rendering, standalone output |
| react / react-dom | 19.3.1 | MIT | UI |

The production npm tree also contains `sharp`'s platform-specific libvips binaries
(LGPL-3.0-or-later, optional, used by Next.js image optimisation, dynamically linked) and
`caniuse-lite` (CC-BY-4.0 data). Both are compatible with Pulse's license.

### Infrastructure

| Component | Version | License | Notes |
| --- | --- | --- | --- |
| PostgreSQL | 18 (alpine image) | PostgreSQL License | Version 18 images keep data under `/var/lib/postgresql/18/`, so the volume mounts `/var/lib/postgresql` |
| Redis | 8 (alpine image) | RSALv2 / SSPLv1 / AGPLv3 (choice) | Run unmodified as a separate service. **Valkey** (BSD-3-Clause) is a drop-in alternative if the license matters to a deployer |
| Python base image | python:3.12-slim | PSF | — |
| Node base image | node:24-alpine | MIT | — |

## Development and quality tooling

| Tool | Locked | License | Gate |
| --- | --- | --- | --- |
| uv | 0.13.15 | MIT OR Apache-2.0 | Locked, reproducible Python environments |
| Ruff | 0.17.7 | MIT | Lint (pycodestyle, pyflakes, bugbear, bandit, ...) and format |
| Mypy | 2.4.1 | MIT | Strict type checking, with the Pydantic plugin |
| celery-types | 0.26.0 | Apache-2.0 | Type stubs for Celery |
| pytest / pytest-cov | 9.2.0 / 7.1.0 | MIT | Unit and integration tests, branch coverage |
| httpx2 | 2.18.1 | BSD-3-Clause | Starlette test client transport (finding 4) |
| TypeScript | 5.9.3 | Apache-2.0 | Type checking (finding 2) |
| ESLint / eslint-config-next | 9.39.5 / 16.5.1 | MIT | Lint (finding 3) |
| openapi-typescript | 7.13.0 | MIT | Contract type generation ([ADR-0008](../adr/0008-api-contract-openapi-generated-types.md)) |
| @playwright/test | 1.66.0 | Apache-2.0 | End-to-end tests |
| actionlint | 1.7.12 (container) | MIT | Workflow validation (run locally) |
| gitleaks | 8.30.1 (container) | MIT | Secret scanning in CI |

## License compatibility

Pulse is proposed as AGPL-3.0-or-later ([ADR-0004](../adr/0004-licensing-agpl-and-pm4py.md)).
Every license in the installed Python and npm trees is compatible with distribution
under it:

| License family | Examples | Compatible with AGPL-3.0? |
| --- | --- | --- |
| MIT, BSD-2/3, ISC, 0BSD, BlueOak, PSF | most packages | Yes |
| Apache-2.0 | Playwright, TypeScript, celery-types | Yes (with GPLv3-family licenses) |
| MPL-2.0 | pathspec (dev only) | Yes (file-level copyleft; secondary-license clause) |
| LGPL-3.0 | psycopg, sharp's libvips | Yes |
| CC-BY-4.0 (data) | caniuse-lite | Yes, attribution is kept in the package |

If option B of ADR-0004 (a permissive Pulse license, no PM4Py) is chosen instead, nothing
in the current tree blocks it. psycopg and libvips are LGPL and stay compatible when
used unmodified as libraries.

## How this was checked

```sh
# Versions, licenses and supported Pythons from PyPI
curl -s https://pypi.org/pypi/<package>/json

# npm versions, licenses and peer ranges
npm view <package> version license peerDependencies --json

# Full future stack resolves and imports on Python 3.12
uv pip compile requirements.in --python-version 3.12

# Licenses of everything actually installed
uv run --project apps/api python -c "import importlib.metadata as m; ..."
node -e "..."   # reads the license fields of package-lock.json
```
