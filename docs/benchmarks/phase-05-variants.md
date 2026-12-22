# Variant grouping benchmark (Phase 05, T7)

What Phase 05's variant grouping costs, held against the budgets of the
[phase plan, §8](../engineering/ai-engineering/phase-05/plan.md).

**Result: every budget that T7 measures is met, and one million events is confirmed for the
grouping.** One part of the method did not work as planned: on Linux, the recorded peak
memory of six of the seven logs is only an **upper bound** for the attempt (see
[Peak memory](#peak-memory-what-the-figure-is)). The bounds are under budget, so no verdict
depends on it.

## Method

`scripts/benchmark_variants.py`, run on 2026-12-21. Raw report:
[`phase-05-variants.json`](phase-05-variants.json). For each log:

1. It generates the log and imports it into a throwaway, migrated database with the
   production pipeline. None of this is measured.
2. It requests the grouping through the service, then runs **one cold attempt** of the
   production `VariantPipeline` in a fresh subprocess. The pipeline records each stage:
   *retrieval*, *computation*, *checks* (`verification_ms`), *checksum*
   (`serialization_ms`) and *persistence*.
3. After each attempt it runs `ANALYZE`, reads table and index sizes from the catalog, and
   times the first and the middle page of three lists through a real `uvicorn` server, five
   requests each.
4. It does this **three times**, truncating the grouping tables in between, so that dead
   rows do not inflate the storage figures. Every run of a log gave the same checksum.
5. After the last run it measures a cache hit, the 80 percent query, `EXPLAIN (ANALYZE,
   BUFFERS)` of the indexed reads, and the deletion of the dataset.

**Where.** In the API container: Linux 6.12.76-linuxkit (aarch64), 10 logical CPUs,
7.7 GiB, no container memory limit; Python 3.12.16, Polars 2.2.0; PostgreSQL 18.7 in its
own container (`shared_buffers` 128 MB, `work_mem` 4 MB). The coordinator ran it, on the
machine of the earlier reports, at commit `d6ee70c` (git is not in the image, so the commit
was passed in by hand, and only the first part records it). The 1-minute load average
around the attempts was between 0.5 and 1.9.

**How it was split.** One call for the smoke log (ITSM 10,000), then five calls for the
other logs, merged with `--merge`. ITSM 100,000 and 1,000,000 shared one call; every other
log had its own.

**One series was repeated.** In the first series of ITSM 10,000, the slowest run (149 ms)
took 1.6 times the median (93 ms), over the limit of 1.5. Both series are shown and the
second counts. No other series needed a repeat.

**Logs.** ITSM and order-to-cash are cut to exactly the requested events, so the 1,000,000
runs test the event limit itself. The high-cardinality log keeps its natural 1,003,536
events, over the default limit, so the benchmark raises the limit to 2,000,000 for it, as
Phase 04 did. *Dates only* has another same-instant order in its second half. *Long names*
has case IDs and activity names of 64 characters (187,464,248 bytes of source).

## Budgets

Held against each budget: for a time, the median of the runs; for a page, the slower of the
first and the middle page; for memory and storage, the highest run.

| Measure | Log | Budget | Measured | Result |
| --- | --- | ---: | ---: | --- |
| Grouping, end to end | ITSM 1,000,000 | ≤ 6 s | 4.61 s | **met** |
| Grouping, end to end | High cardinality | ≤ 14 s | 2.85 s | **met** |
| Grouping, end to end | Order-to-cash 1,000,000 | ≤ 6 s | 2.02 s | **met** |
| Grouping, end to end | Dates only | ≤ 10 s | 2.02 s | **met** |
| Peak memory of an attempt | ITSM 10,000 | ≤ 1.0 GiB | 261.3 MiB | **met** |
| Peak memory of an attempt | ITSM 100,000 | ≤ 1.0 GiB | at most 306.0 MiB | **met** |
| Peak memory of an attempt | ITSM 1,000,000 | ≤ 1.0 GiB | at most 919.7 MiB (0.90 GiB) | **met** |
| Peak memory of an attempt | Order-to-cash 1,000,000 | ≤ 1.0 GiB | at most 794.3 MiB | **met** |
| Peak memory of an attempt | High cardinality | ≤ 1.0 GiB | at most 802.8 MiB | **met** |
| Peak memory of an attempt | Dates only | ≤ 1.0 GiB | at most 831.2 MiB | **met** |
| Peak memory of an attempt | Long names | ≤ 1.4 GiB | at most 964.1 MiB (0.94 GiB) | **met** |
| Ranking page, unfiltered | ITSM 1,000,000 | ≤ 100 ms | 1.9 ms | **met** |
| Ranking page, unfiltered | High cardinality | ≤ 100 ms | 22.4 ms | **met** |
| A variant's cases, page | ITSM 1,000,000 | ≤ 100 ms | 1.8 ms | **met** |
| A variant's cases, page | High cardinality | ≤ 100 ms | 1.5 ms (at most 2 cases per variant) | **met** |
| Case list, page | ITSM 1,000,000 | ≤ 100 ms | 1.6 ms | **met** |
| Case list, page | High cardinality | ≤ 100 ms | 1.6 ms | **met** |
| Stored grouping, with indexes | ITSM 1,000,000 | ≤ 60 MB | 41.6 MB | **met** |
| Stored grouping, with indexes | High cardinality | ≤ 60 MB | 43.1 MB | **met** |

No time is over its budget and no result is material.

The other rows of §8 are not T7's and are **not measured** here:

| Measure | ITSM 1,000,000 | High cardinality | Other logs |
| --- | --- | --- | --- |
| Comparison of two halves, end to end | not measured (≤ 3 s) | not measured (≤ 8 s) | not measured (≤ 20 s) |
| Clustering, end to end | not measured (≤ 5 s) | not measured (≤ 5 s) | not measured (≤ 60 s) |
| Stored comparison page, clusters page | not measured (≤ 100 ms) | not measured (≤ 100 ms) | |
| Filtered ranking, a page | not measured (≤ 200 ms) | not measured (≤ 300 ms) | |
| Difference of two variants of 200 steps | | | not measured (≤ 50 ms) |
| Stored comparison; stored clustering | not measured (≤ 20 MB; ≤ 1 MB) | not measured (≤ 20 MB; ≤ 1 MB) | |

**Information, no budget.** ITSM at 10,000 and 100,000 events, and time, pages and storage
with long names. Long names took 4.19 s end to end and stores 82.8 MB, which is over the
60 MB that binds the other two columns; the plan sets no storage budget for it.

## One million events

**Confirmed for the grouping.** At 1,000,000 events ITSM takes 4.61 s of 6 s, at most
0.90 GiB of 1.0 GiB, and stores 41.6 MB of 60 MB. Order-to-cash and dates only are within
their budgets, and long names is within its memory budget. No limit needs to change.
The high-cardinality run shows 1,003,536 events under a raised limit.

This does not confirm the limits on compared steps and on 1,000 variants, which T12
measures, nor two attempts running at once.

## Peak memory: what the figure is

The script reads `ru_maxrss` in the subprocess that runs the attempt. On Linux that value
is carried over `exec`, so a child starts at its parent's high-water mark, here the
benchmark process that had just generated and imported the log. The script also records the
value before the attempt. For six logs it **equals** the peak, so the attempt never rose
above what was inherited, and its own peak is unknown: it is at most the figure shown.
Only ITSM 10,000 rose above its starting value (219.7 to 261.3 MiB).

So the memory verdicts are sound (an upper bound under budget), but:

- the figures do not show how much memory an attempt needs, and must not be used to size
  the worker or to compare logs;
- the plan's intent, that peak memory belongs to the attempt, was not reached on Linux.

Reading `VmHWM` from `/proc/self/status`, which starts afresh at `exec`, would give the
attempt's own figure. It needs a change to the script and a new run; neither was done.

## Results per log

*Statistic* is what the budgets use: the median for times, the highest for memory and
storage. Page rows are each run's median of five requests. Stored grouping counts
`variant_grouping`, `variant_activity`, `variant` and `variant_case` with their indexes.

### ITSM, 10,000

10,000 events, 10,000 steps, 1,767 cases, 18 variants, 8 activities, 531 order-dependent
cases. Checksum `a14a664b8078` in all six runs. S1 is the first series, S2 the repeat.

| Measure | S1 run 1 | S1 run 2 | S1 run 3 | S2 run 1 | S2 run 2 | S2 run 3 | Statistic (S2) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Retrieval, ms | 47 | 19 | 19 | 19 | 17 | 11 | median 17 |
| Computation, ms | 47 | 28 | 27 | 26 | 25 | 21 | median 25 |
| Checks, ms | 9 | 10 | 9 | 10 | 10 | 8 | median 10 |
| Checksum, ms | 3 | 3 | 3 | 3 | 3 | 3 | median 3 |
| Persistence, ms | 36 | 29 | 29 | 29 | 30 | 28 | median 29 |
| **End to end, ms** | 149 | 93 | 89 | 91 | 89 | 75 | median 89 |
| Peak RSS, MiB | 256.9 | 254.4 | 261.3 | 255.8 | 261.3 | 258.5 | highest 261.3 |
| RSS before the attempt, MiB | 219.7 | 219.7 | 219.7 | 219.7 | 219.7 | 219.7 | |
| Stored grouping, bytes | 753,664 | 753,664 | 753,664 | 753,664 | 753,664 | 753,664 | highest 753,664 |
| Ranking, first page, ms | 1.8 | 1.9 | 3.1 | 2.3 | 2.6 | 2.4 | median 2.4 |
| Ranking, middle page, ms | 1.8 | 1.6 | 2.2 | 1.6 | 1.8 | 1.9 | median 1.8 |
| Variant's cases, first page, ms | 1.9 | 2.1 | 1.8 | 2.1 | 2.5 | 2.1 | median 2.1 |
| Variant's cases, middle page, ms | 2.4 | 2.3 | 3.2 | 2.6 | 1.9 | 2.8 | median 2.6 |
| Case list, first page, ms | 1.7 | 1.7 | 1.8 | 1.8 | 2.2 | 2.0 | median 2.0 |
| Case list, middle page, ms | 1.7 | 1.6 | 1.8 | 1.7 | 1.7 | 2.2 | median 1.7 |

### ITSM, 100,000

100,000 events, 100,000 steps, 17,698 cases, 23 variants, 8 activities, 5,392
order-dependent cases. Checksum `fad5efeb7c64` in all three runs.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 75 | 36 | 37 | median 37 |
| Computation, ms | 77 | 29 | 32 | median 32 |
| Checks, ms | 14 | 10 | 10 | median 10 |
| Checksum, ms | 23 | 22 | 25 | median 23 |
| Persistence, ms | 247 | 177 | 233 | median 233 |
| **End to end, ms** | 439 | 276 | 341 | median 341 |
| Peak RSS, MiB | 306.0 | 306.0 | 306.0 | highest 306.0 |
| RSS before the attempt, MiB | 306.0 | 306.0 | 306.0 | |
| Stored grouping, bytes | 4,767,744 | 4,767,744 | 4,767,744 | highest 4,767,744 |
| Ranking, first page, ms | 1.8 | 2.0 | 2.1 | median 2.0 |
| Ranking, middle page, ms | 1.4 | 2.5 | 1.9 | median 1.9 |
| Variant's cases, first page, ms | 1.6 | 3.3 | 2.1 | median 2.1 |
| Variant's cases, middle page, ms | 1.7 | 2.5 | 1.9 | median 1.9 |
| Case list, first page, ms | 1.4 | 2.1 | 1.7 | median 1.7 |
| Case list, middle page, ms | 1.5 | 2.3 | 1.8 | median 1.8 |

### ITSM, 1,000,000

1,000,000 events, 1,000,000 steps, 176,920 cases, 33 variants, 8 activities, 53,283
order-dependent cases. Checksum `a1f9ab2b4b75` in all three runs.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 732 | 539 | 443 | median 539 |
| Computation, ms | 860 | 180 | 199 | median 199 |
| Checks, ms | 35 | 16 | 22 | median 22 |
| Checksum, ms | 582 | 274 | 270 | median 274 |
| Persistence, ms | 2,215 | 2,207 | 3,802 | median 2,215 |
| **End to end, ms** | 4,610 | 3,220 | 4,741 | median 4,610 |
| Peak RSS, MiB | 919.7 | 919.7 | 919.7 | highest 919.7 |
| RSS before the attempt, MiB | 919.7 | 919.7 | 919.7 | |
| Stored grouping, bytes | 41,631,744 | 41,631,744 | 41,631,744 | highest 41,631,744 |
| Ranking, first page, ms | 1.9 | 2.0 | 1.7 | median 1.9 |
| Ranking, middle page, ms | 1.6 | 2.0 | 1.7 | median 1.7 |
| Variant's cases, first page, ms | 1.7 | 2.0 | 1.7 | median 1.7 |
| Variant's cases, middle page, ms | 1.6 | 1.9 | 1.8 | median 1.8 |
| Case list, first page, ms | 1.4 | 1.7 | 1.6 | median 1.6 |
| Case list, middle page, ms | 1.5 | 2.2 | 1.5 | median 1.5 |

### Order-to-cash, 1,000,000

1,000,000 events, 863,258 steps, 137,431 cases, 17 variants, 9 activities, no
order-dependent cases. Checksum `b069f97eff4f` in all three runs.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 389 | 347 | 384 | median 384 |
| Computation, ms | 272 | 102 | 109 | median 109 |
| Checks, ms | 13 | 13 | 13 | median 13 |
| Checksum, ms | 153 | 160 | 158 | median 158 |
| Persistence, ms | 1,399 | 1,362 | 1,357 | median 1,362 |
| **End to end, ms** | 2,232 | 1,988 | 2,024 | median 2,024 |
| Peak RSS, MiB | 794.3 | 794.3 | 794.3 | highest 794.3 |
| RSS before the attempt, MiB | 794.3 | 794.3 | 794.3 | |
| Stored grouping, bytes | 31,424,512 | 31,424,512 | 31,424,512 | highest 31,424,512 |
| Ranking, first page, ms | 1.8 | 2.4 | 1.7 | median 1.8 |
| Ranking, middle page, ms | 1.4 | 2.0 | 1.6 | median 1.6 |
| Variant's cases, first page, ms | 1.8 | 2.7 | 1.7 | median 1.8 |
| Variant's cases, middle page, ms | 1.8 | 1.9 | 1.7 | median 1.8 |
| Case list, first page, ms | 1.5 | 1.6 | 1.4 | median 1.5 |
| Case list, middle page, ms | 1.4 | 1.5 | 1.4 | median 1.4 |

### High cardinality

1,003,536 events, 1,003,536 steps, 98,040 cases, 98,039 variants, 2,000 activities, no
order-dependent cases. Checksum `327e86df6809` in all three runs. No variant holds more
than two cases, so the pages of a variant's cases return 2 rows (first) and none (middle):
they say little on this log.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 688 | 380 | 386 | median 386 |
| Computation, ms | 152 | 104 | 110 | median 110 |
| Checks, ms | 102 | 63 | 68 | median 68 |
| Checksum, ms | 456 | 317 | 343 | median 343 |
| Persistence, ms | 1,860 | 1,981 | 1,788 | median 1,860 |
| **End to end, ms** | 3,265 | 2,848 | 2,698 | median 2,848 |
| Peak RSS, MiB | 802.8 | 802.8 | 802.8 | highest 802.8 |
| RSS before the attempt, MiB | 802.8 | 802.8 | 802.8 | |
| Stored grouping, bytes | 43,139,072 | 43,139,072 | 43,139,072 | highest 43,139,072 |
| Ranking, first page, ms | 20.6 | 22.8 | 22.4 | median 22.4 |
| Ranking, middle page, ms | 21.0 | 23.5 | 20.8 | median 21.0 |
| Variant's cases, first page, ms | 1.4 | 1.5 | 1.6 | median 1.5 |
| Variant's cases, middle page, ms | 1.8 | 1.5 | 1.3 | median 1.5 |
| Case list, first page, ms | 2.8 | 1.6 | 1.5 | median 1.6 |
| Case list, middle page, ms | 1.8 | 1.6 | 1.6 | median 1.6 |

### Dates only

1,000,000 events, 1,000,000 steps, 107,836 cases, 14,942 variants, 14 activities, 107,829
order-dependent cases. Checksum `3f972de30922` in all three runs.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 366 | 344 | 376 | median 366 |
| Computation, ms | 120 | 93 | 126 | median 120 |
| Checks, ms | 52 | 65 | 54 | median 54 |
| Checksum, ms | 196 | 205 | 197 | median 197 |
| Persistence, ms | 1,275 | 1,409 | 1,228 | median 1,275 |
| **End to end, ms** | 2,017 | 2,121 | 1,985 | median 2,017 |
| Peak RSS, MiB | 831.2 | 831.2 | 831.2 | highest 831.2 |
| RSS before the attempt, MiB | 831.2 | 831.2 | 831.2 | |
| Stored grouping, bytes | 31,260,672 | 31,260,672 | 31,260,672 | highest 31,260,672 |
| Ranking, first page, ms | 5.9 | 5.2 | 5.1 | median 5.2 |
| Ranking, middle page, ms | 6.1 | 5.4 | 4.8 | median 5.4 |
| Variant's cases, first page, ms | 2.6 | 1.7 | 2.0 | median 2.0 |
| Variant's cases, middle page, ms | 2.8 | 1.9 | 1.8 | median 1.9 |
| Case list, first page, ms | 1.9 | 2.0 | 1.4 | median 1.9 |
| Case list, middle page, ms | 1.6 | 1.6 | 1.6 | median 1.6 |

### Long names

1,000,000 events, 1,000,000 steps, 176,920 cases, 33 variants, 8 activities, 53,283
order-dependent cases. Checksum `79e42e6a4ef3` in all three runs.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 1,079 | 760 | 862 | median 862 |
| Computation, ms | 280 | 218 | 276 | median 276 |
| Checks, ms | 24 | 18 | 22 | median 22 |
| Checksum, ms | 391 | 399 | 381 | median 391 |
| Persistence, ms | 2,411 | 2,432 | 2,906 | median 2,432 |
| **End to end, ms** | 4,193 | 3,835 | 4,458 | median 4,193 |
| Peak RSS, MiB | 964.1 | 964.1 | 964.1 | highest 964.1 |
| RSS before the attempt, MiB | 964.1 | 964.1 | 964.1 | |
| Stored grouping, bytes | 82,845,696 | 82,845,696 | 82,845,696 | highest 82,845,696 |
| Ranking, first page, ms | 3.2 | 4.2 | 3.0 | median 3.2 |
| Ranking, middle page, ms | 1.6 | 2.4 | 2.0 | median 2.0 |
| Variant's cases, first page, ms | 2.0 | 2.1 | 3.4 | median 2.1 |
| Variant's cases, middle page, ms | 2.4 | 3.0 | 2.1 | median 2.4 |
| Case list, first page, ms | 1.5 | 2.0 | 2.1 | median 2.0 |
| Case list, middle page, ms | 1.9 | 1.8 | 2.4 | median 1.9 |

## Table and index sizes

Bytes, the same in every run. *Table* is the heap with its TOAST and maps. `variant_job` is
listed for completeness and is not part of the stored grouping.

| Log | Table | Rows | Table | Indexes | Total |
| --- | --- | ---: | ---: | ---: | ---: |
| ITSM 10,000 | `variant_case` | 1,767 | 327,680 | 262,144 | 589,824 |
| ITSM 10,000 | `variant` | 18 | 16,384 | 32,768 | 49,152 |
| ITSM 10,000 | `variant_activity` | 8 | 16,384 | 32,768 | 49,152 |
| ITSM 100,000 | `variant_case` | 17,698 | 2,195,456 | 2,408,448 | 4,603,904 |
| ITSM 100,000 | `variant` | 23 | 16,384 | 32,768 | 49,152 |
| ITSM 100,000 | `variant_activity` | 8 | 16,384 | 32,768 | 49,152 |
| ITSM 1,000,000 | `variant_case` | 176,920 | 17,399,808 | 24,068,096 | 41,467,904 |
| ITSM 1,000,000 | `variant` | 33 | 16,384 | 32,768 | 49,152 |
| ITSM 1,000,000 | `variant_activity` | 8 | 16,384 | 32,768 | 49,152 |
| Order-to-cash | `variant_case` | 137,431 | 12,091,392 | 19,169,280 | 31,260,672 |
| Order-to-cash | `variant` | 17 | 16,384 | 32,768 | 49,152 |
| Order-to-cash | `variant_activity` | 9 | 16,384 | 32,768 | 49,152 |
| High cardinality | `variant_case` | 98,040 | 8,421,376 | 11,272,192 | 19,693,568 |
| High cardinality | `variant` | 98,039 | 14,974,976 | 7,995,392 | 22,970,368 |
| High cardinality | `variant_activity` | 2,000 | 196,608 | 212,992 | 409,600 |
| Dates only | `variant_case` | 107,836 | 13,795,328 | 13,492,224 | 27,287,552 |
| Dates only | `variant` | 14,942 | 2,457,600 | 1,400,832 | 3,858,432 |
| Dates only | `variant_activity` | 14 | 16,384 | 32,768 | 49,152 |
| Long names | `variant_case` | 176,920 | 27,361,280 | 55,320,576 | 82,681,856 |
| Long names | `variant` | 33 | 16,384 | 32,768 | 49,152 |
| Long names | `variant_activity` | 8 | 16,384 | 32,768 | 49,152 |

`variant_grouping` and `variant_job` hold 65,536 bytes each in every log. The indexes of
`variant_case`, `ix_variant_case_variant` and `pk_variant_case`, in bytes:

| Log | `ix_variant_case_variant` | `pk_variant_case` |
| --- | ---: | ---: |
| ITSM 10,000 | 155,648 | 106,496 |
| ITSM 100,000 | 1,515,520 | 892,928 |
| ITSM 1,000,000 | 15,253,504 | 8,814,592 |
| Order-to-cash | 12,320,768 | 6,848,512 |
| High cardinality | 6,373,376 | 4,898,816 |
| Dates only | 8,110,080 | 5,382,144 |
| Long names | 34,816,000 | 20,504,576 |

On the high-cardinality log, `pk_variant` and `uq_variant_position` take 3,997,696 bytes
each. The other index sizes are in the raw report.

## Where the time goes

Each stage's share of the attempt in percent: the median of the runs' shares, so a row
need not add up to 100. *Other* (heartbeats, rounding) is the rest.

| Log | Retrieval | Computation | Checks | Checksum | Persistence | Other |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ITSM 10,000 | 19.1 | 28.1 | 11.0 | 3.4 | 33.7 | 4.5 |
| ITSM 100,000 | 13.0 | 10.5 | 3.2 | 7.3 | 64.1 | 0.7 |
| ITSM 1,000,000 | 15.9 | 5.6 | 0.5 | 8.5 | 68.5 | 0.1 |
| Order-to-cash | 17.5 | 5.4 | 0.6 | 7.8 | 67.0 | 0.2 |
| High cardinality | 14.3 | 4.1 | 2.5 | 12.7 | 66.3 | 0.1 |
| Dates only | 18.1 | 5.9 | 2.7 | 9.7 | 63.2 | 0.2 |
| Long names | 19.8 | 6.2 | 0.5 | 9.3 | 63.4 | 0.2 |

- **Persistence dominates**, 63 to 69% from 100,000 events up, as in Phase 04.
- **The checksum** costs 3 ms to 391 ms (median), 3 to 13% of the attempt. Its largest
  share is on the high-cardinality log (343 ms), its largest time on long names.
- **The checks** cost 10 to 68 ms: at most 3.2% everywhere except the smallest log (11%, 10 ms).

Nothing was optimised.

## Requests and pages

| Log | Request creating the job (median) | Cache hit (median of 5) | Slowest single first-page request of the ranking |
| --- | ---: | ---: | ---: |
| ITSM 10,000 | 24.7 ms | 9.4 ms | 82.1 ms |
| ITSM 100,000 | 9.4 ms | 7.2 ms | 78.3 ms |
| ITSM 1,000,000 | 18.4 ms | 8.3 ms | 86.7 ms |
| Order-to-cash | 13.1 ms | 10.2 ms | 93.9 ms |
| High cardinality | 21.2 ms | 7.3 ms | 119.4 ms |
| Dates only | 18.0 ms | 8.1 ms | 75.6 ms |
| Long names | 23.5 ms | 9.4 ms | 97.5 ms |

The last column is the first request that a freshly started server answers, so it includes
work that happens once per process. It is not the budget's statistic. One such request, on
the high-cardinality log, took longer than 100 ms.

## The indexed reads

`EXPLAIN (ANALYZE, BUFFERS)` after the last run; the full plans are in the raw report.

| Log | Ranking, middle page | A variant's cases, middle page |
| --- | --- | --- |
| ITSM 10,000 to 1,000,000, long names | 0.02 to 0.03 ms; a sort of the 18 to 33 variants | 0.03 to 0.06 ms; index scan on `ix_variant_case_variant` |
| Order-to-cash | 0.03 ms; a sort of the 17 variants | 0.04 ms; index scan on `pk_variant_case` |
| High cardinality | 0.04 ms; index scan on `uq_variant_position`, 6 buffers | 0.01 ms; index scan on `ix_variant_case_variant`, no rows |
| Dates only | 0.04 ms; index scan on `uq_variant_position` | 0.04 ms; index scan on `ix_variant_case_variant` |

The planner uses the primary key for order-to-cash, whose largest variant holds 104,184 of
137,431 cases.

## The 80 percent query

`variants_for_80_percent` is a window over every variant, computed for each ranking page.

| Log | Variants | Answer | Query alone (median) |
| --- | ---: | ---: | ---: |
| ITSM 10,000 to 1,000,000, long names | 18 to 33 | 3 | 0.2 to 0.4 ms |
| Order-to-cash | 17 | 2 | 0.3 ms |
| Dates only | 14,942 | 1,445 | 3.1 ms |
| High cardinality | 98,039 | 78,431 | 17.6 ms |

It grows with the number of variants. On the high-cardinality log it is most of a ranking
page: about 22 ms, against about 2 ms on the logs with few variants.

## Deleting the dataset

One measurement per log: `EXPLAIN ANALYZE DELETE` of the dataset, rolled back, then a real
delete through the service. The delete removes the events and every other result of the
dataset, not only the grouping.

| Log | Variants | Delete, rolled back | Of which the variant triggers | Of which the cascade per variant row | Real delete |
| --- | ---: | ---: | ---: | ---: | ---: |
| ITSM 10,000 | 18 | 5 ms | 1 ms | under 1 ms | 16 ms |
| ITSM 100,000 | 23 | 31 ms | 5 ms | 1 ms | 37 ms |
| ITSM 1,000,000 | 33 | 468 ms | 57 ms | 11 ms | 459 ms |
| Order-to-cash | 17 | 424 ms | 27 ms | 4 ms | 313 ms |
| High cardinality | 98,039 | 731 ms | 466 ms | 421 ms (98,039 calls) | 789 ms |
| Dates only | 14,942 | 342 ms | 103 ms | 78 ms | 414 ms |
| Long names | 33 | 1,006 ms | 124 ms | 23 ms | 667 ms |

*The cascade per variant row* is `fk_variant_case_grouping_id_variant`, which fires once
for each variant. With 98,039 variants it takes 421 ms, 58% of the delete. No budget
covers deletion.

## Not measured

- The attempt's own peak memory for six of the seven logs (only an upper bound).
- Comparison, clustering, filtered ranking and the difference of two variants, and the logs
  *same steps in every possible order* and *1,000 variants of 200 steps*: T12's.
- The attempt inside a Celery worker, and two attempts at once. The worker's memory sizing
  is therefore not checked here.
- PostgreSQL's memory, disk and WAL use.
- Pages under concurrent load, over a real network (the client and server share one
  container), and the web UI.
- The host's hardware is not in the raw report, which sees only the container.
