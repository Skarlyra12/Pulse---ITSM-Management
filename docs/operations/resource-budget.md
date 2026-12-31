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

## Conformance jobs (Phase 06)

A conformance check runs in the same worker pool as the jobs above. The import of a reference
model does not: the API reads the document itself. The figures are medians of three runs for
time and the highest of the runs for memory and storage, measured on 2026-12-28 in a container
on one developer machine (10 logical CPUs, 7.7 GiB, no container memory limit), one attempt at
a time, each in a process of its own
([conformance benchmark](../benchmarks/phase-06-conformance.md), commit `9251a82`). One million
events is the event limit and the most that was measured.

No section of that run failed to execute. Three of its targets were missed. The owner accepted
them on 2026-12-28 as exceptions, with the targets unchanged
([EX-2](../engineering/exceptions-and-release-blockers.md)); they are marked as missed below.

### Time and memory per check

| Log | Events | Time, end to end | Peak RSS of one attempt | Target for the time |
| --- | ---: | ---: | ---: | ---: |
| ITSM, with changes | 1,000,000 | 4.02 s | 739.9 MiB | 6 s |
| Order-to-cash, with changes | 1,000,000 | 3.18 s | 703.5 MiB | 6 s |
| ITSM, dates only | 1,000,000 | 3.34 s | 701.1 MiB | 20 s |
| Onboarding, every case changed | 1,000,000 | 4.19 s | 801.4 MiB | 20 s |
| A model of 13 activities in parallel, every step of a case at one instant | 100,000 | 0.60 s | 395.1 MiB | 60 s |
| Few forms, a result with 500,000 deviation rows (the limit) | 1,000,000 | 5.70 s | 765.2 MiB | 20 s |
| Many forms, a result with 499,500 deviation rows | 1,000,000 | 7.01 s | 720.3 MiB | 20 s |
| The last two with one deviating case more: refused, `too_many_deviations` | 1,000,000 | 0.46 to 1.57 s to the failure | 607.5 and 617.2 MiB | none |

The target for the peak memory of an attempt is 1.0 GiB in every row. Every target of this
table was met. The process held 125 to 128 MiB before an attempt.

Writing the result is the largest part of the time: 57 to 59% on the four scenario logs of a
million events, and 74% and 52% on the two logs at the limit on deviation rows. The longest
time between two renewals of the lease was 4.3 s, against a lease of 600 s.

Pages are read on request, one at a time here: the first page of each list took at most 6.7 ms
at the median, and every first and middle page of every narrowing at most 18.0 ms at the
median. Single requests for a first page took up to 83.0 ms.

### The import of a model

It runs in a thread of the API process, so it is outside the worker's memory budget.

| Measure | Measured | Target |
| --- | ---: | ---: |
| Slowest accepted document | **2.177 s** (2.209, 2.177 and 2.152 s) | 2 s: **missed** |
| The document at both limits of rule 11 exactly | 0.84 s | 2 s |
| Slowest refused document | 0.69 s | 2 s |
| The three scenario models | 3 to 5 ms | 2 s |
| Another request during an import, highest latency | **207.7 ms** | 100 ms: **missed** |
| The same request alone | 0.7 ms at the median, 57.6 ms at most | |

Over all 539 requests sent during the 108 imports, the median is 54.1 ms, the 95th percentile
96.2 ms and the 99th 140.2 ms, and 24 are over 100 ms. The target is judged on the single
highest latency. Both misses are accepted for v1.0, for local single-user use and the
read-only demo, which refuses imports; the limits of a model were not lowered. Building a model
outside the API process is [TB-47](../engineering/technical-backlog.md), and release blocker
RB-8 stays open.

The engine reading one document alone, in a process of its own, peaked at 155.6 MiB at most.
The memory of the API process during an import was not measured.

### Storage per result

With indexes, without the job table; 1 MB is 1,000,000 bytes. A result is one per dataset,
model and set of budgets, and is kept until its dataset is deleted
([TB-06](../engineering/technical-backlog.md)).

| Result | Measured | Target |
| --- | ---: | ---: |
| ITSM, with changes | **65.3 MB** | 60 MB: **missed** |
| Order-to-cash, with changes | 50.8 MB | 60 MB |
| ITSM, dates only | 50.5 MB | 60 MB |
| Onboarding, every case changed | 63.1 MB | 100 MB |
| The parallel model, 100,000 events | 3.2 MB | reported, none |
| A result at the limit on deviation rows, few forms and many forms | 125.5 and 125.0 MB | reported, none |

**The ITSM result is 8.9% over its target.** The owner accepted it without a change of the
tables. Of its 65.3 MB, 54.7 MB are the table of cases, and 40.4 MB of them its three indexes.

The deviation rows are the part that grows with a log that deviates much: 9.9 MB for 40,079
rows on the ITSM log, 29.0 MB for 115,126 on the onboarding log, and 97.1 and 120.9 MB for the
two results at the limit. That is about 194 and 242 bytes a row at the limit, with indexes;
this is arithmetic on the table sizes, not a measurement of its own.

### Limits and settings

| Setting | Default | Effect |
| --- | --- | --- |
| `PULSE_CONFORMANCE_MAX_EVENTS` | 1,000,000 | A larger dataset is refused at request time and in the worker |
| `PULSE_CONFORMANCE_MAX_DEVIATION_ROWS` | 500,000 (at most 10,000,000) | A check whose result would have more fails with `too_many_deviations` at its first attempt, before a row is built, and stores nothing. Not part of a result's identity |
| `PULSE_CONFORMANCE_CHECK_PAIRS_PER_FORM`, `PULSE_CONFORMANCE_CHECK_PAIRS_PER_RESULT` | 100,000 and 10,000,000 | Beyond them the cases are `undetermined` for the reason `limit`. Part of a result's identity |
| `PULSE_CONFORMANCE_ALIGNMENT_SIZE_PER_FORM`, `PULSE_CONFORMANCE_ALIGNMENT_SIZE_PER_RESULT` | 1,000,000 and 20,000,000 | Beyond them the deviations of a form are not listed. Part of a result's identity |
| `PULSE_CONFORMANCE_LEASE_SECONDS` | 600 | How long a silent worker keeps a job |
| `PULSE_CONFORMANCE_MAX_ATTEMPTS` | 3 (at most 10) | Claims before a job fails |
| `PULSE_REFERENCE_MODEL_MAX_BYTES`, `PULSE_REFERENCE_MODEL_MAX_BLOCKS`, `PULSE_REFERENCE_MODEL_MAX_DEPTH`, `PULSE_REFERENCE_MODEL_MAX_STATES` | 262,144, 1,000, 32 and 10,000 | Limits of an imported model, checked in the API. A document beyond one is refused |

No default was changed after the benchmark. In the four scenario logs no budget was reached.
In the log against the parallel model, the deviations of 13 of its 14 deviating forms are not
listed, for the size budget of one form. No case of any log was undetermined for a limit.

### What this means for the worker's memory limit

- **One check.** The highest peak measured for one attempt is 801.4 MiB. That is under the
  per-child value of 1.25 GiB (1,280 MiB), so by these figures a check does not make Celery
  replace its process, and under the benchmark's target of 1.0 GiB by 222.6 MiB.
- **Two checks at once.** At the default concurrency of 2 this is 2 × 801.4 MiB plus the main
  process of 120 MiB: about 1.7 GiB, inside the container limit of 3 GiB. This is by addition
  and not measured: two checks at once were not run.
- **A check beside another job.** The pool is shared. Beside an import at the record limit,
  the largest other job of this document (about 1.2 GiB, extrapolated), a check is about
  2.1 GiB with the main process. That is below the largest pair already budgeted above, two
  such imports at about 2.5 GiB. Also by addition, and not measured.
- **The Compose defaults stay as they are.** These figures give no reason to change
  `PULSE_WORKER_CONCURRENCY`, `PULSE_WORKER_MAX_MEMORY_PER_CHILD_KIB` or
  `PULSE_WORKER_MEMORY_LIMIT`.
- **More events.** Nothing above one million events was measured, and no figure per event is
  given: the four logs of a million events peak between 701.1 and 801.4 MiB, and the log of
  100,000 events against the wide parallel model at 395.1 MiB, so memory does not follow the
  number of events alone.
- **More deviation rows.** A higher `PULSE_CONFORMANCE_MAX_DEVIATION_ROWS` was not measured by
  the benchmark. The ceiling of 10,000,000 is not a value to run at: on the bare machine the
  rows of one form alone peaked at 1,321 MiB there, above the per-child value
  ([budgets of Phase 06](../engineering/ai-engineering/phase-06/budgets.md), section 8).

### Not measured

Two checks at once, a check beside another kind of job, the attempt inside a Celery worker, a
container with a memory limit, other hardware, logs of more than one million events, any
ceiling of a setting, the attempts limit, several imports at once, concurrent reads, and
PostgreSQL's memory, disk and WAL use.

## Organisational analysis and SLA evaluation jobs (Phase 07)

An organisational analysis and an evaluation of an SLA rule run in the same worker pool as the
jobs above, as two kinds of one job. The import of a rule does not: the API reads the document
itself. The figures are medians of three runs for time and the highest of the runs for memory and
storage, measured on 2026-12-31 in a container on one developer machine (10 logical CPUs, 7.7
GiB, no container memory limit), one attempt at a time, each in a process of its own
([organisational and SLA benchmark](../benchmarks/phase-07-organization.md), on the code of
commit `74ea838`). One million events is the event limit and the most that was measured.

No section of that run failed to execute, and every target of the tables below was met. One
target of the run was missed, by the first page of a list older than this phase; the owner
accepted it on 2026-12-31 as an exception, with the target unchanged
([EX-3](../engineering/exceptions-and-release-blockers.md)). It is under "Pages" below.

### Time and memory per job

| Log | Events | Analysis, end to end | Its peak RSS | Target for its time | Evaluation of one rule | Its peak RSS | Target for its time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ITSM | 1,000,000 | 4.65 s | 910.3 MiB | 7 s | 2.40 s | 719.5 MiB | 6 s |
| Order-to-cash | 1,000,000 | 5.81 s | 978.7 MiB | 9 s | 2.04 s | 647.8 MiB | 6 s |
| Onboarding | 1,000,000 | 8.06 s | 934.6 MiB | 11 s | 2.03 s | 713.0 MiB | 6 s |
| ITSM, dates only | 1,000,000 | 2.57 s | 762.6 MiB | 7 s | 2.46 s | 700.4 MiB | 6 s |
| 5,000 resources and 100,000 pairs exactly (the limits) | 1,000,000 | 3.36 s | 877.8 MiB | 11 s | 1.31 s | 540.7 MiB | none |
| Names of resources and cases of 4,096 characters, cases of more than 10 resources | 10,000 | 0.78 s | 627.2 MiB | none | 0.13 s | 398.6 MiB | none |
| One resource, one pair or one summed pair over a limit: refused at the first attempt, nothing stored | 1,000,000 | 0.15 to 0.72 s to the failure | 392.1 to 794.7 MiB | none | | | |

The target for the peak memory of an attempt is 1.0 GiB in every row. The highest peak, 978.7
MiB, is 45.3 MiB under it.

### Storage per result

| Log | Events | Stored analysis | Target | Stored evaluation | Target |
| --- | ---: | ---: | ---: | ---: | ---: |
| ITSM | 1,000,000 | 80.8 MB | 90 MB | 42.2 MB | 50 MB |
| Order-to-cash | 1,000,000 | 127.0 MB | 140 MB | 36.2 MB | 40 MB |
| Onboarding | 1,000,000 | 171.8 MB | 190 MB | 29.9 MB | 40 MB |
| ITSM, dates only | 1,000,000 | 41.7 MB | none | 51.0 MB | none |
| At the limits of resources and pairs | 1,000,000 | 58.8 MB | none | 18.9 MB | none |

An analysis stores one row per case, per handover, per resource and per pair of resources with a
common case; an evaluation one row per case. Nothing removes an old result except deleting its
dataset ([TB-06](../engineering/technical-backlog.md)).

### Pages and the import of a rule

- **Lists of this phase.** On the logs of a million events the first page of every list and of
  every narrowing took at most 15.7 ms at the median and a middle page at most 11.1 ms, with
  recorded names and with pseudonyms. With names of 4,096 characters a first page took at most
  25.9 ms, and the largest answer was 1,046,239 bytes, under the bound of 1,048,576.
- **Pseudonyms.** On the logs of a million events a page with pseudonyms differed from the same
  page with recorded names by -1.8 to 2.3 ms at the median; with names of 4,096 characters by up
  to 19.5 ms.
- **Two older lists, missed (EX-3).** Right after the import of the order-to-cash log, the first
  page of the event pairs of a transition of a model took 212.8 ms and that of the pairs of a
  transition of an analytics result 202.8 ms, against 100 ms; in the third run both took under
  4 ms. The cause is not confirmed ([TB-56](../engineering/technical-backlog.md)).
- **The import of a rule** at each of its limits took at most 4.9 ms when accepted and 9.5 ms
  when refused. Another request sent during an import took at most 47.6 ms; with no import
  running it took 0.8 ms at the median and 95.2 ms at the highest.

### Limits and settings

| Setting | Default | Effect |
| --- | --- | --- |
| `PULSE_ORGANIZATION_MAX_EVENTS` | 1,000,000 | A larger dataset is refused at request time and in the worker, for both kinds of job |
| `PULSE_ORGANIZATION_MAX_RESOURCES` | 5,000 (at most 50,000) | An analysis of a log with more resources fails with `too_many_resources` at its first attempt and stores nothing |
| `PULSE_ORGANIZATION_MAX_PAIRS` | 100,000 (at most 1,000,000) | An analysis with more pairs of resources with a common case, or with more than 100 times that many pairs summed over its cases, fails with `too_many_resource_pairs` at its first attempt and stores nothing |
| `PULSE_ORGANIZATION_LEASE_SECONDS` | 600 | How long a silent worker keeps a job |
| `PULSE_ORGANIZATION_MAX_ATTEMPTS` | 3 | Claims before a job fails |
| `PULSE_SLA_RULE_MAX_BYTES` | 16,384 (at most 262,144) | A larger rule document is refused unread |
| `PULSE_RESOURCE_NAMES`, `PULSE_RESOURCE_PSEUDONYM_KEY` | `recorded`, no key | With `pseudonymised` the API sends a code in place of each resource name and needs the key, in the API service only. Pseudonyms are not anonymity |

No default was changed after the benchmark.

### What this means for the worker's memory limit

- **One job.** The highest peak measured for one attempt is 978.7 MiB. That is under the
  per-child value of 1.25 GiB (1,280 MiB), so by these figures a job of this phase does not make
  Celery replace its process.
- **Two analyses at once.** At the default concurrency of 2 this is 2 × 978.7 MiB plus the main
  process of 120 MiB: about 2.0 GiB, inside the container limit of 3 GiB. This is by addition
  and not measured: two attempts at once were not run.
- **An analysis beside another job.** Beside an import at the record limit (about 1.2 GiB,
  extrapolated), an analysis is about 2.3 GiB with the main process, below the largest pair
  already budgeted above, two such imports at about 2.5 GiB. Also by addition, and not measured.
- **The Compose defaults stay as they are.** These figures give no reason to change
  `PULSE_WORKER_CONCURRENCY`, `PULSE_WORKER_MAX_MEMORY_PER_CHILD_KIB` or
  `PULSE_WORKER_MEMORY_LIMIT`.
- **More events, resources or pairs.** Nothing above one million events and no ceiling of a
  setting was measured. With 45.3 MiB between the highest peak and the target, a higher event
  limit is not a value to run at without a measurement.

### Not measured

Two jobs at once, a job beside another kind of job, the attempt inside a Celery worker, a
container with a memory limit, other hardware, logs of more than one million events, any ceiling
of a setting, the attempts limit, several imports of a rule at once, concurrent reads, the older
pages on any log but order-to-cash, and PostgreSQL's memory, disk and WAL use.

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

