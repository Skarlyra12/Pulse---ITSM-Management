# Infrastructure

| Path | Purpose |
| --- | --- |
| [`docker/api.Dockerfile`](docker/api.Dockerfile) | One image for the API, the Celery worker and the migration job |
| [`docker/web.Dockerfile`](docker/web.Dockerfile) | Next.js standalone server |
| [`../compose.yaml`](../compose.yaml) | The local stack; kept at the repository root so `docker compose up` needs no flags |

Both Dockerfiles use the repository root as their build context, because the web app
depends on the `packages/contracts` workspace. The root `.dockerignore` keeps the
context small.

Both images run as non-root users, contain no build toolchain, and install exactly the
locked dependency set (`uv sync --frozen`, `npm ci`).

The container topology is described in the [C4 container view](../docs/architecture/c4-container.md).
