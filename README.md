# Pulse

**Discover how work actually flows.**

Pulse is an open-source process intelligence platform. It reads event logs exported from
operational systems, such as ITSM, ERP and workflow tools, and reconstructs how work really
moves: discovered process maps, variants, waiting times, conformance against the intended
process, and who hands work to whom.

Every figure Pulse reports is computed deterministically from source events and can be
traced back to them. There are no generative models in the engine and no placeholder
metrics ([ADR-0012](docs/adr/0012-deterministic-traceable-analytics.md)).

> **Status: Phase 00 (foundation).** This phase delivers the architecture, local stack,
> CI and platform code: settings, logging, errors, database, health, worker and web shell.
> Event log import arrives in Phase 01. See the [roadmap](docs/roadmap.md).
>
> Pulse has **no accounts, by design**. Run it on your own machine; every port binds to
> `127.0.0.1`. The planned public demo will be read-only, on synthetic data
> ([ADR-0013](docs/adr/0013-public-demo-without-accounts.md)).

## Quick start

Requirements: **Docker** with a recent Compose v2 or later (Docker Desktop, or Docker Engine
with the Compose plugin). Tested with Docker 29.3 and Compose 5.1 locally, and with the
versions on GitHub's `ubuntu-24.04` runners in CI.

```sh
git clone https://github.com/Skarlyra12/Pulse---ITSM-Management.git pulse
cd pulse
docker compose up --build --wait
```

The command returns once every service is healthy (about a minute on the first build).
Then open:

| URL | What |
| --- | --- |
| http://127.0.0.1:3000 | Web app: system status, rendered from the API's readiness report |
| http://127.0.0.1:8000/docs | Interactive API documentation (OpenAPI) |
| http://127.0.0.1:8000/health/live | Liveness |
| http://127.0.0.1:8000/health/ready | Readiness: database, schema revision, Redis |

Stop with `docker compose down`. Add `-v` to also delete the database volume.

No `.env` file is needed for Docker Compose. Its defaults are local-development values;
see [`.env.example`](.env.example) to override them.

## What runs

```mermaid
flowchart LR
    browser["Browser"] --> web["web · Next.js :3000"]
    web -- "server-side" --> api["api · FastAPI :8000"]
    api --> db[("postgres · PostgreSQL 18")]
    api --> redis[("redis · Redis 8")]
    worker["worker · Celery"] --> redis
    worker --> db
    migrate["migrate · Alembic (one-shot)"] --> db
```

`migrate` brings the schema to the latest revision and exits; `api` and `worker` start
only after it succeeds. Details: [C4 container view](docs/architecture/c4-container.md).

## Development

Running tools on the host additionally needs [uv](https://docs.astral.sh/uv/) and
**Node 24** (see `.nvmrc`). `make help` lists every command. Gate targets run the same
commands as the matching CI steps. The run targets (`migrate`, `api-dev`, `web-dev`)
export the root `.env`; tests never read it.

```sh
make setup          # uv sync, npm ci, Playwright's Chromium
make services       # only PostgreSQL and Redis, for host-side work
cp .env.example .env
make migrate
make api-dev        # API with reload on :8000
make web-dev        # web with hot reload on :3000
```

### Quality gates

| Command | Runs | Needs |
| --- | --- | --- |
| `make lint` | Ruff (lint and format check) and ESLint | — |
| `make typecheck` | Mypy `--strict` and `tsc` in every workspace | — |
| `make test-unit` | API unit tests | — |
| `make test` | API unit and integration tests, with branch coverage | `make services` |
| `make contracts-check` | OpenAPI document and TypeScript types match the code | — |
| `make e2e` | Playwright tests across browser, web, API, database and Redis | `make up` |
| `make check` | Lint, types, all API tests, contract check (CI additionally builds the web app, runs e2e and scans history for secrets) | `make services` |

Integration tests create and drop a throwaway database per test. They read
`PULSE_TEST_DATABASE_URL` and `PULSE_TEST_REDIS_URL`, which default to the Compose
services.

### Changing the API

1. Change routes or response models in `apps/api/src/pulse/`.
2. `make contracts` regenerates `packages/contracts/openapi.json` and the TypeScript
   types. CI fails if you forget.
3. If you changed tables: `make migration name="describe the change"`, then review the
   generated file. The integration tests, which run in CI, apply every migration to a
   fresh database, run `alembic check` (which fails on models without a migration) and
   round-trip downgrade and upgrade.

## Repository layout

```
apps/api              Python package `pulse`: API, worker, migrations, tests (uv)
apps/web              Next.js web app (npm workspace)
packages/contracts    Generated OpenAPI document and TypeScript types
tests/e2e             Playwright end-to-end tests
infrastructure        Dockerfiles (build context: repository root)
compose.yaml          Local stack
datasets/synthetic    Generated, license-clean event logs (from Phase 02)
scripts               Repository scripts (OpenAPI export)
docs                  Architecture, decision records, threat model, roadmap
```

## Documentation

- [Architecture overview](docs/architecture/README.md): principles and code map
- [C4 context](docs/architecture/c4-context.md) and [C4 containers](docs/architecture/c4-container.md)
- [Domain modules](docs/architecture/domain-modules.md): the nine domains and their boundaries
- [Architecture decision records](docs/adr/README.md)
- [Dependency evaluation](docs/architecture/dependency-evaluation.md): versions, licenses, compatibility
- [Glossary](docs/architecture/glossary.md): process mining terms and metric definitions
- [Synthetic dataset strategy](docs/architecture/synthetic-dataset-strategy.md)
- [Threat model](docs/security/threat-model.md)
- [Accepted exceptions and public-release blockers](docs/engineering/exceptions-and-release-blockers.md)
- [Roadmap](docs/roadmap.md)

## License

[Apache License 2.0](LICENSE). Pulse implements its process mining algorithms natively
rather than depending on an AGPL-licensed framework; see
[ADR-0004](docs/adr/0004-licensing-and-process-mining-engine.md), which also records that
commits published before the relicensing remain available under AGPL-3.0-or-later.
