# ADR-0015: Ingestion job lifecycle: state machine, leases, idempotency

- Status: Proposed
- Date: 2026-12-14

## Context

Imports run in Celery workers ([ADR-0006](0006-asynchronous-processing-celery-redis.md)).
Celery acknowledges late, so a job can be delivered twice: after a worker crash, or when
a broker redelivers. Workers can die mid-import. The review required that a failed or
interrupted import never exposes a partial dataset, and that duplicate delivery and
concurrent workers are safe.

## Decision

**State of record in PostgreSQL** (`ingestion_job`), never in Celery:

```
pending ──claim──▶ validating ──▶ processing ──▶ completed
   │                   │               │
   └───────────────────┴───────────────┴──────▶ failed
```

| Mechanism | Rule |
| --- | --- |
| Claim | One conditional `UPDATE … RETURNING`: a job is claimable when `pending`, or `validating`/`processing` with an **expired lease**. Exactly one concurrent claimant wins. A losing delivery reports `busy` if another worker still holds the job, and the Celery task then retries after the lease period (so a premature redelivery cannot strand the job); it reports `skipped` if the job is already finished |
| Lease | The worker sets `lease_owner` and `lease_expires_at` (default 300 s) and renews them while it works: every 10,000 records read, after the quality report, after every load batch, and before publication. State transitions are conditional on still owning the lease, and failure clean-up (discarding staging data, deleting the staged file) runs only if marking the job failed succeeded as owner. A worker that lost the lease touches nothing |
| Idempotency | The dataset ID is derived from the job ID. Every attempt first discards leftover staging data from earlier attempts. Event IDs are deterministic ([ADR-0014](0014-event-storage-ordering-immutability.md)) |
| Validation | `validating`: the whole source is parsed and normalised, and the quality report is computed. A strict-policy rejection, or no valid events, fails the job here, before anything is written |
| Loading | `processing`: events are COPY-loaded into an invisible staging dataset in 50,000-row batches |
| Publication | One transaction: publish the dataset (version assigned under an advisory lock per name), cross-check its database counts against the quality report, mark the job `completed`. Any mismatch or error rolls everything back |
| Failures | Input problems end in `failed` with a stable code (`validation_failed`, `malformed_csv`, `xml_forbidden_construct`, …), the report and every rejection kept. Transient database errors release the lease and are retried by Celery (exponential backoff); each retry is a new attempt, so the effective bound is `PULSE_INGESTION_MAX_ATTEMPTS`. Unexpected errors end in `internal_error` and are logged with the job ID |
| Attempts | Bounded by `PULSE_INGESTION_MAX_ATTEMPTS` (default 3), then `attempts_exhausted` |
| Enqueue | The API commits the job, then enqueues it. If the broker is unreachable, the job is marked `failed` (`enqueue_failed`) instead of waiting forever |
| Integrity | The worker re-computes the staged file's SHA-256 and refuses it (`source_changed`) if it no longer matches the upload |
| Cleanup | Staged uploads are deleted at `completed` or `failed`. Staging data is deleted on failure and on every re-claim |

## Alternatives considered

- **Celery result backend as job state.** It cannot share a transaction with the data it
  describes, and is lost when Redis is flushed.
- **`SELECT … FOR UPDATE SKIP LOCKED` held for the whole import.** It keeps a transaction
  open for minutes and loses all progress information.
- **One transaction for the whole import.** Simpler rollback, but no heartbeat or
  progress, and very long transactions at 1M events.

## Consequences

- Duplicate delivery, crashed workers and concurrent workers are covered by integration
  tests (`tests/integration/test_ingestion_pipeline.py`).
- A crashed worker's job is resumed only after its lease expires (up to 5 minutes by
  default), when the broker redelivers it or a `busy` retry comes back.
- **Not covered yet:** a job whose message is lost entirely (the API process dies between
  committing the job and enqueueing it, or a `busy` task exhausts its retries) stays
  `pending` or in progress, and its staged file stays on the volume. A periodic sweeper
  that re-enqueues stale jobs and removes orphaned files is a known follow-up.
- Retries restart from the beginning; there is no partial resume. That is acceptable at
  the measured throughput (about 17 s per million events).
