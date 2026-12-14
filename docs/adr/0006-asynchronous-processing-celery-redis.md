# ADR-0006: Background processing with Celery on Redis

- Status: Accepted (Phase 00 review, 2026-12-14)
- Date: 2026-12-13

## Context

Importing an event log, discovering a model, and computing alignments take seconds to
hours and are CPU-bound. Running them in the API process would block request handling,
because the GIL and the event loop starve. They need retries, crash-safe acknowledgement
and progress reporting, and later, possibly, separate compute.

## Decision

- **Celery 5** workers run background jobs. They are built from the same image as the API
  and started with a different command.
- **Redis 8** is the broker.
- Settings chosen for long, CPU-heavy jobs: `task_acks_late` and
  `task_reject_on_worker_lost` (a crashed worker's job is redelivered, not lost),
  `worker_prefetch_multiplier = 1` (no hoarding of long jobs), JSON serialisation only
  (no pickle, so no deserialisation of arbitrary objects).
- **Job state of record lives in PostgreSQL** (Phase 01: an import-job table owned by Data
  Ingestion), not in a Celery result backend. Results then share transactions with the
  data they describe, and Redis can be flushed without losing history. Phase 00
  therefore configures no result backend.
- The worker uses the shared logging pipeline
  ([ADR-0010](0010-observability-structured-logging.md)). Its health check is Celery's
  broadcast ping, `celery inspect ping`.

Phase 00 defines no tasks. An integration test starts a real worker against Redis and
checks that it answers the ping.

## Alternatives considered

| Option | Why not (now) |
| --- | --- |
| RQ | Simpler, but weaker acknowledgement semantics and no built-in routing or rate limits |
| Dramatiq | Good design; smaller ecosystem; LGPL |
| arq | Async-first, but analytics work is CPU-bound, so async brings little |
| Procrastinate (PostgreSQL-backed) | Attractive: one less service, transactional enqueue. Strongest alternative; worth revisiting if Redis becomes the only reason to run Redis |
| Temporal | Durable workflows are overkill for single-step jobs at this scale |

## Consequences

- One more service to run (Redis). The readiness check includes it.
- Enqueueing a job and committing database state are not atomic. Phase 01 must enqueue
  after commit, and make tasks idempotent.
- Redis 8 is distributed under RSALv2, SSPLv1 or AGPLv3. Pulse runs it unmodified as a
  separate service; Valkey (BSD-3) is a drop-in alternative.
