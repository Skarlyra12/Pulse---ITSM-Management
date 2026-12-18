"""The analytics result, its canonical form and its checksum (ADR-0030).

The checksum covers everything computed: the summary, every metric and distribution,
and every observation row behind them (cases, executions, rework). It covers no
execution metadata: no clock time, duration, host or job.

Like a graph checksum (ADR-0019) it describes content, not identity: events are named
by their position in the source (``*_sequence``), and the model by its graph checksum.
The same log, imported from CSV, JSON or XES, gives the same checksum; the result's ID,
built from the dataset and the model, tells the results apart.
"""

import hashlib
import uuid
from dataclasses import dataclass, field
from typing import Any

import polars as pl

from pulse.modules.analytics.engine.config import (
    ALGORITHM,
    ALGORITHM_VERSION,
    RESULT_SCHEMA_VERSION,
    AnalyticsConfig,
    canonical_json,
)
from pulse.modules.analytics.engine.statistics import Distribution, Metric

# Observation tables: the columns stored, and the columns hashed (content, not identity).
CASE_COLUMNS = (
    "case_id",
    "events",
    "first_event_id",
    "first_activity",
    "first_ts",
    "last_event_id",
    "last_activity",
    "last_ts",
    "span",
    "status",
    "status_reason",
    "rework_executions",
)
EXECUTION_COLUMNS = (
    "case_id",
    "activity",
    "status",
    "reason",
    "start_event_id",
    "start_ts",
    "start_resource",
    "complete_event_id",
    "complete_ts",
    "complete_resource",
    "duration",
    "previous_event_id",
    "previous_ts",
    "waiting",
)
REWORK_COLUMNS = ("case_id", "activity", "executions")
CASE_DIGEST = tuple(
    {"first_event_id": "first_sequence", "last_event_id": "last_sequence"}.get(c, c)
    for c in CASE_COLUMNS
)
EXECUTION_DIGEST = tuple(
    {
        "start_event_id": "start_sequence",
        "complete_event_id": "complete_sequence",
        "previous_event_id": "previous_sequence",
    }.get(c, c)
    for c in EXECUTION_COLUMNS
)


@dataclass(frozen=True)
class TransitionMetric:
    """Elapsed time over one model transition: every adjacent pair it counts."""

    edge_id: uuid.UUID
    position: int
    source: uuid.UUID
    target: uuid.UUID
    elapsed: Distribution

    def canonical(self) -> dict[str, Any]:
        return {
            "edge_id": str(self.edge_id),
            "position": self.position,
            "source": str(self.source),
            "target": str(self.target),
            "elapsed": self.elapsed.canonical(),
        }


@dataclass(frozen=True)
class ActivityMetric:
    """One activity's executions, rework, and its processing and waiting times."""

    activity: str
    executions: int  # finished executions recorded
    cases: int  # cases with at least one
    rework_cases: int  # cases with more than one
    extra_executions: int  # executions beyond the first, summed over cases
    lifecycle_recorded: bool
    processing: Metric
    waiting: Metric

    def canonical(self) -> dict[str, Any]:
        return {
            "activity": self.activity,
            "executions": self.executions,
            "cases": self.cases,
            "rework_cases": self.rework_cases,
            "extra_executions": self.extra_executions,
            "lifecycle_recorded": self.lifecycle_recorded,
            "processing": self.processing.canonical(),
            "waiting": self.waiting.canonical(),
        }


def _digest(frame: pl.DataFrame, columns: tuple[str, ...]) -> str:
    """SHA-256 over the rows as canonical JSON arrays, one per line, in stored order."""
    hasher = hashlib.sha256()
    hasher.update(canonical_json(list(columns)))
    for chunk in frame.select(columns).iter_slices(50_000):
        hasher.update(b"\n".join(canonical_json(list(row)) for row in chunk.iter_rows()))
        hasher.update(b"\n")
    return hasher.hexdigest()


@dataclass(frozen=True)
class AnalyticsResult:
    config: AnalyticsConfig
    model_id: uuid.UUID
    model_checksum: str
    summary: dict[str, Any]
    case_throughput: Metric
    observed_span: Metric
    transitions: tuple[TransitionMetric, ...]
    activities: tuple[ActivityMetric, ...]
    cases: pl.DataFrame
    executions: pl.DataFrame
    rework: pl.DataFrame
    _checksum: str = field(default="", init=False, repr=False, compare=False)

    def canonical(self) -> dict[str, Any]:
        """The deterministic result, with its observation tables as digests."""
        return {
            "schema_version": RESULT_SCHEMA_VERSION,
            "algorithm": ALGORITHM,
            "algorithm_version": ALGORITHM_VERSION,
            "config": self.config.normalized(),
            "model": {"checksum": self.model_checksum},
            "summary": self.summary,
            "case_throughput": self.case_throughput.canonical(),
            "observed_span": self.observed_span.canonical(),
            "transitions": [metric.canonical() for metric in self.transitions],
            "activities": [metric.canonical() for metric in self.activities],
            "observations": {
                "cases": _digest(self.cases, CASE_DIGEST),
                "executions": _digest(self.executions, EXECUTION_DIGEST),
                "rework": _digest(self.rework, REWORK_COLUMNS),
            },
        }

    def checksum(self) -> str:
        if not self._checksum:
            digest = hashlib.sha256(canonical_json(self.canonical())).hexdigest()
            object.__setattr__(self, "_checksum", digest)
        return self._checksum
