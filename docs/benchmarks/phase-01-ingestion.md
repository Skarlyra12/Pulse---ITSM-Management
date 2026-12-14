# Ingestion baseline (Phase 01)

A **baseline**, not a target. It records what the Phase 01 pipeline does today so that
later changes can be measured against it.

## Method

`scripts/benchmark_ingestion.py` (run 2026-12-14):

1. Generates a synthetic IT Service Management log as CSV (`pulse.synthetic`, seed equal
   to the requested size). The event counts are what the generator produced, slightly
   below the requested round numbers.
2. Creates and migrates a throwaway PostgreSQL database for each size.
3. Runs the production `IngestionPipeline` in a fresh subprocess, so peak memory belongs
   to one import. The whole pipeline is measured: format detection, CSV parsing,
   normalisation, the Polars quality report, COPY loading in 50,000-row batches, and
   publication with its consistency check. Celery and the HTTP upload are outside the
   measurement.
4. Wall time from `time.perf_counter`; peak resident memory from `getrusage`.

## Results

| Events | File | Wall time | Throughput | Peak RSS | RSS before the import |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 9,931 | 0.8 MiB | 0.32 s | 30,832 events/s | 149 MiB | 118 MiB |
| 99,144 | 7.6 MiB | 1.94 s | 51,191 events/s | 240 MiB | 125 MiB |
| 991,640 | 75.5 MiB | 16.94 s | 58,544 events/s | 702 MiB | 193 MiB |

"RSS before" is the process after imports and job creation: the Python interpreter,
Polars, SQLAlchemy, and (for the largest file) the source read once to compute its
checksum.

### Two imports at once

`--parallel 2` runs two imports of the same file at the same time, each in its own
process, into one database: the shape of the default worker concurrency of 2.

| Events per import | Wall time for both | Throughput per import | Peak RSS per import | Sum of peaks |
| ---: | ---: | ---: | ---: | ---: |
| 99,144 | 3.04 s | 38,359 to 39,222 events/s | 237 to 238 MiB | 474 MiB |
| 991,640 | 34.45 s | 29,641 to 32,164 events/s | 702 to 706 MiB | 1,408 MiB |

Each process's peak matches a single import, so memory adds up with concurrency.
Throughput does not: two 1M-event imports together took twice as long as one alone,
because both write to the same PostgreSQL. Both received distinct versions (1 and 2).
[The worker resource budget](../operations/resource-budget.md) uses these figures.

Phase 02 added an index on `event` for provenance; imports are slower since then (1M
events: 23.15 s). See [the discovery baseline](phase-02-discovery.md#effect-on-ingestion).

## Environment

| | |
| --- | --- |
| Machine | Apple M5, 10 logical CPUs, 16 GiB RAM |
| OS | Darwin 27.2.0 (arm64) |
| Python | 3.12.16 |
| Polars | 2.2.0 |
| PostgreSQL | 18.7, in Docker (Compose service) on the same host |

Single run per size, on a developer laptop with other applications open. Expect
variation of roughly ±15% between runs. Numbers on Linux servers, with PostgreSQL on
dedicated storage, will differ.

## Observations

- **Throughput rises with size** (31k to 59k events/s), because fixed costs (process
  start, database setup, the first COPY) amortise.
- **Memory grows with the number of events**, about 0.5 KiB per accepted event above the
  baseline. Validated events are kept in a Polars frame until loading, so the quality
  report can be computed and a strict import can be refused before anything is written.
  The record limit (`PULSE_MAX_RECORDS`, default 2,000,000) bounds the worst case at
  roughly 1.2 GiB. If larger logs are needed, two changes would make memory constant:
  stream validated batches into the staging dataset while validating, and compute the
  report in PostgreSQL or from Parquet snapshots. Either belongs in a future ADR, with
  measurements.
- No regression gate exists yet. Phase 09 (UX, performance and accessibility) turns this
  baseline into budgets.

## Reproduce

```sh
make services
uv run --project apps/api python scripts/benchmark_ingestion.py --sizes 10000 100000 1000000
uv run --project apps/api python scripts/benchmark_ingestion.py --sizes 100000 1000000 --parallel 2
```
