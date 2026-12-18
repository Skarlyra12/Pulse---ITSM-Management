# Analytics baseline (Phase 04)

A **baseline**, not a target. It records what Phase 04's process analytics costs today,
stage by stage, so that later changes can be measured against it.

## Method

`scripts/benchmark_analytics.py` (run 2026-12-14; raw report:
[`phase-04-analytics.json`](phase-04-analytics.json)):

1. Generates each log and imports it into a throwaway, migrated database with the
   production pipeline, then discovers its model. None of this is measured.
2. Requests analytics through the service, as the API does. It then runs **one cold
   attempt** of the production `AnalyticsPipeline` in a fresh subprocess, so peak memory
   belongs to that attempt. The pipeline records each stage itself:
   - *retrieval*: `COPY … TO STDOUT` of the events with their IDs and resources;
   - *ordering*: the canonical sort;
   - *computation*: the observations (adjacent pairs mapped to model transitions, one row
     per case with its status, rework, lifecycle pairing and waiting time);
   - *aggregation*: every distribution and the summary;
   - *serialization*: the canonical form and its checksum over every observation row;
   - *persistence*: the result and its tables via `COPY`, in one transaction.
3. Repeats step 2 **three times**, deleting the result in between, and reports the median
   and range. Each rerun must reproduce the checksum, and did.
4. Requests the same analytics again five times: a **cache hit**, answered from the stored
   result.
5. Times the first page (100 rows) of each provenance list, and fetches the overlay of
   the complete view through the HTTP API.

Machine: Apple M5 (10 cores), 16 GiB, macOS 27.2; Python 3.12.16, Polars 2.2.0;
PostgreSQL 18.7 in Docker on the same host.

Logs:

- *ITSM* at 10k, 100k and 1M events: no lifecycle, so no processing time.
- *Order-to-Cash* at 1M events: "Pick goods" has start and complete events, so 134,460
  executions are paired.
- *High cardinality*: 2,000 activities and 80,000 transitions, so 80,000 distributions.
  It has 1,003,536 events, over the 1,000,000 default, so the benchmark raises the limit.
- *Adversarial*, 188,084 events (200,000 requested, in cases of about 20): the engine's
  worst case by construction. Cases share a
  few instants, starts and completes overlap in clusters, resources are missing or mixed,
  there are duplicates, and spans range from microseconds to ten years. Of its 178,084
  start and complete events, 16,992 executions pair, 77,182 events are ambiguous, 59,321
  completes have no start and 7,597 starts no complete. It was rerun after the lifecycle
  tie fix; the other logs have no such ties.

## Results: one attempt (median of three)

| Log | Events | Cases | Retrieval | Ordering | Computation | Aggregation | Serialization | Persistence | End to end (range) | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ITSM | 9,931 | 1,755 | 9 ms | 1 ms | 8 ms | 18 ms | 3 ms | 40 ms | 101 ms (95–147) | 180 MiB |
| ITSM | 99,144 | 17,544 | 74 ms | 3 ms | 27 ms | 38 ms | 29 ms | 313 ms | 498 ms (497–514) | 296 MiB |
| ITSM | 991,640 | 175,439 | 949 ms | 47 ms | 237 ms | 363 ms | 351 ms | 3,836 ms | 5,813 ms (5,647–6,813) | 1,002 MiB |
| Order-to-Cash | 983,314 | 135,136 | 1,258 ms | 87 ms | 1,068 ms | 601 ms | 660 ms | 4,816 ms | 8,474 ms (6,758–9,439) | 944 MiB |
| High cardinality | 1,003,536 | 98,040 | 1,327 ms | 70 ms | 711 ms | 2,019 ms | 1,131 ms | 6,108 ms | 13,735 ms (10,357–18,522) | 856 MiB |
| Adversarial | 188,084 | 10,000 | 157 ms | 7 ms | 361 ms | 50 ms | 305 ms | 2,802 ms | 3,603 ms (3,306–3,971) | 457 MiB |

*End to end* is the whole attempt from claim to completion. Each process starts at about
120 MiB resident. Stage times under 1 ms show as 1.

## Results: requests, overlays and provenance

| Log | Events | Request creating the job | Cache hit (5 requests) | Overlay of the complete view | Overlay payload (raw / gzip) |
| --- | ---: | ---: | ---: | ---: | ---: |
| ITSM | 9,931 | 24.7 ms | 14.3 ms | 6.7 ms | 7,458 / 1,803 B |
| ITSM | 99,144 | 18.7 ms | 14.9 ms | 4.9 ms | 7,539 / 1,849 B |
| ITSM | 991,640 | 22.8 ms | 17.1 ms | 7.4 ms | 7,621 / 1,878 B |
| Order-to-Cash | 983,314 | 23.7 ms | 19.3 ms | 6.7 ms | 9,687 / 2,067 B |
| High cardinality | 1,003,536 | 63.2 ms | 29.7 ms | **422** in 378.4 ms | 661 / 389 B |
| Adversarial | 188,084 | 21.3 ms | 14.3 ms | 5.9 ms | 32,767 / 7,086 B |

First page (100 rows) of each provenance list, in milliseconds:

| Log | Cases by ID | Cases, longest first | Executions of the busiest activity | Rework cases | Pairs, most frequent transition | Pairs, least frequent transition | Ranking, median, top 20 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ITSM 9,931 | 2.7 | 2.1 | – | 4.0 | 8.6 | 14.9 | 4.8 |
| ITSM 99,144 | 2.2 | 2.1 | – | 3.4 | 6.9 | 6.5 | 4.9 |
| ITSM 991,640 | 3.8 | 4.3 | – | 7.5 | 665.2 | 89.5 | 10.4 |
| Order-to-Cash 983,314 | 4.0 | 6.5 | 8.8 | 3.3 | 829.1 | 25.8 | 10.0 |
| High cardinality 1,003,536 | 4.6 | 6.3 | – | – | 89.3 | 68.8 | 234.7 |
| Adversarial 188,084 | 4.5 | 2.6 | 27.5 | 3.3 | 9.2 | 62.6 | 10.4 |

## Reading the baseline

**Persistence dominates.** At 1M events it is 66% of the attempt for ITSM, 57% for
Order-to-Cash and 44% for the high-cardinality log. Every case and every lifecycle
observation is stored, so that each figure has its evidence (ADR-0032). For ITSM that is
175,439 case rows; for Order-to-Cash, 135,136 case rows and 134,460 executions. The
adversarial log stores 10,000 cases, but 161,092 execution rows, most of them unpaired
events. Making that faster is the first optimisation to measure. One option is to load
`analytics_case` before building its two secondary indexes. Executions are already
stored only for lifecycle-recorded activities.

**Aggregation scales with distributions, not events.** 80,000 transition distributions
cost 2.0 s on the high-cardinality log. The same number of events in eight transitions
cost 0.36 s. Each group sorts its values once for the quantiles.

**Lifecycle pairing** is the computation stage's largest part where lifecycle exists:
1,068 ms with 134,460 paired executions, against 237 ms for ITSM, which has none. It is a
Python loop over the start and complete events of the recorded activities only.

**Memory** is about 0.9 KiB per event above the base, twice a discovery attempt. It sets
the default limit of 1,000,000 events ([resource budget](../operations/resource-budget.md)).

**Requests are cheap.** Answering an identical request from the stored result takes
14–30 ms. Overlays of drawable views take under 8 ms and send 2–7 KB gzipped. The
high-cardinality model's complete view is refused in 378 ms, exactly as the graph view
refuses it (ADR-0027): the cost is computing the view. Provenance pages take a few
milliseconds. The exceptions are the event pairs of a very frequent transition (665–829
ms, discovery's own provenance, ADR-0020), and the median ranking over 80,000 transitions
(235 ms, a window function over every candidate).

## The explorer under the time measure

`tests/e2e/benchmarks/rendering.bench.ts` (Phase 03), with `PULSE_BENCH_MEASURE=time`.
It ran on the production build with the default budgets, three runs per measure, on the
Phase 03 tiers. Raw records: [`phase-04-rendering.jsonl`](phase-04-rendering.jsonl).
Under *time*, each tier has an analytics result, and the explorer opens on it. *Times on
screen* is the moment the overlay of the view is applied (a performance mark).

| Tier | Ready, frequency | Ready, time | Times on screen | Longest task until ready (both) | Peak JS heap (frequency / time) | Overlay endpoint | Overlay payload (gzip) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ITSM 8 / 12 | 222 ms | 232 ms | 93 ms | none | 8.7 / 8.0 MB | 6 ms | 1,677 B |
| Staged 100 / 540 | 297 ms | 323 ms | 122 ms | none | 15.4 / 16.1 MB | 13 ms | 19,501 B |
| Staged 300 / 1,350 | 515 ms | 530 ms | 158 ms | 53 / 52 ms | 26.2 / 27.5 MB | 37 ms | 49,284 B |
| Staged 500 / 2,250 | refused | refused | | | | **422** in 9 ms | 389 B |
| Stress 2,000 / 79,998 | refused | refused | | | | **422** in 237 ms | 392 B |

Medians of three runs.

- The overlay arrives while the layout runs, so the first painted frame already carries the
  times. No long task follows the render under either measure.
- Readiness moves by 10 to 26 ms, within the spread of the runs (frequency 203–467 ms on
  the smallest tier).
- The overlay endpoint takes 6–37 ms, about two to three and a half times the view's own
  (3–11 ms in Phase 03). It computes the same view, then reads the metrics of its
  elements. Its gzipped payload is of the same order as the view's: larger on the smallest
  tier (1.7 KB against 1.2 KB), smaller on the others (19.5 KB against 21.3 KB, and
  49.3 KB against 57.6 KB).
- Selecting an activity and zooming are unchanged: selection 11–32 ms; the 95th percentile
  of frame intervals while zooming and panning 16.7–16.8 ms.
- Views over the budget are refused by both endpoints in the same way.
