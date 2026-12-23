# ADR-0021: Discovery execution lifecycle and caching

- Status: Accepted (Phase 02 review, with the corrections of findings F-07 to F-12)
- Date: 2026-12-14
- Amended by: [ADR-0043](0043-one-runner-for-leased-jobs.md) (accepted 2026-12-23), for the
  consequence "Runner duplication": the job pipelines now share one runner in `pulse.leasing`.
  The lease protocol described here is unchanged.

## Context

Discovery reads a whole dataset and can take seconds, so it runs in the background, with
the same guarantees as ingestion
([ADR-0015](0015-ingestion-job-lifecycle.md)): at-least-once delivery, idempotent
processing, fencing and recovery. Identical requests should not compute a model twice.
Datasets can be deleted while their models are computed.

## Decision

**Shared mechanics, separate modules.** The lease protocol moved from ingestion to the
platform module `pulse.leasing`: claims, fencing by (owner, attempt), renewal,
completion, failure and stale-job hand-over, parameterised by table and statuses. Both
modules use it; neither imports the other.

**States.** `pending → running → completed | failed`, with PostgreSQL as the state of
record (`discovery_job`).

**Requests and caching.**

- `POST /datasets/{id}/discoveries` computes the cache key
  ([ADR-0019](0019-process-model-identity.md)) and inserts a pending job. A partial
  unique index (`cache_key` where status ≠ failed) lets only one live job exist per key,
  so concurrent identical requests share it (tested with eight at once).
- The response is **202** for a new or unfinished job, or **200** with the completed job
  whose model already exists (a cache hit). A failed job does not block a new request.
- If the broker is down, the job stays pending and the reconciler hands it over later.
  The reconciler is a Celery beat task, as for ingestion.

**An attempt.**

1. Claim, then check: the dataset still exists, the job's algorithm version is this
   worker's (otherwise `algorithm_version_mismatch`), the fingerprint matches, and the
   event count is within the limit.
2. Read the events in a `REPEATABLE READ` snapshot; order; discover. Then check the
   invariants and that the event count matches the dataset. A failure here ends as
   `invariant_violation` and stores nothing.
3. **Publish in one transaction:**
   - renew the lease (fencing, and a lock on the job row);
   - lock the dataset `FOR KEY SHARE`, so a deletion waits until the transaction ends;
   - insert the model, its activities and its transitions;
   - complete the job with the stage timings.

**Failures** end with stable codes: `too_many_events`, `too_many_activities`,
`too_many_transitions`, `dataset_not_found`, `dataset_changed`,
`algorithm_version_mismatch`, `invariant_violation`, `attempts_exhausted` or
`internal_error`. Transient database errors release the lease, and Celery retries.
`busy` deliveries are acknowledged.

**Dataset deletion** cascades to its jobs and models. Each of the three races is tested:

| Deleted | Result |
| --- | --- |
| Before the attempt | The job went with the dataset; the attempt finds nothing to claim |
| During the analysis | The next renewal fails (the job row is gone); nothing is stored |
| During publication | The deletion waits for the dataset lock, then removes the new model with the dataset |

**Demo mode.** The write guard refuses `POST` like every other write, so the public
demo creates no jobs. It reads models computed beforehand, in local mode against the
same database. That seeding step is part of the demo deployment (phase 10).

## Alternatives considered

- **Synchronous discovery in the request.** Simpler, but a 1M-event dataset would hold
  an HTTP request, a worker thread and a database connection for seconds, with no
  recovery. Rejected.
- **A cache in Redis.** A second store of truth for results. The model table with a
  deterministic ID already is the cache. Rejected.
- **A generic job table for every module.** Fewer tables, but each module's job carries
  different data. The shared code is the protocol, not the table.

## Consequences

- An identical request is answered from the stored model in milliseconds (measured in
  the [benchmark](../benchmarks/phase-02-discovery.md)).
- Delivery is at least once, and processing is idempotent; it is never exactly once.
- Each Celery retry claims the job again, so the effective bound on retries is
  `PULSE_DISCOVERY_MAX_ATTEMPTS`, as for ingestion.
- **Stages against the lease** (review 02, F-11). The lease is renewed between stages,
  never inside the pure engine. Measured stage times against the 300 s lease
  ([benchmark](../benchmarks/phase-02-discovery.md)):

  | Stage | Longest measured (1M events) | Extrapolated at the 2M-event limit | Share of the lease |
  | --- | ---: | ---: | ---: |
  | Retrieval | 441 ms | about 0.9 s | 0.3% |
  | Ordering + algorithm | 621 ms (high cardinality) | about 1.3 s | 0.4% |
  | Serialization | 148 ms | about 0.3 s | 0.1% |
  | Persistence | 1,427 ms (82,000 rows) | bounded by the transition limit, not N | 0.5% |

  A stage that outlasted the lease anyway (a starved host) would let a second worker
  start; the first is refused at publication, so the result stays correct and only the
  work is repeated. A test makes the lease expire inside the algorithm stage and checks
  that the stale attempt publishes nothing and a later attempt completes the job once.
  Lower `PULSE_DISCOVERY_LEASE_SECONDS` only with the stage times above in mind.
- **Runner duplication** (review 02, F-12): the two job runners now share what is
  genuinely identical, in `pulse.leasing`: the `Outcome` values, the transient-error
  set and the worker owner name. The `run()` skeletons stay per module. Their failure
  handling differs (ingestion discards staging data, rejections and the staged file
  under the lease; discovery has nothing to clean up), so a shared runner would need
  callbacks for claim, process, fail and logging: a workflow framework for two callers.
  Not extracted; revisit if a third job type repeats the same shape.
- Discovery and ingestion share the worker pool; the
  [resource budget](../operations/resource-budget.md) covers both.
