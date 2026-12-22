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

## Variants jobs (Phase 05)

Grouping, comparison and clustering run in the same worker pool as the jobs above. The
figures are medians of three runs for time and the highest for memory and storage, on one
developer machine, one job at a time, the application stopped
([variant benchmarks](../benchmarks/phase-05-variants.md)). One million events is the most
that was measured (the high-cardinality log has 1,003,536).

### Time and memory per job

| Job | Log | Time | Peak RSS of one attempt |
| --- | --- | ---: | ---: |
| Grouping | ITSM, order-to-cash, high cardinality, dates only | 2.0 to 3.0 s | up to 652 MiB |
| Grouping | Names and case IDs of 64 characters | 3.1 s | 727 MiB |
| Comparison of two halves | ITSM, dates only | 0.5 and 1.4 s | up to 386 MiB |
| Comparison of two halves | High cardinality | 4.7 s | 484 MiB |
| Comparison, step limit used up | 5,000,000 compared steps | 0.9 and 1.3 s | up to 336 MiB |
| Clustering | 1,000 variants of 200 steps | 0.8 to 2.6 s | up to 281 MiB |

A single grouping of the high-cardinality log before its comparison took 5.3 s, twice the
series of three; the cause was not examined.

Pages are computed or read on request: a filtered ranking page took up to 80 ms, a
difference of two variants of 200 steps up to 8 ms, and a stored list up to 21 ms.

### Storage per result

With indexes. Results are stored in PostgreSQL and kept until their dataset is deleted. A
grouping is one per dataset and algorithm version; each distinct pair of filters adds a
comparison, and each new set of clustering budgets a clustering.

| Result | Measured | Budget |
| --- | ---: | ---: |
| Grouping | 31 to 43 MB; 83 MB with long names | 60 MB (none for long names) |
| Comparison, 33 to 15,000 variants | 0.1 to 3.2 MB | 20 MB |
| Comparison, 98,039 variants | **17.65 MB** | 20 MB |
| Clustering | up to 0.49 MB | 1 MB |

**The comparison of a high-cardinality log is close to its budget**, at 88% of it. It grows
with the variants that have a selected case, and every new pair of filters stores another.
A variant took about 180 bytes here, but 217 on the dates-only log and 245 on the step limit
log. So 20 MB is reached somewhere between 80,000 and 111,000 variants; this is arithmetic,
not a measurement.

### Limits and settings

| Setting | Default | Effect |
| --- | --- | --- |
| `PULSE_VARIANTS_MAX_EVENTS` | 1,000,000 | A larger dataset is refused at request time |
| `PULSE_VARIANTS_COMPARISON_MAX_STEPS` | 5,000,000 | Variants that still need a check are `not_checked`, and the comparison says so. Part of a comparison's identity |
| `PULSE_VARIANTS_CLUSTER_MAX_VARIANTS` | 1,000 (at most 10,000) | Above it, rare variants are left out, and listed. Part of a clustering's identity |
| `PULSE_VARIANTS_CLUSTER_MAX_STEPS` | 200 (at most 1,000) | Longer variants are left out as `too_long`; also bounds a difference. Part of a clustering's identity |
| `PULSE_VARIANTS_LEASE_SECONDS` | 600 | How long a silent worker keeps a job |
| `PULSE_VARIANTS_MAX_ATTEMPTS` | 3 | Claims before a job fails |

### When a log is larger

- **More events:** raise `PULSE_VARIANTS_MAX_EVENTS` together with
  `PULSE_WORKER_MEMORY_LIMIT` (or lower the concurrency). At one million events a grouping
  stays within 0.62 KiB per event above the 120 MiB base:

  ```text
  container limit  >  concurrency × (0.12 GiB + 0.62 KiB × PULSE_VARIANTS_MAX_EVENTS)  +  main process
  ```

  At the defaults this is about 1.5 GiB for two groupings at once, by addition and not
  measured. Beyond one million events the figure per event is an extrapolation, and time
  and storage are unknown.
- **More variants not checked in a comparison:** a higher
  `PULSE_VARIANTS_COMPARISON_MAX_STEPS` checks more. A step took 0.09 to 0.26 µs here.
- **More variants or longer ones in a clustering:** the number of distances grows with the
  square of the variants (499,500 at 1,000), and a longer difference is computed on any
  visitor's request. Nothing above the two defaults was measured.

### Not measured

Jobs running at once, the attempt inside a Celery worker, other hardware, logs of more than
one million events, and PostgreSQL's memory, disk and WAL use.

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

