# ADR-0010: Structured JSON logging with request correlation

- Status: Proposed
- Date: 2026-12-13

## Context

Pulse runs as several processes (API, worker, migration job) and will run long analysis
jobs. Diagnosing a problem means following one request or job across log lines and
processes. Free-text logs are hard to filter, and library logs (uvicorn, Alembic, Celery)
each use their own formats.

## Decision

- **structlog over the standard `logging` module, with one pipeline for everything.**
  Pulse code and every library that logs through `logging` (uvicorn, Alembic, Celery,
  SQLAlchemy) are rendered by the same formatter.
- **Two formats.** `json` emits one object per line (the default in containers, and
  required in production by settings validation). `console` is human-readable for local
  development.
- **Every line carries `timestamp` (UTC, ISO 8601), `level`, `logger` and `event`**, plus
  context fields.
- **Request correlation:** pure ASGI middleware assigns a `request_id` to each request. It
  accepts the caller's `X-Request-ID` only if the value matches `[A-Za-z0-9._-]{1,128}`,
  which prevents log injection, and otherwise generates one. The ID is bound to the
  logging context, returned in the `X-Request-ID` response header, and included in
  problem documents. The web tier generates an ID for each API call it makes and logs it
  with any failure, so a web-side error can be matched with the API's log lines.
- **One access log line per request** (`http.request`: method, path, status,
  duration_ms) replaces uvicorn's access log. Successful `/health/*` polls log at DEBUG,
  so orchestrator probes do not flood the logs. Failures still log at INFO, and failed
  readiness checks log a WARNING with the exception.
- **No secrets in logs.** Settings are never logged, configuration errors name variables
  without echoing values, and readiness failure details over HTTP are coarse.

Metrics and tracing (OpenTelemetry) are deferred until there are jobs worth measuring.
The `request_id` is the hook they will attach to.

## Alternatives considered

- **Plain `logging` with a JSON formatter.** Workable, but context binding across async
  code is manual.
- **OpenTelemetry from day one.** It needs a collector and a backend in the local stack.
  There is nothing to trace yet.

## Consequences

- Logs can be filtered by `request_id` with `jq` or any log backend.
- Libraries that write straight to stdout, such as PM4Py's banner and tqdm progress bars,
  bypass the pipeline. They must be silenced in workers when PM4Py is introduced.
