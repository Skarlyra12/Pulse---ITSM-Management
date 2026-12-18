# ADR-0031: Distribution statistics and bottleneck indicators

- Status: Accepted with qualifications (architectural review 04, 2026-12-18)
- Date: 2026-12-14

## Context

Durations are skewed: a few cases take far longer than the rest. A mean alone misleads,
and quantiles have several published definitions that give different values for the same
data. A ranking of "bottlenecks" invites the reader to conclude that a high-ranked
transition causes delay, which the events cannot show.

## Decision

**Statistics** of every distribution:

- `count`, values equal to 0, `min`, `max`;
- the **median**, **p90** and **p95**;
- the **mean**;
- the **total** (sum);
- a **histogram**.

They are computed in exact integer arithmetic:

- *Quantiles:* Hyndman and Fan's definition 7, the linear interpolation that R, NumPy and
  Polars use by default. For sorted values x[0..n-1] and probability p,
  h = (n-1)p, and q = x[⌊h⌋] + (h - ⌊h⌋)(x[⌊h⌋+1] - x[⌊h⌋]). The median is q(1/2).
- *Rounding* to the microsecond is half to even, for quantiles and the mean.
- *Sums* use 128-bit integers. The API sends sums as decimal strings, because they can
  exceed 2^53.
- *Histogram bins* are fixed for every distribution, so any two compare bin by bin:
  under 1 s; 1 s to 1 min; 1 to 10 min; 10 min to 1 h; 1 to 8 h; 8 h to 1 d; 1 to 7 d;
  7 to 30 d; 30 d or more.

A distribution of no values does not exist: it is absent, never zeros.

The **median** is the default temporal statistic wherever one figure stands for a
distribution: on the drawing, in tables, and in rankings.

**Bottleneck indicators** rank model transitions by a stated statistic of their elapsed
time (ADR-0028):

- *Statistic:* median (default), p90, p95, mean, or the total, where the most case time
  passed.
- *Minimum samples:* transitions with fewer pairs than `min_samples` (default 5, set by the
  reader) are left out and counted, so a single slow pair cannot lead the list.
- *Order:* the statistic, highest first; then more pairs first; then the model's canonical
  order. The order is total, so the list is deterministic.
- *Ties:* equal values share a competition rank (1, 2, 2, 4) and are marked as tied.
- *Coverage:* each item carries its pair count. The ranking reports how many transitions
  it covers and how many it left out.

A ranking is a **derived view** of stored statistics, computed on request in SQL, and never
stored. The engine holds the same rule as a pure function, and a test compares the two for
every statistic and several sample minimums.

**Interpretation.** Every ranking carries the same statement: observed elapsed time
between consecutive events, where cases were seen to spend time. It is not a cause. A long
transition does not show which activity, team or decision delayed it. The interface uses
no red, amber or green severity, and never colour alone: the value is always written.

## Alternatives considered

- **Nearest-rank quantiles.** They are simpler and always an observed value, but jump with
  small samples. Definition 7 is what analysts' tools report by default, so values can be
  checked against them. Chosen for that.
- **Floating-point statistics.** Results would differ across platforms in the last digits,
  and checksums with them. Rejected.
- **A composite "bottleneck score"** (median × frequency, or weighted). It hides its
  assumptions in a weight. The *total* statistic covers the "where does time accumulate"
  question openly. Rejected.

## Consequences

- Every figure can be recomputed by hand from the provenance pages. The hand-calculated
  fixtures (`datasets/synthetic/analytics-fixtures`) do this.
- A ranking changes with its parameters; the response echoes them.

## Review 04 qualifications (2026-12-18)

Accepted at the [final architectural review of Phase 04](../engineering/ai-engineering/readiness/phase-04-review.md) with these
qualifications. Backlog entries are in the [technical backlog](../engineering/technical-backlog.md).

- The exact quantile arithmetic assumes values below about 4.6 × 10^17 µs before
  scaling. Real timestamps respect the bound, but the code does not document it, and
  the large-value test asserts only the total and the mean (TB-12, TB-16).
- The web bottleneck list shows the top 10 without saying so (TB-09).
