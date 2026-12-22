# Variant benchmarks (Phase 05, T7 and T12)

What Phase 05's variants cost, held against the budgets of the
[phase plan, §8](../engineering/ai-engineering/phase-05/plan.md). The first part is T7's, on
the grouping. Comparisons, clusterings, filtered rankings and differences are in
[T12: comparisons, clusters and their limits](#t12-comparisons-clusters-and-their-limits).

**Result: every budget that T7 measures is met, and one million events is confirmed for the
grouping.** At one million events an attempt takes 2.0 to 2.7 s and peaks at 600 to 632 MiB
on the four logs with budgets; with long names it takes 3.1 s and peaks at 727 MiB.

This is the second round of the benchmark. The first one measured memory wrongly; see
[The superseded round](#the-superseded-round).

## Method

`scripts/benchmark_variants.py`, run on 2026-12-21. Raw report:
[`phase-05-variants.json`](phase-05-variants.json). For each log:

1. It generates the log and imports it into a throwaway, migrated database with the
   production pipeline. None of this is measured.
2. It requests the grouping through the service, then runs **one cold attempt** of the
   production `VariantPipeline` in a fresh subprocess. The pipeline records each stage:
   *retrieval*, *computation*, *checks* (`verification_ms`), *checksum*
   (`serialization_ms`) and *persistence*.
3. Peak memory is the subprocess's `VmHWM`, the most that process itself held. It is read
   before and after the attempt: about 119 MiB before.
4. After each attempt it runs `ANALYZE`, reads table and index sizes from the catalog, and
   times the first and the middle page of three lists through a real `uvicorn` server, five
   requests each.
5. It does this **three times**, truncating the grouping tables in between, so that dead
   rows do not inflate the storage figures. Every run of a log gave the same checksum.
6. After the last run it measures a cache hit, the 80 percent query, `EXPLAIN (ANALYZE,
   BUFFERS)` of the indexed reads, and the deletion of the dataset.

**Where.** In the API container: Linux 6.12.76-linuxkit (aarch64), 10 logical CPUs,
7.7 GiB, no container memory limit; Python 3.12.16, Polars 2.2.0; PostgreSQL 18.7 in its
own container (`shared_buffers` 128 MB, `work_mem` 4 MB). The coordinator ran it, on the
machine of the earlier reports, at commit `296bf1f` (git is not in the image, so the commit
was passed in by hand, and only the first part records it). The 1-minute load average
around the attempts was between 0.6 and 1.9.

**How it was split.** Two calls, merged with `--merge`: ITSM 10,000 and 100,000, then the
five logs of one million events. No series needed a repeat: in none did the slowest run
take more than 1.5 times the median.

**Logs.** ITSM and order-to-cash are cut to exactly the requested events, so the 1,000,000
runs test the event limit itself. The high-cardinality log keeps its natural 1,003,536
events, over the default limit, so the benchmark raises the limit to 2,000,000 for it, as
Phase 04 did. *Dates only* has another same-instant order in its second half. *Long names*
has case IDs and activity names of 64 characters (187,464,248 bytes of source).

## Budgets

Held against each budget: for a time, the median of the runs; for a page, the slower of the
first and the middle page; for memory and storage, the highest of the three runs.

| Measure | Log | Budget | Measured | Result |
| --- | --- | ---: | ---: | --- |
| Grouping, end to end | ITSM 1,000,000 | ≤ 6 s | 2.70 s | **met** |
| Grouping, end to end | High cardinality | ≤ 14 s | 2.64 s | **met** |
| Grouping, end to end | Order-to-cash 1,000,000 | ≤ 6 s | 2.10 s | **met** |
| Grouping, end to end | Dates only | ≤ 10 s | 2.03 s | **met** |
| Peak memory of an attempt | ITSM 10,000 | ≤ 1.0 GiB | 318.1 MiB | **met** |
| Peak memory of an attempt | ITSM 100,000 | ≤ 1.0 GiB | 358.7 MiB | **met** |
| Peak memory of an attempt | ITSM 1,000,000 | ≤ 1.0 GiB | 631.3 MiB (0.62 GiB) | **met** |
| Peak memory of an attempt | Order-to-cash 1,000,000 | ≤ 1.0 GiB | 599.7 MiB | **met** |
| Peak memory of an attempt | High cardinality | ≤ 1.0 GiB | 606.4 MiB | **met** |
| Peak memory of an attempt | Dates only | ≤ 1.0 GiB | 628.2 MiB | **met** |
| Peak memory of an attempt | Long names | ≤ 1.4 GiB | 727.0 MiB (0.71 GiB) | **met** |
| Ranking page, unfiltered | ITSM 1,000,000 | ≤ 100 ms | 1.8 ms | **met** |
| Ranking page, unfiltered | High cardinality | ≤ 100 ms | 20.7 ms | **met** |
| A variant's cases, page | ITSM 1,000,000 | ≤ 100 ms | 2.3 ms | **met** |
| A variant's cases, page | High cardinality | ≤ 100 ms | 1.5 ms (at most 2 cases per variant) | **met** |
| Case list, page | ITSM 1,000,000 | ≤ 100 ms | 1.6 ms | **met** |
| Case list, page | High cardinality | ≤ 100 ms | 1.6 ms | **met** |
| Stored grouping, with indexes | ITSM 1,000,000 | ≤ 60 MB | 41.6 MB | **met** |
| Stored grouping, with indexes | High cardinality | ≤ 60 MB | 43.1 MB | **met** |

No time is over its budget and no result is material.

The other rows of §8 are not T7's and are **not measured** in this part. T12 measured them
later; see [its budgets](#budgets-t12).

| Measure | ITSM 1,000,000 | High cardinality | Other logs |
| --- | --- | --- | --- |
| Comparison of two halves, end to end | not measured (≤ 3 s) | not measured (≤ 8 s) | not measured (≤ 20 s) |
| Clustering, end to end | not measured (≤ 5 s) | not measured (≤ 5 s) | not measured (≤ 60 s) |
| Stored comparison page, clusters page | not measured (≤ 100 ms) | not measured (≤ 100 ms) | |
| Filtered ranking, a page | not measured (≤ 200 ms) | not measured (≤ 300 ms) | |
| Difference of two variants of 200 steps | | | not measured (≤ 50 ms) |
| Stored comparison; stored clustering | not measured (≤ 20 MB; ≤ 1 MB) | not measured (≤ 20 MB; ≤ 1 MB) | |

**Information, no budget.** ITSM at 10,000 and 100,000 events, and time, pages and storage
with long names. Long names stores 82.8 MB, which is over the 60 MB that binds the other two
columns; the plan sets no storage budget for it.

## One million events

**Confirmed for the grouping.** At 1,000,000 events ITSM takes 2.70 s of 6 s, peaks at
0.62 GiB of 1.0 GiB, and stores 41.6 MB of 60 MB. Order-to-cash and dates only are within
their budgets, and long names is within its memory budget. No limit needs to change. The
high-cardinality run shows 1,003,536 events under a raised limit.

This does not confirm the limits on compared steps and on 1,000 variants, which T12
measures, nor two attempts running at once.

## Memory per event, for T12's resource budget

The highest peak of each log, less the 119.2 MiB that the process holds before the attempt,
divided by the events:

| Log | Events | Highest peak | Above the base | Per event |
| --- | ---: | ---: | ---: | ---: |
| ITSM | 10,000 | 318.1 MiB | 198.9 MiB | 20.4 KiB |
| ITSM | 100,000 | 358.7 MiB | 239.5 MiB | 2.45 KiB |
| ITSM | 1,000,000 | 631.3 MiB | 512.1 MiB | 0.52 KiB |
| Order-to-cash | 1,000,000 | 599.7 MiB | 480.5 MiB | 0.49 KiB |
| High cardinality | 1,003,536 | 606.4 MiB | 487.2 MiB | 0.50 KiB |
| Dates only | 1,000,000 | 628.2 MiB | 509.0 MiB | 0.52 KiB |
| Long names | 1,000,000 | 727.0 MiB | 607.8 MiB | 0.62 KiB |

**For sizing at one million events: 0.52 KiB per event above the base, and 0.62 KiB when
text dominates.** The figure is not a slope. Most of the memory of a small log is a cost that
does not depend on its events (about 200 MiB at 10,000), so the per-event figure of a small
log says nothing about a large one. Between ITSM 100,000 and 1,000,000 each further event
added about 0.31 KiB. Do not use these figures beyond one million events, where nothing was
measured.

They cover the process of one grouping attempt, not PostgreSQL, the Celery worker around it,
comparison or clustering, and they are the highest of three runs in one session. Memory
varies between runs (below), so a budget needs room above them.

### How memory varies

Within this round, the three runs of a log differed by up to 31 MiB. Between the two rounds
the difference was larger. At 10,000 events the first round's attempts rose to at most
261.3 MiB and this round's reached 318.1 MiB; at 100,000 events the first round showed
nothing above 306.0 MiB and this round reached 358.7 MiB.

Transparent huge pages are set to `always` on this system, which may explain some of the
variation: how much memory is backed by huge pages can differ from run to run. This is a
possible reason, not a proven one; no run was made with them off.

## The superseded round

The first round (the raw report committed at `8c74ac0`) is replaced; the new raw report
names it in its `supersedes` member.

- **What was wrong.** Peak memory came from `ru_maxrss`, which on Linux is carried over from
  the parent process, here the benchmark that had just imported the log. For six of the
  seven logs the recorded peak was the import's, not the attempt's.
- **How it was found.** In the raw report the value before the attempt equalled the peak for
  those six logs. A probe by the coordinator confirmed it: a child of a large process reports
  the parent's `ru_maxrss`, while `VmHWM` starts again. The script now reads `VmHWM` on
  Linux, and all seven logs were run again.
- **What its memory figures are worth.** Each bounded only the run it was taken in. They do
  not bound memory in general: this round's peaks at 10,000 and 100,000 events are above
  them.
- **Times.** Its times, storage and checksums were valid. ITSM at 1,000,000 events took
  4.6 s (median; 3.2 to 4.7 s) in that round and 2.7 s (2.6 to 2.9 s) in this one. Times
  therefore vary by that much between sessions on this machine, and a margin measured in one
  session should be read with that in mind.

## Results per log

*Statistic* is what the budgets use: the median for times, the highest for memory and
storage. Page rows are each run's median of five requests. Stored grouping counts
`variant_grouping`, `variant_activity`, `variant` and `variant_case` with their indexes.

### ITSM, 10,000

10,000 events, 10,000 steps, 1,767 cases, 18 variants, 8 activities, 531 order-dependent
cases. Checksum `a14a664b8078` in all three runs.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 32 | 22 | 15 | median 22 |
| Computation, ms | 37 | 25 | 25 | median 25 |
| Checks, ms | 12 | 9 | 10 | median 10 |
| Checksum, ms | 3 | 3 | 3 | median 3 |
| Persistence, ms | 35 | 27 | 25 | median 27 |
| **End to end, ms** | 122 | 88 | 81 | median 88 |
| Peak memory, MiB | 302.5 | 318.1 | 304.7 | highest 318.1 |
| Before the attempt, MiB | 119.3 | 119.3 | 119.2 | |
| Stored grouping, bytes | 753,664 | 753,664 | 753,664 | highest 753,664 |
| Ranking, first page, ms | 1.6 | 1.6 | 2.0 | median 1.6 |
| Ranking, middle page, ms | 1.5 | 1.5 | 1.5 | median 1.5 |
| Variant's cases, first page, ms | 1.9 | 1.8 | 1.7 | median 1.8 |
| Variant's cases, middle page, ms | 1.7 | 1.7 | 1.8 | median 1.7 |
| Case list, first page, ms | 1.6 | 1.4 | 1.4 | median 1.4 |
| Case list, middle page, ms | 1.5 | 1.6 | 1.6 | median 1.6 |

### ITSM, 100,000

100,000 events, 100,000 steps, 17,698 cases, 23 variants, 8 activities, 5,392
order-dependent cases. Checksum `fad5efeb7c64` in all three runs.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 41 | 38 | 36 | median 38 |
| Computation, ms | 36 | 25 | 26 | median 26 |
| Checks, ms | 12 | 10 | 12 | median 12 |
| Checksum, ms | 23 | 23 | 28 | median 23 |
| Persistence, ms | 185 | 221 | 196 | median 196 |
| **End to end, ms** | 299 | 320 | 302 | median 302 |
| Peak memory, MiB | 358.7 | 351.9 | 357.2 | highest 358.7 |
| Before the attempt, MiB | 119.3 | 119.2 | 119.2 | |
| Stored grouping, bytes | 4,767,744 | 4,767,744 | 4,767,744 | highest 4,767,744 |
| Ranking, first page, ms | 1.9 | 1.7 | 1.9 | median 1.9 |
| Ranking, middle page, ms | 1.5 | 1.4 | 1.7 | median 1.5 |
| Variant's cases, first page, ms | 1.8 | 1.9 | 1.8 | median 1.8 |
| Variant's cases, middle page, ms | 1.8 | 1.7 | 1.7 | median 1.7 |
| Case list, first page, ms | 1.5 | 1.4 | 1.6 | median 1.5 |
| Case list, middle page, ms | 1.5 | 1.6 | 1.5 | median 1.5 |

### ITSM, 1,000,000

1,000,000 events, 1,000,000 steps, 176,920 cases, 33 variants, 8 activities, 53,283
order-dependent cases. Checksum `a1f9ab2b4b75` in all three runs.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 460 | 359 | 375 | median 375 |
| Computation, ms | 161 | 101 | 103 | median 103 |
| Checks, ms | 26 | 17 | 17 | median 17 |
| Checksum, ms | 266 | 240 | 248 | median 248 |
| Persistence, ms | 1,779 | 1,896 | 2,137 | median 1,896 |
| **End to end, ms** | 2,698 | 2,616 | 2,884 | median 2,698 |
| Peak memory, MiB | 604.2 | 631.3 | 613.9 | highest 631.3 |
| Before the attempt, MiB | 119.2 | 119.2 | 119.3 | |
| Stored grouping, bytes | 41,631,744 | 41,631,744 | 41,631,744 | highest 41,631,744 |
| Ranking, first page, ms | 2.1 | 1.8 | 1.8 | median 1.8 |
| Ranking, middle page, ms | 1.6 | 1.7 | 1.5 | median 1.6 |
| Variant's cases, first page, ms | 2.3 | 1.9 | 2.3 | median 2.3 |
| Variant's cases, middle page, ms | 1.7 | 1.7 | 1.9 | median 1.7 |
| Case list, first page, ms | 1.6 | 1.5 | 1.5 | median 1.5 |
| Case list, middle page, ms | 1.5 | 1.6 | 1.6 | median 1.6 |

### Order-to-cash, 1,000,000

1,000,000 events, 863,258 steps, 137,431 cases, 17 variants, 9 activities, no
order-dependent cases. Checksum `b069f97eff4f` in all three runs.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 414 | 358 | 356 | median 358 |
| Computation, ms | 126 | 74 | 66 | median 74 |
| Checks, ms | 14 | 13 | 14 | median 14 |
| Checksum, ms | 180 | 172 | 165 | median 172 |
| Persistence, ms | 1,409 | 1,481 | 1,411 | median 1,411 |
| **End to end, ms** | 2,147 | 2,102 | 2,015 | median 2,102 |
| Peak memory, MiB | 595.1 | 599.7 | 592.9 | highest 599.7 |
| Before the attempt, MiB | 119.2 | 119.2 | 119.2 | |
| Stored grouping, bytes | 31,424,512 | 31,424,512 | 31,424,512 | highest 31,424,512 |
| Ranking, first page, ms | 1.7 | 2.0 | 1.7 | median 1.7 |
| Ranking, middle page, ms | 1.5 | 1.7 | 1.8 | median 1.7 |
| Variant's cases, first page, ms | 1.7 | 1.7 | 1.8 | median 1.7 |
| Variant's cases, middle page, ms | 2.1 | 1.7 | 1.7 | median 1.7 |
| Case list, first page, ms | 1.6 | 1.6 | 1.5 | median 1.6 |
| Case list, middle page, ms | 1.5 | 1.6 | 1.5 | median 1.5 |

### High cardinality

1,003,536 events, 1,003,536 steps, 98,040 cases, 98,039 variants, 2,000 activities, no
order-dependent cases. Checksum `327e86df6809` in all three runs. No variant holds more
than two cases, so the pages of a variant's cases return 2 rows (first) and none (middle):
they say little on this log.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 404 | 357 | 413 | median 404 |
| Computation, ms | 122 | 95 | 101 | median 101 |
| Checks, ms | 63 | 63 | 83 | median 63 |
| Checksum, ms | 317 | 342 | 342 | median 342 |
| Persistence, ms | 1,729 | 1,721 | 1,765 | median 1,729 |
| **End to end, ms** | 2,642 | 2,585 | 2,710 | median 2,642 |
| Peak memory, MiB | 590.2 | 606.4 | 598.8 | highest 606.4 |
| Before the attempt, MiB | 119.2 | 119.3 | 119.3 | |
| Stored grouping, bytes | 43,139,072 | 43,139,072 | 43,139,072 | highest 43,139,072 |
| Ranking, first page, ms | 20.7 | 21.0 | 20.5 | median 20.7 |
| Ranking, middle page, ms | 20.7 | 21.5 | 20.7 | median 20.7 |
| Variant's cases, first page, ms | 1.8 | 1.5 | 1.5 | median 1.5 |
| Variant's cases, middle page, ms | 1.7 | 1.3 | 1.3 | median 1.3 |
| Case list, first page, ms | 1.5 | 1.9 | 1.6 | median 1.6 |
| Case list, middle page, ms | 1.6 | 1.9 | 1.5 | median 1.6 |

### Dates only

1,000,000 events, 1,000,000 steps, 107,836 cases, 14,942 variants, 14 activities, 107,829
order-dependent cases. Checksum `3f972de30922` in all three runs.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 384 | 360 | 348 | median 360 |
| Computation, ms | 144 | 102 | 94 | median 102 |
| Checks, ms | 58 | 51 | 54 | median 54 |
| Checksum, ms | 200 | 197 | 212 | median 200 |
| Persistence, ms | 1,297 | 1,288 | 1,322 | median 1,297 |
| **End to end, ms** | 2,091 | 2,005 | 2,034 | median 2,034 |
| Peak memory, MiB | 597.0 | 619.5 | 628.2 | highest 628.2 |
| Before the attempt, MiB | 119.3 | 119.3 | 119.2 | |
| Stored grouping, bytes | 31,260,672 | 31,260,672 | 31,260,672 | highest 31,260,672 |
| Ranking, first page, ms | 5.5 | 5.8 | 5.2 | median 5.5 |
| Ranking, middle page, ms | 5.0 | 5.2 | 5.1 | median 5.1 |
| Variant's cases, first page, ms | 1.8 | 1.8 | 1.8 | median 1.8 |
| Variant's cases, middle page, ms | 1.9 | 1.9 | 1.8 | median 1.9 |
| Case list, first page, ms | 1.5 | 1.5 | 1.6 | median 1.5 |
| Case list, middle page, ms | 1.6 | 1.7 | 1.4 | median 1.6 |

### Long names

1,000,000 events, 1,000,000 steps, 176,920 cases, 33 variants, 8 activities, 53,283
order-dependent cases. Checksum `79e42e6a4ef3` in all three runs.

| Measure | Run 1 | Run 2 | Run 3 | Statistic |
| --- | ---: | ---: | ---: | ---: |
| Retrieval, ms | 642 | 546 | 718 | median 642 |
| Computation, ms | 158 | 180 | 151 | median 158 |
| Checks, ms | 22 | 16 | 18 | median 18 |
| Checksum, ms | 334 | 292 | 323 | median 323 |
| Persistence, ms | 1,943 | 2,064 | 2,097 | median 2,064 |
| **End to end, ms** | 3,104 | 3,105 | 3,366 | median 3,105 |
| Peak memory, MiB | 697.6 | 721.3 | 727.0 | highest 727.0 |
| Before the attempt, MiB | 111.7 | 119.3 | 119.2 | |
| Stored grouping, bytes | 82,845,696 | 82,845,696 | 82,845,696 | highest 82,845,696 |
| Ranking, first page, ms | 5.4 | 1.9 | 2.2 | median 2.2 |
| Ranking, middle page, ms | 3.8 | 1.7 | 1.7 | median 1.7 |
| Variant's cases, first page, ms | 3.9 | 1.7 | 1.9 | median 1.9 |
| Variant's cases, middle page, ms | 2.1 | 1.7 | 2.0 | median 2.0 |
| Case list, first page, ms | 1.9 | 1.4 | 1.6 | median 1.6 |
| Case list, middle page, ms | 1.7 | 1.6 | 1.6 | median 1.6 |

## Table and index sizes

Bytes, the same in every run. *Table* is the heap with its TOAST and maps.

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

`variant_grouping` holds 65,536 bytes in every log, and so does `variant_job`, which is not
part of the stored grouping. The indexes of `variant_case`, in bytes:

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
| ITSM 10,000 | 25.0 | 30.3 | 10.2 | 3.4 | 30.7 | 2.5 |
| ITSM 100,000 | 11.9 | 8.6 | 4.0 | 7.7 | 64.9 | 0.9 |
| ITSM 1,000,000 | 13.7 | 3.9 | 0.6 | 9.2 | 72.5 | 0.1 |
| Order-to-cash | 17.7 | 3.5 | 0.7 | 8.2 | 70.0 | 0.2 |
| High cardinality | 15.2 | 3.7 | 2.4 | 12.6 | 65.4 | 0.3 |
| Dates only | 18.0 | 5.1 | 2.7 | 9.8 | 64.2 | 0.3 |
| Long names | 20.7 | 5.1 | 0.5 | 9.6 | 62.6 | 0.2 |

- **Persistence dominates**, 63 to 73% from 100,000 events up, as in Phase 04.
- **The checksum** costs 3 to 342 ms (median), 3 to 13% of the attempt. It is largest, in
  time and in share, on the high-cardinality log.
- **The checks** cost 10 to 63 ms: at most 4% everywhere except the smallest log (10%,
  10 ms).

Nothing was optimised.

## Requests and pages

| Log | Request creating the job (median) | Cache hit (median of 5) | Slowest single first-page request of the ranking |
| --- | ---: | ---: | ---: |
| ITSM 10,000 | 13.5 ms | 9.2 ms | 84.7 ms |
| ITSM 100,000 | 12.6 ms | 7.8 ms | 85.6 ms |
| ITSM 1,000,000 | 19.6 ms | 7.3 ms | 76.6 ms |
| Order-to-cash | 15.4 ms | 8.8 ms | 81.1 ms |
| High cardinality | 15.4 ms | 12.1 ms | 112.3 ms |
| Dates only | 19.5 ms | 8.4 ms | 92.0 ms |
| Long names | 19.8 ms | 9.2 ms | 111.8 ms |

The last column is the first request that a freshly started server answers, so it includes
work that happens once per process. It is not the budget's statistic. Two such requests, on
the high-cardinality and long-names logs, took longer than 100 ms.

## The indexed reads

`EXPLAIN (ANALYZE, BUFFERS)` after the last run; the full plans are in the raw report.

| Log | Ranking, middle page | A variant's cases, middle page |
| --- | --- | --- |
| ITSM 10,000 to 1,000,000, long names | 0.02 to 0.03 ms; a sort of the 18 to 33 variants | 0.03 to 0.05 ms; index scan on `ix_variant_case_variant` |
| Order-to-cash | 0.03 ms; a sort of the 17 variants | 0.04 ms; index scan on `pk_variant_case` |
| High cardinality | 0.04 ms; index scan on `uq_variant_position`, 6 buffers | 0.02 ms; index scan on `ix_variant_case_variant`, no rows |
| Dates only | 0.05 ms; index scan on `uq_variant_position` | 0.04 ms; index scan on `ix_variant_case_variant` |

The planner uses the primary key for order-to-cash, whose largest variant holds 104,184 of
137,431 cases.

## The 80 percent query

`variants_for_80_percent` is a window over every variant, computed for each ranking page.

| Log | Variants | Answer | Query alone (median) |
| --- | ---: | ---: | ---: |
| ITSM 10,000 to 1,000,000, long names | 18 to 33 | 3 | 0.2 to 0.3 ms |
| Order-to-cash | 17 | 2 | 0.2 ms |
| Dates only | 14,942 | 1,445 | 3.1 ms |
| High cardinality | 98,039 | 78,431 | 18.5 ms |

It grows with the number of variants. On the high-cardinality log it is most of a ranking
page: about 21 ms, against about 2 ms on the logs with few variants.

## Deleting the dataset

One measurement per log: `EXPLAIN ANALYZE DELETE` of the dataset, rolled back, then a real
delete through the service. The delete removes the events and every other result of the
dataset, not only the grouping.

| Log | Variants | Delete, rolled back | Of which the variant triggers | Of which the cascade per variant row | Real delete |
| --- | ---: | ---: | ---: | ---: | ---: |
| ITSM 10,000 | 18 | 4 ms | 1 ms | under 1 ms | 12 ms |
| ITSM 100,000 | 23 | 25 ms | 6 ms | 1 ms | 56 ms |
| ITSM 1,000,000 | 33 | 340 ms | 39 ms | 10 ms | 381 ms |
| Order-to-cash | 17 | 302 ms | 32 ms | 4 ms | 356 ms |
| High cardinality | 98,039 | 741 ms | 462 ms | 418 ms (98,039 calls) | 846 ms |
| Dates only | 14,942 | 330 ms | 108 ms | 80 ms | 389 ms |
| Long names | 33 | 793 ms | 103 ms | 17 ms | 556 ms |

*The cascade per variant row* is `fk_variant_case_grouping_id_variant`, which fires once
for each variant. With 98,039 variants it takes 418 ms, 56% of the delete. No budget
covers deletion.

## Not measured

- Comparison, clustering, filtered ranking and the difference of two variants, and the logs
  *same steps in every possible order* and *1,000 variants of 200 steps*: T12's.
- The attempt inside a Celery worker, and two attempts at once.
- PostgreSQL's memory, disk and WAL use.
- Memory with transparent huge pages off.
- Pages under concurrent load, over a real network (the client and server share one
  container), and the web UI.
- The host's hardware is not in the raw report, which sees only the container.

## T12: comparisons, clusters and their limits

**Result: every value is inside its budget of §8, and every checksum repeats. 5,000,000
compared steps and 1,000 variants of 200 steps are confirmed on the logs below.** No result
is material, and nothing was optimised.

### Method (T12)

Run by the coordinator on 2026-12-22, in the API container with the application stopped, on
the machine and software of T7's part. Raw report: the `t12` member of
[`phase-05-variants.json`](phase-05-variants.json). `t12.environment` and
`t12.other_environments` record the calls.

| Call (`t12.parts`) | Logs | Commit |
| --- | --- | --- |
| `t12-A.json` | ITSM 1,000,000, with a grouping rerun | `7822c58` |
| `t12-B.json` | High cardinality, dates only | `3b32186` |
| `t12-C.json` | The two step limit logs | `3b32186` |
| `t12-D.json` | The four clustering budget logs | `3b32186` |

The API code is the same at both commits; the benchmark script differs by three lines, and the
other changes between them are in the web application.

- **Computations.** Each comparison and clustering is a cold attempt of the production
  pipeline in its own subprocess, three times. A time is the median of the three, memory and
  storage the highest. The three checksums of every computation are equal, and no series
  was repeated (`results[].comparison.series_count`, `results[].clustering.series_count`).
- **Pages.** First and middle page through a real `uvicorn` server, five requests each. The
  budget holds the slower of the two medians. An empty list has a first page only.
- **Comparisons** are two halves of the cases, split at the median case start
  (`results[].comparison.split_at`).
- **Checks alone and distances alone** run outside the attempt: the checks of a comparison
  once, and the distances a clustering asks for three times.
- The 1-minute load average around the attempts was between 0.69 and 2.15.
- **Part C was run twice**, because the first run had a mistyped commit label; the first run
  is not in the report. Its checksums were the same, and its comparison medians were 823 and
  1,313 ms against 902 and 1,341 ms here: a spread between two runs.

**Logs** (`results[].scenario`). ITSM, high cardinality (1,003,536 events, under a limit
raised to 2,000,000) and dates only are T7's. *Steps limit*: 142,857 cases of the same 7
steps in all 5,040 orders. *Steps limit, late*: 20,000 cases of 44 steps in one order and
then 6 in all 720 orders, so that two orders differ only near the end. In both, each half
holds orders the other half lacks. *Budget logs*: 200,000 events, 1,000 variants of 200
steps, one case each, 50 activities, in four shapes: *unlike* (nothing alike by
construction), *common* (180 steps in common), *scattered* (8 changes of one sequence),
*one step* (one change).

### Budgets (T12)

Times are `results[].comparison.end_to_end_ms` and `results[].clustering.end_to_end_ms`.

| Measure | Log | Budget | Measured | Result |
| --- | --- | ---: | ---: | --- |
| Comparison of two halves | ITSM 1,000,000 | ≤ 3 s | 0.50 s | **met** |
| Comparison of two halves | High cardinality | ≤ 8 s | 4.74 s | **met** |
| Comparison of two halves | Dates only | ≤ 20 s | 1.44 s | **met** |
| Comparison, limit used up | Steps limit | ≤ 20 s | 0.90 s | **met** |
| Comparison, limit used up | Steps limit, late | ≤ 20 s | 1.34 s | **met** |
| Clustering | ITSM 1,000,000 | ≤ 5 s | 0.02 s | **met** |
| Clustering (refusal path, see below) | High cardinality | ≤ 5 s | 0.59 s | **met** |
| Clustering, 1,000 variants of 200 steps | Budget, unlike | ≤ 60 s | 1.65 s | **met** |
| Clustering, 1,000 variants of 200 steps | Budget, common | ≤ 60 s | 2.29 s | **met** |
| Clustering, 1,000 variants of 200 steps | Budget, scattered | ≤ 60 s | 2.59 s | **met** |
| Clustering, 1,000 variants of 200 steps | Budget, one step | ≤ 60 s | 0.82 s | **met** |

**Stored pages**, budget 100 ms: the slowest list of each log, from
`results[].comparison.pages_ms` (not `filtered_ranking.*`) and
`results[].clustering.pages_ms`.

| Log | Comparison items and case lists | Clusters, members, excluded | Result |
| --- | ---: | ---: | --- |
| ITSM 1,000,000 | 13.4 ms | 3.0 ms | **met** |
| High cardinality | 8.2 ms | 4.5 ms | **met** |
| Dates only | 7.4 ms | | **met** |
| The two step limit logs | 10.6 ms | | **met** |
| The four budget logs | | 6.0 ms | **met** |

The case lists cover every side and class that the API offers, and one side narrowed to one
variant. On every log but the late step limit one, the slowest of them are empty lists.
A cluster's list of members was short on every log: 11 variants at most.

**Filtered ranking** (`results[].comparison.pages_ms`, `filtered_ranking.*`), the slower
page. The period is one half of the log.

| Log | Budget | With a period | With a first step | Result |
| --- | ---: | ---: | ---: | --- |
| ITSM 1,000,000 | ≤ 200 ms | 40.3 ms | 57.6 ms | **met** |
| High cardinality | ≤ 300 ms | 79.3 ms | 57.4 ms | **met** |
| Dates only | none | 42.7 ms | 55.4 ms | information |
| Steps limit | none | 34.1 ms | 38.4 ms | information |
| Steps limit, late | none | 8.7 ms | 11.0 ms | information |

On the high-cardinality log the five requests of a page ranged up to 161.9 ms.

**One difference** of two variants of 200 steps (`results[].difference_pages_ms`), budget
50 ms:

| Budget log | Unlike | Common | Scattered | One step |
| --- | ---: | ---: | ---: | ---: |
| Median | 6.4 ms | 6.2 ms | 6.0 ms | 7.9 ms |

**Memory**, budget 1.0 GiB: the highest peak of an attempt
(`peak_rss_mib_highest_of_all_runs` of each computation).

| Log | Comparison | Clustering |
| --- | ---: | ---: |
| ITSM 1,000,000 | 339.6 MiB | 245.2 MiB |
| High cardinality | 483.7 MiB | 259.3 MiB |
| Dates only | 385.6 MiB | |
| Steps limit | 336.4 MiB | |
| Steps limit, late | 294.3 MiB | |
| Budget, unlike | | 280.6 MiB |
| Budget, common | | 259.1 MiB |
| Budget, scattered | | 251.1 MiB |
| Budget, one step | | 261.1 MiB |

All are **met**.

**Storage** per result, with indexes (`storage_total_bytes_highest`, per table in
`storage_highest_run`). Budgets: comparison 20 MB, clustering 1 MB.

| Log | Comparison | Its rows | Clustering |
| --- | ---: | ---: | ---: |
| ITSM 1,000,000 | 0.11 MB | 33 | 0.09 MB |
| High cardinality | **17.65 MB** | 98,039 | 0.07 MB |
| Dates only | 3.24 MB | 14,942 | |
| Steps limit | 1.24 MB | 5,040 | |
| Steps limit, late | 0.27 MB | 720 | |
| Each budget log | | | 0.49 MB |

All are **met**. **The high-cardinality comparison is the closest to its budget**, at 88% of
it. It stores one row for each variant with a selected case.

### The ITSM grouping against T7

`t12.grouping_reruns`: the ITSM log of 1,000,000 events again, three runs, after T8 to T11.

| | T7 | T12 |
| --- | ---: | ---: |
| Checksum | `a1f9ab2b4b75` | `a1f9ab2b4b75` (`equals_t7`) |
| End to end, median | 2.70 s | 2.96 s |
| Peak memory, highest | 631.3 MiB | 652.1 MiB |
| Stored grouping | 41,631,744 bytes | 41,631,744 bytes |

The result is unchanged, and time and memory stay inside their budgets. The logs of the
other calls were grouped once each before their comparison
(`results[].grouping`): 3.01 s for ITSM, 2.21 s for dates only (T7: 2.03 s) and **5.30 s
for high cardinality (T7: 2.64 s)**, against a budget of 14 s. These are single attempts,
not series, and why the high-cardinality one took twice as long was not examined.

### The comparisons

`results[].comparison.result`. Cases of the two sides are given as A / B.

| | ITSM | High cardinality | Dates only | Steps limit | Steps limit, late |
| --- | ---: | ---: | ---: | ---: | ---: |
| Selected cases | 88,460 / 88,460 | 49,020 / 49,020 | 53,879 / 53,957 | 71,428 / 71,429 | 10,000 / 10,000 |
| Order-dependent cases | 26,733 / 26,550 | 0 / 0 | 53,875 / 53,954 | 0 / 0 | 0 / 0 |
| Variants in common | 27 | 0 | 49 | 0 | 0 |
| Variants on one side only | 6 | 98,039 | 1 | 283 | 277 |
| Undetermined variants | 0 | 0 | 14,892 | 0 | 0 |
| Not checked variants | 0 | 0 | 0 | 4,757 | 443 |
| Unsure common variants | 0 | 0 | 49 | 0 | 0 |

**Dates only:** 14,892 variants are undetermined (22,880 / 53,863 cases), none is not
checked, and all 49 common variants are unsure (30,999 / 93 cases). The log splits its
cases at a midnight; on this log the comparison can name one variant as on one side only.

**The step limit logs:** *not checked* means that the limit was reached before the variant
was decided (ADR-0041). It says nothing about whether the other side has its order. The
comparison states that the limit was reached. Not checked are 4,757 of 5,040 variants
(67,165 / 67,485 cases) and 443 of 720 (6,108 / 6,136 cases). The other variants were
decided as on one side only.

**Compared steps** (`results[].comparison.checks_alone`, one run each):

| Log | Compared steps | Limit reached | Time of the checks | Per step | Steps per second |
| --- | ---: | --- | ---: | ---: | ---: |
| Dates only | 290,707 | no | 75.1 ms | 0.26 µs | 3.9 million |
| Steps limit | 4,999,995 | yes | 427.9 ms | 0.09 µs | 11.7 million |
| Steps limit, late | 5,000,000 | yes | 1,233.2 ms | 0.25 µs | 4.1 million |

ITSM and high cardinality compare no steps: their variants are decided by counts and by
forms that have no candidate.

### The clusterings

**Budget logs** (`results[].clustering.distances_alone` and `.result`). All 1,000 variants
(1,000 cases) take part.

| Shape | Distances asked | Distances alone | Attempt |
| --- | ---: | ---: | ---: |
| Unlike | 499,500 | 1.92 s | 1.65 s |
| Common | 499,500 | 2.15 s | 2.29 s |
| Scattered | 499,500 | 2.47 s | 2.59 s |
| One step | 131,146 | 0.66 s | 0.82 s |

499,500 is every pair of 1,000 variants; the one-step shape needs fewer. The distances
alone are a separate measurement, so they can be above the attempt they belong to. In
planning, 42 s were measured for the distances; T9 changed how they are computed.

**ITSM:** all 33 variants take part, with 230 distances.

**High cardinality: no variant takes part, so this run measures the refusal path, not
clustering work.** Nearly every variant has one case. The smallest case count that leaves
at most 1,000 variants is 2 (`min_cases`), which leaves 98,038 variants out as too rare and
one variant of 2 cases, reported as alone. The clustering is `too_many_distinct`, asks no
distance and takes 0.59 s, 90% of it retrieval.

### Where the time goes (T12)

Each stage's share of the attempt in percent (`stage_share_percent`).

| Computation | Log | Retrieval | Computation | Checks of the result | Checksum | Persistence |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Comparison | ITSM | 88.5 | 5.3 | 3.7 | 0.0 | 1.6 |
| Comparison | High cardinality | 15.7 | 61.4 | 1.4 | 3.3 | 16.2 |
| Comparison | Dates only | 43.8 | 44.2 | 2.3 | 1.5 | 7.8 |
| Comparison | Steps limit | 18.6 | 70.8 | 2.3 | 0.8 | 4.1 |
| Comparison | Steps limit, late | 1.9 | 95.7 | 1.2 | 0.1 | 0.8 |
| Clustering | ITSM | 27.8 | 22.2 | 5.6 | 0.0 | 31.6 |
| Clustering | High cardinality | 90.5 | 1.4 | 7.2 | 0.0 | 0.3 |
| Clustering | Budget logs | 0.9 to 3.1 | 89.0 to 97.6 | 0.2 to 3.6 | 0.2 to 0.5 | 1.0 to 3.3 |

*Computation* holds the order checks of a comparison and the distances of a clustering.

**Reads** (`results[].comparison.explain`, `EXPLAIN (ANALYZE, BUFFERS)`, not through the
API). The filtered ranking reads every case of the grouping in a sequential scan; the
statement took 7 to 90 ms. A page of side A's cases used `pk_variant_case` in under 0.1 ms,
except on the late step limit log, where a sequential scan of its 20,000 cases took about
1 ms.

### The two limits

- **5,000,000 compared steps: confirmed.** Two logs use it up, and their comparisons take
  0.90 and 1.34 s of 20 s.
- **1,000 variants of 200 steps: confirmed.** The four shapes take 0.82 to 2.59 s of 60 s,
  peak at 280.6 MiB at most and store 0.49 MB of 1 MB, and a difference takes at most
  7.9 ms of 50 ms.

Both hold for these synthetic logs on this machine.

### Not measured (T12)

- Comparisons or clusterings at once, the attempt inside a Celery worker, and pages under
  concurrent load.
- Other hardware, and more than one million events (high cardinality's 1,003,536 aside).
- Clustering of a log with more than 33 variants and fewer than 1,000, and of a large log
  whose frequent variants take part.
- A comparison that both stores many rows and uses up the limit, or stores many rows of
  variants that are undetermined.
- A full page of a cluster's members: the largest cluster that was listed has 11. Clusters
  and members were requested at one step only, not at two or three.
- In the comparisons of two halves, a filled list of the cases on both sides, on neither,
  borderline or without a completed activity; and a filled list of variants left out as too
  long. These lists were empty.
- The filtered ranking with a last step, or with a period and a step together.
- Deletion of stored comparisons and clusterings, PostgreSQL's memory, disk and WAL use,
  and the web UI.
