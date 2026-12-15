"""Distribution statistics over durations in whole microseconds (ADR-0031).

Exact integer arithmetic throughout, no floating point:

* **Quantiles** follow Hyndman and Fan's definition 7, the linear interpolation that R,
  NumPy and Polars use by default. For the sorted values x[0..n-1] and a probability p,
  h = (n - 1) p, and the quantile is x[⌊h⌋] + (h - ⌊h⌋)(x[⌊h⌋ + 1] - x[⌊h⌋]). The median
  is the quantile at 1/2: the middle value, or the midpoint of the two middle values.
* **Rounding** to a whole microsecond is half to even, for the quantiles and the mean.
* **Totals** are summed in 128-bit integers, so no sum overflows. The mean is the total
  divided by the count.
* **Histograms** count values in fixed bins (``HISTOGRAM_EDGES``), the same for every
  distribution, so two distributions can be compared bin by bin.

A distribution of no values does not exist: it is ``None``, never zeros.
"""

from dataclasses import dataclass
from itertools import pairwise
from typing import Any

import polars as pl

from pulse.modules.analytics.engine.config import HISTOGRAM_EDGES

# Probabilities as fractions (numerator, denominator), so h is computed exactly.
QUANTILES: dict[str, tuple[int, int]] = {"median": (1, 2), "p90": (9, 10), "p95": (19, 20)}


@dataclass(frozen=True)
class Distribution:
    count: int
    zero: int  # values equal to 0 (events at the same instant)
    minimum: int
    maximum: int
    median: int
    mean: int
    p90: int
    p95: int
    total: int  # may exceed 64 bits
    histogram: tuple[int, ...]

    def canonical(self) -> dict[str, Any]:
        return {
            "count": self.count,
            "zero": self.zero,
            "min": self.minimum,
            "max": self.maximum,
            "median": self.median,
            "mean": self.mean,
            "p90": self.p90,
            "p95": self.p95,
            "total": self.total,
            "histogram": list(self.histogram),
        }

    def value(self, statistic: str) -> int:
        return {
            "median": self.median,
            "p90": self.p90,
            "p95": self.p95,
            "mean": self.mean,
            "total": self.total,
            "max": self.maximum,
        }[statistic]


@dataclass(frozen=True)
class Metric:
    """One measure over a population, with what was left out of it and why.

    ``considered`` observations were looked at; ``eligible`` of them carry a value and
    make the distribution; ``excluded`` counts the rest by reason. ``ambiguous`` is one of
    those reasons, kept apart because it means the events could not be interpreted, not
    that a value is missing. When ``available`` is false the measure cannot be computed
    from these events at all, and ``reason`` says why.
    """

    available: bool
    reason: str | None
    considered: int
    eligible: int
    excluded: dict[str, int]
    distribution: Distribution | None

    @classmethod
    def unavailable(cls, reason: str, considered: int = 0) -> "Metric":
        return cls(False, reason, considered, 0, {}, None)

    def canonical(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "reason": self.reason,
            "considered": self.considered,
            "eligible": self.eligible,
            "excluded": dict(sorted(self.excluded.items())),
            "distribution": None if self.distribution is None else self.distribution.canonical(),
        }


def _round_half_even(numerator: pl.Expr, denominator: int) -> pl.Expr:
    """numerator / denominator, both non-negative 64-bit integers, rounded half to even."""
    quotient = numerator // denominator
    twice_remainder = (numerator - quotient * denominator) * 2
    up = (twice_remainder > denominator) | ((twice_remainder == denominator) & (quotient % 2 == 1))
    return quotient + up.cast(pl.Int64)


def _quantile(column: str, numerator: int, denominator: int) -> pl.Expr:
    n = pl.len().cast(pl.Int64)
    h = (n - 1) * numerator  # h = (n - 1) p, as the fraction h / denominator
    k = h // denominator
    fraction = h - k * denominator
    ordered = pl.col(column).sort()
    lower = ordered.get(k)
    upper = ordered.get(pl.min_horizontal(k + 1, n - 1))
    exact = lower * denominator + fraction * (upper - lower)  # the quantile times the denominator
    return _round_half_even(exact, denominator)


def distribution_aggregations(column: str, prefix: str = "") -> list[pl.Expr]:
    """Aggregations giving one distribution per group (or per frame) of ``column``."""
    value = pl.col(column)
    total = value.cast(pl.Int128).sum()
    count = pl.len().cast(pl.Int128)
    mean_quotient = total // count
    twice_remainder = (total - mean_quotient * count) * 2
    mean = mean_quotient + (
        (twice_remainder > count) | ((twice_remainder == count) & (mean_quotient % 2 == 1))
    ).cast(pl.Int128)
    bins = [
        ((value >= low) & (value < high)).sum().alias(f"{prefix}bin_{index}")
        for index, (low, high) in enumerate(pairwise(HISTOGRAM_EDGES))
    ]
    bins.append(
        (value >= HISTOGRAM_EDGES[-1]).sum().alias(f"{prefix}bin_{len(HISTOGRAM_EDGES) - 1}")
    )
    return [
        pl.len().alias(f"{prefix}count"),
        (value == 0).sum().alias(f"{prefix}zero"),
        value.min().alias(f"{prefix}min"),
        value.max().alias(f"{prefix}max"),
        *(
            _quantile(column, num, den).alias(f"{prefix}{name}")
            for name, (num, den) in QUANTILES.items()
        ),
        mean.cast(pl.Int64).alias(f"{prefix}mean"),
        total.alias(f"{prefix}total"),
        *bins,
    ]


def distribution_from_row(row: dict[str, Any], prefix: str = "") -> Distribution | None:
    count = row.get(f"{prefix}count") or 0
    if count == 0:
        return None
    return Distribution(
        count=int(count),
        zero=int(row[f"{prefix}zero"]),
        minimum=int(row[f"{prefix}min"]),
        maximum=int(row[f"{prefix}max"]),
        median=int(row[f"{prefix}median"]),
        mean=int(row[f"{prefix}mean"]),
        p90=int(row[f"{prefix}p90"]),
        p95=int(row[f"{prefix}p95"]),
        total=int(row[f"{prefix}total"]),
        histogram=tuple(int(row[f"{prefix}bin_{i}"]) for i in range(len(HISTOGRAM_EDGES))),
    )


def distribution_of(values: pl.Series) -> Distribution | None:
    """One distribution of a series of non-negative integer durations."""
    if values.len() == 0:
        return None
    frame = pl.DataFrame({"value": values.cast(pl.Int64)})
    return distribution_from_row(
        frame.select(distribution_aggregations("value")).row(0, named=True)
    )
