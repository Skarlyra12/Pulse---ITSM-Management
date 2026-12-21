# Analytics fixtures

Small event logs whose temporal metrics were **calculated by hand**, written in
`expected.json` before the engine ran on them. They are the ground truth for the analytics
engine (`apps/api/tests/unit/test_analytics_engine.py`) and are imported through the real
pipeline in the integration tests (`apps/api/tests/integration/test_analytics.py`).

| Fixture | Covers |
| --- | --- |
| `linear-completed` | Linear completed cases: throughput, spans, elapsed time per transition |
| `completeness` | Open cases, single-event cases, ties at the last and first instant, a missing start, an end activity only started; three completion policies |
| `lifecycle-pairs` | Start and complete pairs, repeated executions, waiting, a complete written before its start at the same instant, events without lifecycle |
| `lifecycle-ties` | Back-to-back executions with a complete and the next start at the same instant, with and without resources; a complete written before its start |
| `lifecycle-gaps` | Missing starts and completes, overlapping executions with and without resources, different resources, a suspension, an activity never started; both resource policies |
| `tie-at-end` | An end activity's start and complete at the case's last instant (ADR-0038): written in either order, beside another activity's complete, after an earlier start, by two resources, a start alone, a start activity's tie at the first instant, a suspension, a back-to-back execution, overlapping starts; both resource policies, with and without a start activity |
| `tie-order` | Several completes of the end activity at the case's last instant, whose source order is not evidence (ADR-0038, E11 to E17): by the start's resource, another or none, in both written orders, with two starts, after an earlier start; both resource policies |
| `rework-and-ties` | Repeated activities, rework counts, equal timestamps, a duplicate-looking event |
| `outliers-and-precision` | One-microsecond and 400-day durations: interpolation, half-even rounding, exact sums, the last histogram bin |

`events.csv` has the columns `case_id,activity,timestamp` and, where the fixture needs
them, `lifecycle` and `resource`; the source sequence is the row number. `expected.json`
gives the projection used to discover the model and one or more `runs`, each with its
configuration and the values it must produce:

* durations in whole **microseconds**; `3,600,000,000` is one hour;
* a distribution as `count`, `zero`, `min`, `max`, `median`, `mean`, `p90`, `p95`,
  `total` and `histogram` (counts in the bins of ADR-0031);
* quantiles by linear interpolation between the closest ranks (Hyndman and Fan,
  definition 7), rounded half to even; for example the median of 1,500,000 and 2,000,003
  is 1,750,001.5, written 1,750,002.

Only the keys stated are checked, so each fixture states what it is about. Every value
can be checked with the CSV and a calculator.
