# Worker resource budget

How much memory and disk the ingestion worker needs, what bounds it, and what happens when
a bound is hit. The figures come from
[the ingestion baseline](../benchmarks/phase-01-ingestion.md), measured on one developer
laptop. Treat them as a starting point to re-measure on the target host, not as
guarantees.

## Settings

| Setting | Default | Where | Effect |
| --- | --- | --- | --- |
| `PULSE_WORKER_CONCURRENCY` | 2 | `compose.yaml` (worker) | Pool processes, so imports running at once |
| `PULSE_WORKER_MAX_MEMORY_PER_CHILD_KIB` | 1310720 (1.25 GiB) | `compose.yaml` (worker) | A pool process above this is replaced **after** its current task. Concurrency × this value + the main process stays below the container limit |
| `PULSE_WORKER_MEMORY_LIMIT` | 3g | `compose.yaml` (worker) | Container memory limit; the kernel enforces it |
| `PULSE_MAX_RECORDS` | 2,000,000 | API and worker | Largest accepted log; imports above it are refused |
| `PULSE_MAX_UPLOAD_BYTES` | 200 MiB | API | Largest accepted file |
| `PULSE_INGESTION_LEASE_SECONDS` | 300 | worker | How long a silent worker keeps a job |
| `PULSE_INGESTION_MAX_ATTEMPTS` | 3 | worker | Claims before a job ends as `attempts_exhausted` |
| `PULSE_RECONCILE_INTERVAL_SECONDS` | 60 | scheduler | How often stuck jobs and orphaned files are checked |

`--max-memory-per-child` is a guard against slow growth across many tasks. It never stops
a running import: Celery lets the task finish and then replaces the process. The container
limit is the only hard bound.

## Memory per import

Peak resident memory of one import is roughly a fixed base plus about 0.5 KiB per accepted
event. Validated events stay in a Polars frame until loading, so the quality report can be
computed and a strict import refused before anything is written.

| Events | Peak RSS of one import | Two imports at once (sum of peaks) |
| ---: | ---: | ---: |
| 99,144 | 240 MiB | 474 MiB |
| 991,640 | 702 MiB | 1,408 MiB |
| 2,000,000 (record limit) | about 1.2 GiB, extrapolated | about 2.4 GiB, extrapolated |

The two-import column is two separate processes importing the same file into one database
at the same time (`scripts/benchmark_ingestion.py --parallel 2`). Each process's peak
matched the single-import figure, so the budget is additive: concurrency × per-import
peak, plus the Celery main process.

The 2,000,000-event rows are extrapolated from the slope, not measured.

## Sizing rule

```text
container limit  >  concurrency × peak(PULSE_MAX_RECORDS)  +  main process
```

The Celery main process measured 120 MiB resident, idle in the Compose container. At the
defaults that is 2 × 1.2 GiB + 0.12 GiB ≈ 2.5 GiB, inside the 3 GiB limit. If you
raise the concurrency or the record limit, raise the container limit with it, or lower
the other. With a 16 GiB host and PostgreSQL on the same machine, a concurrency of 2 to 4
leaves room for the database's own cache.

Throughput does not scale with concurrency on one machine. Two concurrent 1M-event
imports finished in 34 s, against 17 s for one alone, because both were writing to the same
PostgreSQL. More concurrency shortens the queue for small imports. It does not make one
large import faster.

## Discovery jobs (Phase 02)

Discovery runs in the same worker pool as ingestion, so the sizing rule covers both. One
attempt holds every event of the dataset in memory while it orders and aggregates them
([discovery baseline](../benchmarks/phase-02-discovery.md)):

| Events | Activities, transitions | Peak RSS of one attempt |
| ---: | --- | ---: |
| 99,144 | 8, 12 | 198 MiB |
| 991,640 | 8, 12 | 587 MiB |
| 1,003,536 | 2,000, 80,000 | 573 MiB |
| 2,000,000 (`PULSE_DISCOVERY_MAX_EVENTS`) | | about 1.03 GiB, extrapolated |

That is about 0.48 KiB per event above the 120 MiB base, a little below an import of
the same size. The worst case of two concurrent jobs at the event limit is therefore the
same as for ingestion, and fits the 3 GiB default. The graph's size (activities and
transitions) adds little memory; it adds time, and is capped by
`PULSE_DISCOVERY_MAX_ACTIVITIES` and `PULSE_DISCOVERY_MAX_TRANSITIONS`.

## Analytics jobs (Phase 04)

Analytics runs in the same pool. One attempt holds the events and the observations
derived from them: adjacent pairs, one row per case, and the lifecycle executions
([analytics baseline](../benchmarks/phase-04-analytics.md)). Medians of three runs:

| Log | Events | Peak RSS of one attempt |
| --- | ---: | ---: |
| ITSM | 99,144 | 296 MiB |
| ITSM | 991,640 | 1,003 MiB |
| Order-to-Cash, with lifecycle | 983,314 | 944 MiB |
| High cardinality (2,000 / 80,000) | 1,003,536 | 856 MiB |

That is about 0.9 KiB per event above the 120 MiB base, twice a discovery attempt. At
discovery's limit of 2,000,000 events, one job would peak near 1.9 GiB, and two at once
would exceed the 3 GiB container. `PULSE_ANALYTICS_MAX_EVENTS` therefore defaults to
**1,000,000**: two concurrent jobs at the limit are about 2.1 GiB with the main process. A
larger dataset is refused at request time, with the limit in the message. To analyse
larger logs, raise the limit together with `PULSE_WORKER_MEMORY_LIMIT` (or lower the
concurrency) by the same rule:

```text
container limit  >  concurrency × (0.12 GiB + 0.9 KiB × PULSE_ANALYTICS_MAX_EVENTS)  +  main process
```

## Disk

- Every upload is staged on the `uploads` volume until its job ends, at most
  `PULSE_MAX_UPLOAD_BYTES` per job. Budget for the number of jobs you allow to queue.
- Staged files of completed or failed jobs are deleted when the job ends. Any that
  survive a crash, and abandoned preview files, are removed by the reconciler after
  `PULSE_ORPHAN_UPLOAD_SECONDS` (one hour by default).
- Event storage in PostgreSQL is outside this budget. Each published dataset is
  immutable and kept until deleted.

## When a bound is hit

| What happens | Result |
| --- | --- |
| A log has more than `PULSE_MAX_RECORDS` records | The import fails with `too_many_records` before loading. Nothing is written |
| A pool process exceeds the per-child limit | Its task finishes, then Celery replaces the process. No job is affected |
| The container reaches its memory limit | The kernel kills a process, usually the largest pool process, mid-import |
| A pool process is killed mid-import | `task_reject_on_worker_lost` returns the message to the broker. The redelivery finds the lease still held, reports `busy` and is acknowledged. When the lease expires, the reconciler re-enqueues the job, and the next claim starts over from the staged file as a new attempt. The killed attempt's staging dataset is discarded and never published |
| The whole worker container is killed | Unacknowledged messages come back when the broker restores them. Independently, the reconciler re-enqueues every job whose lease has expired, within one lease period plus one reconcile interval (about 6 minutes at the defaults) |
| An import is killed every time it runs | Each run is a new claim. After `PULSE_INGESTION_MAX_ATTEMPTS` claims the job ends as `attempts_exhausted` instead of looping |

## Recovery after worker termination

Nothing needs to be done by hand. When the worker comes back:

1. Jobs whose message is still in the broker are redelivered and resume as a new
   attempt.
2. Jobs whose message was lost are found by the reconciler. It re-enqueues them when
   they are `pending` beyond `PULSE_RECONCILE_PENDING_SECONDS`, or when their lease has
   expired.
3. A stale worker that wakes up later cannot write. Every write is fenced by the
   job's owner and attempt number, so only the current attempt can renew, fail,
   complete or publish ([ADR-0015](../adr/0015-ingestion-job-lifecycle.md)).

To see what happened, read the worker logs for `ingestion.claimed`, `ingestion.busy`,
`ingestion.lease_lost`, `ingestion.failed` and `ingestion.reconciled`. The reconciliation
runs in the worker; the scheduler only sends it (`Sending due task reconcile-ingestion`).

## Not covered yet

- Polars uses a thread pool sized to the CPU count in every process. With several pool
  processes on one host, `POLARS_MAX_THREADS` may need lowering. This has not been
  measured.

