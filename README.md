# Pulse

**Discover how work actually flows.**

Pulse is an open-source process intelligence platform. It reads event logs exported from
operational systems, such as ITSM, ERP and workflow tools, and reconstructs how work really
moves: discovered process maps, variants, waiting times, conformance against the intended
process, and who hands work to whom.

Every figure Pulse reports is computed deterministically from source events and can be
traced back to them. There are no generative models in the engine and no placeholder
metrics ([ADR-0012](docs/adr/0012-deterministic-traceable-analytics.md)).

> **Status: Phases 00 to 07 are accepted.** Pulse imports CSV, JSON and XES
> event logs with a traceable quality report, discovers directly-follows graphs natively,
> and draws them in an interactive explorer. It now measures time: elapsed time between
> events, case throughput under a declared completion policy, processing and waiting time
> where start events support them, rework, and transitions ranked by where cases waited. It also
> groups cases into variants, compares two periods, and brings similar variants together. It
> checks a dataset against a reference model that a person declares: each case is conforming,
> deviating or undetermined, with the reason, and a deviating case shows its extra and missing steps.
> It counts the recorded steps and cases of each resource and the handovers between resources, with
> two bounds where the log does not fix an order, and evaluates a dataset under a service-level rule
> that a person declares: each case is met, breached, open or undetermined. These counts are no
> measure of productivity or individual performance. A deployment can show codes in place of
> resource names; that is pseudonymisation, not anonymisation.
> Durations, transitions, bottleneck rankings and case spans open onto the cases,
> executions or event pairs they were computed from; some data-quality and lifecycle
> counts on a result page do not drill down yet
> ([technical backlog](docs/engineering/technical-backlog.md), TB-01). See the
> [roadmap](docs/roadmap.md).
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

### Import an event log

Open http://127.0.0.1:3000/import, choose a file, confirm the suggested field mapping and
start. Example files ship with the repository:

| File | Content |
| --- | --- |
| `datasets/synthetic/itsm-tiny/events.csv` | 4 incidents, 24 events, every value documented by hand |
| `datasets/synthetic/{itsm,o2c,onboarding}-small/events.{csv,json,xes}` | 100 cases each: IT Service Management, Order-to-Cash, Employee Onboarding |
| `apps/api/tests/fixtures/negative/malformed.csv` | Broken records, to see a strict import fail with its report |

The same through the API:

```sh
curl -F file=@datasets/synthetic/itsm-tiny/events.csv \
     -F 'options={"dataset_name":"incidents","mapping":{"case_id":"case_id","activity":"activity","timestamp":"timestamp","resource":"resource"}}' \
     http://127.0.0.1:8000/api/v1/ingestions
```

### Discover and explore a process

On a dataset's page, choose **Discover the directly-follows graph**, then **Explore the
graph**. The explorer draws the model; filter it by how often activities and transitions
were observed, select any element to see its counts, and follow a count to the events
behind it. Views over 300 activities or 1,500 transitions are refused with a filter that
fits ([ADR-0025](docs/adr/0025-rendering-budgets-and-degradation.md)).

### Find the variants of a process

On a dataset's page, choose **Find variants**. Pulse lists the different sequences of completed
activities that the cases followed, most frequent first. From there:

- filter by period, or by first or last step;
- compare two periods or filters, and see which variants are new, gone or in both;
- group similar variants: each is at most one, two or three steps away from the most frequent
  one of its group, and the difference is shown step by step.

The counts open onto their cases, and each case onto its events. Where the log does not record the order
of simultaneous events, Pulse says so and calls a variant undetermined instead of new
([ADR-0041](docs/adr/0041-case-filters-and-stored-variant-comparisons.md)).

Stop with `docker compose down`. Add `-v` to also delete the database and upload volumes.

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
    scheduler["scheduler · Celery beat"] --> redis
    migrate["migrate · Alembic (one-shot)"] --> db
```

`migrate` brings the schema to the latest revision and exits; `api`, `worker` and
`scheduler` start only after it succeeds. `scheduler` asks the worker every minute to
recover stuck imports and remove orphaned uploads. Details: [C4 container view](docs/architecture/c4-container.md).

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
| `make lint` | Ruff (lint and format check), import-linter module contracts, ESLint | — |
| `make typecheck` | Mypy `--strict` and `tsc` in every workspace | — |
| `make test-unit` | API unit tests | — |
| `make test` | API unit and integration tests with branch coverage, then the web tests | `make services` |
| `make test-web` | Web component and library tests (Vitest, jsdom), with coverage | — |
| `make contracts-check` | OpenAPI document and TypeScript types match the code | — |
| `make e2e` | Playwright tests across browser, web, API, database and Redis | `make up` |
| `make check` | Lint, types, all API and web tests, contract and notices checks (CI additionally builds the web app, runs e2e and scans history for secrets) | `make services` |

Other useful commands:

```sh
uv run --project apps/api python -m pulse.synthetic --scenario o2c --cases 500 --seed 1 --out datasets/generated/o2c-500
uv run --project apps/api python scripts/benchmark_ingestion.py   # needs make services
npx -w @pulse/e2e playwright test -c playwright.bench.config.ts   # explorer rendering; needs make up
```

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
datasets/synthetic    License-clean example event logs (generated and hand-written)
scripts               Repository scripts (OpenAPI export, ingestion benchmark)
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
- [Ingestion benchmark baseline](docs/benchmarks/phase-01-ingestion.md)
- [Threat model](docs/security/threat-model.md)
- [Accepted exceptions and public-release blockers](docs/engineering/exceptions-and-release-blockers.md)
- [Roadmap](docs/roadmap.md)

## License

[Apache License 2.0](LICENSE). Pulse implements its process mining algorithms natively
rather than depending on an AGPL-licensed framework; see
[ADR-0004](docs/adr/0004-licensing-and-process-mining-engine.md), which also records that
commits published before the relicensing remain available under AGPL-3.0-or-later.
