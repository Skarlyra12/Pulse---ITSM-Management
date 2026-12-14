# ADR-0015: Ingestion job lifecycle: state machine, leases, idempotency

- Status: Accepted (Phase 01 review, with the recovery and worker-ownership corrections
  recorded below)
- Date: 2026-12-14

## Context

Imports run in Celery workers ([ADR-0006](0006-asynchronous-processing-celery-redis.md)).
Celery acknowledges late, so a job can be delivered twice: after a worker crash, or when
a broker redelivers. Workers can die mid-import. The review required that a failed or
interrupted import never exposes a partial dataset, and that duplicate delivery and
concurrent workers are safe. The Phase 01 review added two requirements. A job must never
be stranded, whatever message is lost. A worker that has lost ownership must not be able
to write anything.

## Decision

**State of record in PostgreSQL** (`ingestion_job`), never in Celery:

```
pending ──claim──▶ validating ──▶ processing ──▶ completed
   │                   │               │
   └───────────────────┴───────────────┴──────▶ failed
```

| Mechanism | Rule |
| --- | --- |
| Claim | One conditional `UPDATE … RETURNING`: a job is claimable when `pending`, or `validating`/`processing` with an **expired lease**. Exactly one concurrent claimant wins. A losing delivery reports `busy` if another attempt still holds a live lease, `skipped` if the job is finished, and is acknowledged either way: if the holder dies, its lease expires and the reconciler hands the job over |
| Lease | Each claim increments `attempts` and records `lease_owner` and `lease_expires_at` (default 300 s). The pair (owner, attempt) is the fencing token: a redelivery under the same owner name is a new attempt and cannot act for an old one. The worker renews the lease every 10,000 records read, after the quality report, before every load batch and before publication |
| Fencing | **Every transaction that writes job or staging data starts with the renewal**, conditional on (owner, attempt) and on the job still being in progress. It fails unless this attempt owns the job, and it locks the job row, so a newer attempt cannot claim the job until the transaction ends. A stale worker therefore cannot discard or load staging data, publish, complete, fail or replace rejections. Failure clean-up (staging data, the staged file) runs only after marking the job failed succeeded as owner |
| Idempotency | The dataset ID is derived from the job ID. Every attempt first discards leftover staging data from earlier attempts. Event IDs are deterministic ([ADR-0014](0014-event-storage-ordering-immutability.md)) |
| Validation | `validating`: the whole source is parsed and normalised, and the quality report is computed. A strict-policy rejection, or no valid events, fails the job here, before anything is written |
| Loading | `processing`: events are COPY-loaded into an invisible staging dataset in 50,000-row batches |
| Publication | One transaction: renew (fencing), publish the dataset with the next version of its name from `dataset_lineage` ([ADR-0014](0014-event-storage-ordering-immutability.md)), cross-check its database counts against the quality report, mark the job `completed`. Any mismatch or error rolls everything back |
| Failures | Input problems end in `failed` with a stable code (`validation_failed`, `malformed_csv`, `xml_forbidden_construct`, …), the report and every rejection kept. Transient database errors release the lease and are retried by Celery (exponential backoff); each retry is a new attempt, so the effective bound is `PULSE_INGESTION_MAX_ATTEMPTS`. Unexpected errors end in `internal_error` and are logged with the job ID |
| Attempts | Bounded by `PULSE_INGESTION_MAX_ATTEMPTS` (default 3), then `attempts_exhausted` |
| Enqueue | The API commits the job, then enqueues it. If the broker is unreachable, the job stays `pending` and the API still answers 202 (documented on the endpoint): the reconciler hands it over once the broker is back |
| Reconciliation | A Celery beat task (`pulse.ingestion.reconcile`, every `PULSE_RECONCILE_INTERVAL_SECONDS`, default 60, expiring after one interval) re-enqueues jobs `pending` for longer than `PULSE_RECONCILE_PENDING_SECONDS` (default 300) since their last hand-over, and in-progress jobs whose lease has expired: at once, then again after each grace period if that message was lost too. It records the hand-overs (`enqueued_at`) and commits before sending, in batches of 100 under `FOR UPDATE SKIP LOCKED`; a message that fails to send is retried after the grace period, and the rest of the run goes on |
| Integrity | The worker re-computes the staged file's SHA-256 and refuses it (`source_changed`) if it no longer matches the upload |
| Cleanup | Staged uploads are deleted at `completed` or `failed`. Staging data is deleted on failure and on every re-claim. The reconciler removes `*.upload` files older than `PULSE_ORPHAN_UPLOAD_SECONDS` (default 3600) that belong to no job or to a finished one, and abandoned previews. It never removes the file of a job still in progress |

### Recovery: database reconciliation, not a transactional outbox

The failure window lies between committing a job and handing its message to the broker.
A crash or broker outage there leaves a job with no message. Two designs close it:

| | Transactional outbox | Database reconciliation (chosen) |
| --- | --- | --- |
| How | The API writes the job and an outbox row in one transaction; a relay process publishes outbox rows to the broker and marks them sent | The job row is already the record. A periodic task re-enqueues jobs that have waited too long, or whose lease expired |
| New parts | An outbox table and a relay process, with its own leasing, retries and monitoring | One scheduled task (Celery beat, already part of Celery) |
| Covers a lost enqueue | Yes | Yes, after the grace period |
| Covers a message lost later (broker flush, crashed worker without redelivery) | No: the outbox only guarantees the first publish. A sweeper would still be needed | Yes, the same query finds them |
| Latency of recovery | Seconds | Up to the grace period plus one interval (about 6 minutes at the defaults) |

Reconciliation covers every loss with one mechanism. An outbox covers only the first and
needs a sweeper anyway. Duplicate messages are harmless, because claims are conditional:
a re-enqueued job that is already running ends `busy` or `skipped`. The cost is recovery
latency, acceptable for imports that take seconds to minutes. Delivery is **at least
once**. Processing is idempotent, never exactly once.

## Alternatives considered

- **Celery result backend as job state.** It cannot share a transaction with the data it
  describes, and is lost when Redis is flushed.
- **`SELECT … FOR UPDATE SKIP LOCKED` held for the whole import.** It keeps a transaction
  open for minutes and loses all progress information.
- **One transaction for the whole import.** Simpler rollback, but no heartbeat or
  progress, and very long transactions at 1M events.

## Consequences

- Duplicate delivery, crashed workers, concurrent workers, stale attempts, lost messages
  and orphaned files are covered by integration tests
  (`tests/integration/test_ingestion_pipeline.py`, `tests/integration/test_reliability.py`),
  and so is the Celery task itself: success, `busy`, transient failures, retry exhaustion
  and duplicate delivery.
- A crashed worker's job is resumed after its lease expires (up to 5 minutes by default,
  plus one reconcile interval).
- The reconciler cannot tell a lost message from one waiting behind long imports. When
  the queue is backed up for longer than the grace period, a waiting job receives one
  duplicate message per grace period. Each costs a single claim attempt (`busy` or
  `skipped`), because `busy` is acknowledged rather than retried.
- The scheduler is one more process to run (`scheduler` in Compose). Only one may run per
  deployment, because Celery beat has no leader election. Running two would not corrupt
  anything, since claims are conditional, but would double the messages.
- Retries restart from the beginning; there is no partial resume. That is acceptable at
  the measured throughput (about 17 s per million events).
- Memory and recovery under resource exhaustion are budgeted in
  [the worker resource budget](../operations/resource-budget.md).
