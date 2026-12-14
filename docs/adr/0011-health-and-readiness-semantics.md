# ADR-0011: Liveness and readiness semantics

- Status: Accepted with a restriction (Phase 00 review, 2026-12-14); see Consequences
- Date: 2026-12-13

## Context

Orchestrators (Docker Compose today, possibly Kubernetes later) need to know two
different things. Should this process be restarted? Should it receive traffic? Treating
both as one question causes restart loops when a dependency is down.

## Decision

- **`GET /health/live`** returns `200 {"status": "alive", "version": ...}` whenever the
  process can serve HTTP. It touches **no dependency**, so a database outage never
  restarts healthy API containers.
- **`GET /health/ready`** runs the checks below concurrently, each bounded by
  `PULSE_READINESS_TIMEOUT_SECONDS` (default 2 s). It returns `200` with
  `status: "ready"` if all pass, otherwise `503` with `status: "not_ready"`, using the
  same body shape:

  | Check | Passes when |
  | --- | --- |
  | `database` | PostgreSQL accepts a connection and answers `SELECT 1` |
  | `migrations` | The revision in `alembic_version` equals the head revision shipped in the image, exactly. Behind (migration not run) and ahead (an older build against a newer schema) both fail |
  | `redis` | Redis answers `PING` |

- Each check reports `name`, `status` (`pass` or `fail`), `duration_ms`, and a **coarse
  `detail`** (`unavailable`, `timed out after 2s`, or the schema revision mismatch). The
  underlying exception goes only to the server log, because driver messages contain
  hostnames and user names.
- The `migrations` check reads `alembic_version` directly instead of through Alembic's
  `MigrationContext`, which logs two INFO lines per call.
- The web app renders the readiness report as its system status view.

## Alternatives considered

- **One `/health` endpoint.** It conflates restart and routing decisions; see Context.
- **Exposing exception messages in `detail`.** Easier debugging, but it leaks
  infrastructure details to anyone who can reach the endpoint.
- **Including the worker in API readiness.** The API can still accept work while workers
  restart, because jobs queue in Redis. Worker health is reported by the worker's own
  check.

## Consequences

- A deploy whose migration did not run reports `not_ready` rather than failing at
  request time.
- **Restriction from the Phase 00 review:** exact schema-revision readiness is accepted for
  the current deployment model, which has no rolling deployments. It must be revisited,
  through a new ADR, before Pulse uses rolling deployments.
- The exact-match rule means a rolling deploy takes old replicas out of rotation as
  soon as the new migration lands. That is safe, but it costs capacity during the roll.
  When Pulse gets its public deployment (phase 10), the rule may be relaxed to "the
  schema is at or ahead of this build, within migrations marked backward-compatible".
  That change needs its own ADR, because it requires expand/contract migration
  discipline.
- Readiness is cheap (three trivial round trips) and safe to poll every few seconds.
