# Dependency evaluation

Versions and licenses were checked against PyPI and the npm registry on **2026-12-13**.
Pinned versions come from `apps/api/uv.lock` (64 Python packages) and
`package-lock.json` (438 npm packages). Re-run the commands under
[How this was checked](#how-this-was-checked) before relying on these numbers later.

## Summary of findings

| # | Finding | Effect on the stack |
| --- | --- | --- |
| 1 | **PM4Py 2.7.23.16 is AGPL-3.0-or-later** | Decided at the Phase 00 review: Pulse is Apache-2.0 with a native engine; PM4Py is never a runtime dependency, only an optional external reference ([ADR-0004](../adr/0004-licensing-and-process-mining-engine.md)) |
| 2 | **TypeScript 7.0.2 is the latest release, but `eslint-config-next` 16.5.1 requires `>=4.8.4 <6.1.0` and `openapi-typescript` 7.13.0 requires `^5.x`** | Pinned to TypeScript **5.9.3**; Dependabot ignores major updates |
| 3 | **ESLint 10 is the latest release, but `eslint-plugin-react`, `-import` and `-jsx-a11y` (pulled in by `eslint-config-next`) declare peer support only up to ESLint 9** | Pinned to ESLint **9.39.5**; Dependabot ignores major updates |
| 4 | **Starlette 1.10 deprecates `httpx` in its test client in favour of `httpx2`**, caught by the test suite's `filterwarnings = error` | Tests use `httpx2` 2.18.1 (BSD-3-Clause, maintained by the Pydantic organisation) |
| 5 | **NetworkX 3.7 excludes Python 3.14.1 (`!=3.14.1, >=3.12`)** | Python **3.12** is the baseline in images and CI; 3.13 is also compatible |
| 6 | **PM4Py depends on pandas; Pulse's data layer is Polars** | Moot for the runtime (native engine); an external reference harness converts at its own boundary |
| 7 | **PM4Py prints a license banner and tqdm progress bars to stdout** | Relevant only to an external reference harness, which never runs inside Pulse's workers |
| 8 | **SQLAlchemy 2.1 no longer installs `greenlet` by default** | Depends on `sqlalchemy[asyncio]` for the async engine |

### Evidence for the future analytics stack (finding 1, 5, 6)

Polars and NetworkX are not dependencies yet; they arrive with the phases that use them.
PM4Py will never be one ([ADR-0004](../adr/0004-licensing-and-process-mining-engine.md)); it was
included in this check because, at the time, it was planned as one. To confirm they will fit, the full future set (the Phase 00 dependencies plus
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
| PM4Py | 2.7.23.16 | **AGPL-3.0-or-later** | Not a dependency; optional external reference only | Findings 1, 6, 7 |
| Polars | 2.2.0 | MIT | Event Log Management | Columnar, lazy, multi-threaded; event data layer |
| NetworkX | 3.7 | BSD-3-Clause | Not a dependency: Organizational Intelligence (Phase 07) does not use it | Planned in Phase 00 for handover and social networks; finding 5. See [NetworkX and Organizational Intelligence](#networkx-and-organizational-intelligence-phase-07) |
| @xyflow/react (React Flow) | 13.1.0 | MIT | Process Discovery (UI) | Peer `react >= 18`, compatible with React 19.3 |

### Web (Node 24)

| Package | Locked | License | Role |
| --- | --- | --- | --- |
| next | 16.5.1 | MIT | Framework, server rendering, standalone output |
| react / react-dom | 19.3.1 | MIT | UI |

The production npm tree also contains `sharp`'s platform-specific libvips binaries
(LGPL-3.0-or-later, used by Next.js image optimisation) and `caniuse-lite` (CC-BY-4.0
data, used at build time). Neither is in the web image: Pulse turns image optimisation
off and the image build removes sharp
([license compliance](../engineering/license-compliance.md)).

### Infrastructure

| Component | Version | License | Notes |
| --- | --- | --- | --- |
| PostgreSQL | 18 (alpine image) | PostgreSQL License | Version 18 images keep data under `/var/lib/postgresql/18/`, so the volume mounts `/var/lib/postgresql` |
| Redis | 8 (alpine image) | RSALv2 / SSPLv1 / AGPLv3 (choice) | Run unmodified as a separate service. **Valkey** (BSD-3-Clause) is a drop-in alternative if the license matters to a deployer |
| Python base image | python:3.12-slim | PSF | — |
| Node base image | node:24-alpine | MIT | — |

### Added in Phase 01

| Package | Locked | License | Role | Scope |
| --- | --- | --- | --- | --- |
| Polars | 2.2.0 | MIT | Quality report and event frames | Runtime |
| defusedxml | 0.7.1 | PSF-2.0 | XES parsing with DTDs, entities and external references forbidden | Runtime |
| python-multipart | 0.0.34 | Apache-2.0 | Multipart uploads in FastAPI | Runtime |
| import-linter | 2.17 | BSD-2-Clause | Module boundary contracts ([ADR-0002](../adr/0002-modular-monolith.md)) | Development |
| hypothesis | 6.173.3 | MPL-2.0 | Property-based tests | Development, never shipped |
| jsonschema (+ types) | 4.26.0 | MIT | Contract tests against the OpenAPI document | Development |
| types-defusedxml | 0.7.0 | Apache-2.0 | Type stubs | Development |

NetworkX stays planned (Organizational Intelligence and graph algorithms). That was the
state at Phase 01; Phase 07 decided otherwise, below.

### NetworkX and Organizational Intelligence (Phase 07)

**NetworkX is not used by Organizational Intelligence, and Phase 07 adds no dependency**
([ADR-0050](../adr/0050-organisation-and-sla-results-are-two-stored-computations.md), proposed
until the owner accepts the phase). The handover network and the working-together network are
counts per pair of resources, which Polars groups in the module's pure engine
(`pulse.modules.organization.engine`); a graph library would store what two group-by
operations already give. The measures that NetworkX would serve (centrality, communities,
similarity of profiles) are outside the phase
([ADR-0047](../adr/0047-organisational-measures-over-steps-and-recorded-places.md), "Alternatives
considered"). NetworkX is in neither lockfile, and the engine imports Polars and the standard
library only.

The text of [ADR-0012](../adr/0012-deterministic-traceable-analytics.md), rule 3, still names
NetworkX among the library versions that a result records. An accepted record is not edited;
ADR-0050 says that the library is not used, and a stored result of the module records the
versions of Pulse, Python and Polars. Finding 5 above keeps its effect: Python 3.12 is the
baseline whether or not NetworkX is ever added. Adding it later, for any module, is a new
dependency and needs its own decision.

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

Pulse is licensed under **Apache-2.0** ([ADR-0004](../adr/0004-licensing-and-process-mining-engine.md)).
Every license in the installed Python and npm trees (direct and transitive, audited
2026-12-14) is compatible with distributing Pulse under it. Compatible does not mean
free of obligations: what redistributing the images requires is in
[license compliance](../engineering/license-compliance.md).

| License family | Examples | Compatible with distributing Pulse as Apache-2.0? |
| --- | --- | --- |
| MIT, BSD-2/3, ISC, 0BSD, BlueOak, PSF, Python-2.0 | most packages | Yes |
| Apache-2.0 | Playwright, TypeScript, celery-types | Yes |
| MPL-2.0 | pathspec (Python, dev only), axe-core (npm, dev only) | Yes; file-level copyleft, not shipped in images |
| LGPL-3.0 | psycopg (runtime, API image); sharp's libvips (npm production tree, not in the web image) | Yes. psycopg is used unmodified and stays replaceable; publishing the image still requires the license texts and a source offer |
| CC-BY-4.0 (data) | caniuse-lite (build time) | Yes, with attribution (`THIRD_PARTY_NOTICES.md`) |

Redis 8 (RSALv2 / SSPLv1 / AGPLv3) runs as a separate, unmodified service from its
official image and is not distributed by Pulse.

## How this was checked

```sh
# Versions, licenses and supported Pythons from PyPI
curl -s https://pypi.org/pypi/<package>/json

# npm versions, licenses and peer ranges
npm view <package> version license peerDependencies --json

# Full future stack resolves and imports on Python 3.12
uv pip compile requirements.in --python-version 3.12

# Licenses of the runtime trees, written to THIRD_PARTY_NOTICES.md
make notices
```
