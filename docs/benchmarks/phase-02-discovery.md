# Discovery baseline (Phase 02)

A **baseline**, not a target. It records what the Phase 02 directly-follows graph
discovery does today, stage by stage, so that later changes can be measured against it.

## Method

`scripts/benchmark_discovery.py` (run 2026-12-14):

1. Generates a synthetic log as CSV (`pulse.synthetic`, seed equal to the requested size)
   and imports it into a throwaway, migrated database with the production ingestion
   pipeline. The import is not measured here.
2. Requests discovery through the service, as the API does (default projection,
   `activity_lifecycle`), and runs **one cold attempt** of the production
   `DiscoveryPipeline` in a fresh subprocess, so peak memory belongs to that attempt.
   The pipeline records each stage itself:
   - *retrieval*: `COPY … TO STDOUT` into a Polars frame;
   - *ordering*: the canonical sort;
   - *algorithm*: projection, boundaries and aggregation;
   - *serialization*: the canonical form and its SHA-256;
   - *persistence*: the model, its activities and transitions, via `COPY`.
3. Requests the same model again: a **cache hit**, answered from the stored model.
4. Times the first page (100 rows) of each provenance query, for the most and the least
   frequent activity and transition.

Two logs: the IT Service Management scenario (8 activities), and the high-cardinality
stress scenario (random walks over 2,000 activities, each followed by one of 40
neighbours).

## Results: one attempt

| Log | Events | Cases | Activities | Transitions | Retrieval | Ordering | Algorithm | Serialization | Persistence | End to end | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ITSM | 9,931 | 1,755 | 8 | 12 | 8 ms | 1 ms | 2 ms | 0 ms | 5 ms | 43 ms | 151 MiB |
| ITSM | 99,144 | 17,544 | 8 | 12 | 71 ms | 2 ms | 6 ms | 0 ms | 5 ms | 121 ms | 198 MiB |
| ITSM | 991,640 | 175,439 | 8 | 12 | 441 ms | 41 ms | 80 ms | 0 ms | 6 ms | 606 ms | 587 MiB |
| High cardinality | 1,003,536 | 98,040 | 2,000 | 80,000 | 385 ms | 25 ms | 596 ms | 148 ms | 1,427 ms | 2,706 ms | 573 MiB |

*End to end* is the whole attempt: claim, checks, every stage, the invariant checks and
the publication transaction. Each process starts at about 120 MiB resident (interpreter,
Polars, SQLAlchemy). Stage times under 1 ms are shown as 0.

## Results: requests

| Log | Events | Request creating the job | Request answered from the stored model |
| --- | ---: | ---: | ---: |
| ITSM | 9,931 | 18.8 ms | 14.3 ms |
| ITSM | 99,144 | 21.5 ms | 13.8 ms |
| ITSM | 991,640 | 32.8 ms | 16.8 ms |
| High cardinality | 1,003,536 | 29.4 ms | 22.3 ms |

A cold model costs the request plus one attempt (above). A cache hit costs only the
request: it never reads events.

## Results: provenance, first page of 100

| Log | Activity events (most / least frequent) | Activity cases | Transition pairs | Transition cases |
| --- | ---: | ---: | ---: | ---: |
| ITSM, 9,931 | 5.0 / 2.9 ms | 2.8 / 2.5 ms | 5.2 / 4.6 ms | 3.8 / 4.5 ms |
| ITSM, 99,144 | 4.9 / 2.8 ms | 2.6 / 2.3 ms | 5.5 / 7.0 ms | 4.8 / 5.4 ms |
| ITSM, 991,640 | 6.6 / 3.4 ms | 2.8 / 2.6 ms | 6.4 / 18.7 ms | 4.3 / 7.0 ms |
| High cardinality, 1,003,536 | 6.6 / 4.1 ms | 2.8 / 2.5 ms | 16.2 / 11.5 ms | 6.5 / 4.9 ms |

Times include opening a session and the statement-timeout setting. Each is a single
measurement.

## Adversarial provenance

Added at review 02 (finding F-09). `scripts/benchmark_provenance.py` builds a log made to
stress transition evidence: 50,000 cases of `A ×8 → B → C` (400,000 events of `A`, 50,000
each of `B` and `C`), plus one case, last in case order, containing the only `A → Z` and
`A → C` pairs. For each transition it times the first page (100 rows) through the
service three times, and records `EXPLAIN (ANALYZE, BUFFERS)` for each formulation.

**Production service, first page (three runs):**

| Transition | Before (scan from the source) | After (scan from the rarer end) |
| --- | ---: | ---: |
| `A → A`, frequent | 15 / 5 / 4 ms | 15 / 5 / 4 ms |
| `A → Z`, rare, rare target | 514 / 474 / 451 ms | 7 / 7 / 4 ms |
| `A → C`, rare, both ends frequent | 425 / 441 / 488 ms | 108 / 80 / 68 ms |

**Execution plans** (execution time and shared buffers hit, one run):

| Transition | Scan from source | Scan from target | Scan from target, covering index |
| --- | ---: | ---: | ---: |
| `A → A` | 0.3 ms, 462 | 0.2 ms, 455 | 0.2 ms, 355 |
| `A → Z` | 592 ms, 1,601,866 | 0.0 ms, 9 | 0.1 ms, 7 |
| `A → C` | 503 ms, 1,601,863 | 72.0 ms, 201,859 | 72.8 ms, 150,421 |

The covering index (`INCLUDE (activity)` on the trace-order index) reads a quarter fewer
buffers but is not faster, so it was not adopted: it would only slow imports. The
remaining worst case is a rare transition between two frequent activities, bounded by the
rarer end's event count and by the statement timeout
([ADR-0020](../adr/0020-provenance-and-drill-down.md)).

## Effect on ingestion

The provenance index `ix_event_activity` is maintained on every import. The ingestion
baseline, re-run after this phase on the same machine:

| Events | Phase 01 | Phase 02 | Change |
| ---: | ---: | ---: | ---: |
| 9,931 | 0.32 s | 0.25 s | within noise |
| 99,144 | 1.94 s | 2.13 s | +10% |
| 991,640 | 16.94 s | 23.15 s | +37% |

At a million events the index costs about six seconds of import time. That is the price
of indexed provenance ([ADR-0020](../adr/0020-provenance-and-drill-down.md)), and it is
paid once per dataset.

## Environment

| | |
| --- | --- |
| Machine | Apple M5, 10 logical CPUs, 16 GiB RAM |
| OS | Darwin 27.2.0 (arm64) |
| Python | 3.12.16 |
| Polars | 2.2.0 |
| PostgreSQL | 18.7, in Docker (Compose service) on the same host |

Single run per size, on a developer laptop with other applications open. Expect
variation of roughly ±15% between runs.

## Observations

- **Retrieval dominates ordinary logs.** At a million ITSM events, moving the events out
  of PostgreSQL takes 73% of the attempt; ordering and the algorithm together take 20%.
- **Graph size drives the rest.** With 2,000 activities and 80,000 transitions, the
  algorithm (distinct-case counts over 80,000 edge groups) and persistence (82,000 rows)
  dominate. Persistence went from 2.05 s to 1.43 s when it moved from batched `INSERT`s
  to `COPY`. Where the remaining time goes inside PostgreSQL has not been profiled.
- **Memory is linear in events:** about 0.48 KiB per event above the process base at
  a million events, in both logs. The frame, the CSV buffer and the ordered copy are
  held together during the attempt. The [resource budget](../operations/resource-budget.md)
  uses these figures.
- **Provenance stays in milliseconds** for the first page in every case measured. The
  slowest, 18.7 ms, is a rare transition out of a frequent activity, as
  [ADR-0020](../adr/0020-provenance-and-drill-down.md) predicts.
- No regression gate exists yet; Phase 09 turns these baselines into budgets.

## Reproduce

```sh
make services
uv run --project apps/api python scripts/benchmark_discovery.py
uv run --project apps/api python scripts/benchmark_discovery.py --only high-cardinality:1000000
uv run --project apps/api python scripts/benchmark_provenance.py
```
