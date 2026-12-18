# C4 level 2: containers

The processes that make up Pulse, as defined in [`compose.yaml`](../../compose.yaml).

```mermaid
flowchart TB
    user["<b>User</b><br/>[Person, browser]"]
    client["<b>API client</b><br/>[Script / notebook]"]

    subgraph pulse["Pulse (docker compose project 'pulse')"]
        web["<b>Web</b><br/>[Next.js 16, Node 24]<br/>Server-renders the UI; calls the API<br/>server-side; never exposes its URL.<br/>Serves the explorer, whose graph layout<br/>runs in the browser, in a Web Worker<br/>:3000"]
        api["<b>API</b><br/>[FastAPI on uvicorn, Python 3.12]<br/>HTTP API, OpenAPI docs,<br/>health and readiness<br/>:8000"]
        worker["<b>Worker</b><br/>[Celery 5, same image as API]<br/>Ingestion, discovery and<br/>analytics jobs; reconciliation"]
        scheduler["<b>Scheduler</b><br/>[Celery beat, same image as API]<br/>Sends the reconciliation tasks<br/>every minute"]
        uploads[("<b>Uploads</b><br/>[Docker volume]<br/>Staged files, deleted<br/>when a job ends")]
        migrate["<b>Migrate</b><br/>[Alembic, same image as API]<br/>One-shot: upgrade schema to head,<br/>then exit"]
        db[("<b>Database</b><br/>[PostgreSQL 18]<br/>System of record: workspaces,<br/>event logs, results, job state")]
        redis[("<b>Broker</b><br/>[Redis 8]<br/>Celery job queue")]
    end

    user -- "HTTPS (HTTP locally)" --> web
    client -- "JSON / OpenAPI" --> api
    web -- "server components; /api/v1 proxy<br/>for the browser [HTTP, internal]" --> api
    api -- "stage upload" --> uploads
    worker -- "read upload" --> uploads
    api -- "SQL [psycopg 3, async]" --> db
    api -- "PING; enqueue jobs [RESP]" --> redis
    worker -- "consume jobs [RESP]" --> redis
    scheduler -- "enqueue reconciliation [RESP]" --> redis
    worker -- "SQL [psycopg 3, sync]" --> db
    migrate -- "DDL [psycopg 3]" --> db

    classDef person fill:#1b1a17,color:#f4f2ec,stroke:#1b1a17
    classDef container fill:#f4f2ec,color:#1b1a17,stroke:#1b1a17,stroke-width:2px
    classDef store fill:#ffffff,color:#1b1a17,stroke:#1b1a17
    class user,client person
    class web,api,worker,scheduler,migrate container
    class db,redis,uploads store
```

## Start order and health

| Container | Starts after | Healthy when |
| --- | --- | --- |
| postgres | — | `pg_isready` |
| redis | — | `redis-cli ping` |
| migrate | postgres healthy | exits 0 (`service_completed_successfully`) |
| api | migrate completed, redis healthy | `GET /health/live` returns 200 |
| worker | migrate completed, redis healthy | `celery inspect ping` replies |
| scheduler | migrate completed, redis healthy | running (Celery beat has no health probe). Run exactly one per deployment ([ADR-0015](../adr/0015-ingestion-job-lifecycle.md)) |
| web | api healthy | `GET /` returns 200, which it also does while the API is degraded: the page then renders the outage |

`docker compose up --build --wait` returns only when every row is satisfied.
`GET /health/ready` on the API additionally checks PostgreSQL, the schema revision and
Redis on every call ([ADR-0011](../adr/0011-health-and-readiness-semantics.md)).

## Images

| Image | Built from | Runs as | Contents |
| --- | --- | --- | --- |
| `pulse-api` | [`api.Dockerfile`](../../infrastructure/docker/api.Dockerfile) | uid 10001 `pulse` | python:3.12-slim + locked virtualenv; no build tools, no source tree |
| `pulse-web` | [`web.Dockerfile`](../../infrastructure/docker/web.Dockerfile) | `node` | node:24-alpine + Next.js standalone output, with the package license files restored and without sharp |

Both images carry `LICENSE` and `THIRD_PARTY_NOTICES.md`
([license compliance](../engineering/license-compliance.md)).

The API, worker, scheduler and migrate containers share the `pulse-api` image and differ
only in their command, so all four always run the same code and the same migrations.
Worker memory and concurrency are budgeted in
[the worker resource budget](../operations/resource-budget.md).

## Network exposure

All published ports bind to `127.0.0.1`. PostgreSQL and Redis are published only for
running tests and the API on the host; the containers reach them over the Compose
network by service name.
