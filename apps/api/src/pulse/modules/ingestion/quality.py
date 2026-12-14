"""The data quality report, computed with Polars from the accepted events.

The report is deterministic: the same source, mapping and options always give the same
report. Every count is traceable. Rejections are stored per source record, and group
statistics list the source sequence numbers of their members, so each number can be
traced to source records.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import datetime
from typing import Any

import polars as pl
from pydantic import BaseModel, Field

from pulse.modules.ingestion.normalize import CanonicalEvent, Reason, Rejection, Warnings

SAMPLE_LIMIT = 20
REJECTION_SAMPLE_LIMIT = 50

EVENT_SCHEMA: dict[str, Any] = {
    "source_sequence": pl.Int64,
    "case_id": pl.String,
    "activity": pl.String,
    "timestamp": pl.Datetime("us", "UTC"),
    "resource": pl.String,
    "lifecycle": pl.String,
    "attributes": pl.String,
}


class EventFrameBuilder:
    """Collects accepted events into a columnar frame, in fixed-size chunks."""

    def __init__(self, chunk_size: int = 100_000) -> None:
        self.chunk_size = chunk_size
        self._columns: dict[str, list[Any]] = {name: [] for name in EVENT_SCHEMA}
        self._chunks: list[pl.DataFrame] = []

    def append(self, event: CanonicalEvent) -> None:
        columns = self._columns
        columns["source_sequence"].append(event.source_sequence)
        columns["case_id"].append(event.case_id)
        columns["activity"].append(event.activity)
        columns["timestamp"].append(event.timestamp)
        columns["resource"].append(event.resource)
        columns["lifecycle"].append(event.lifecycle)
        columns["attributes"].append(event.attributes_json())
        if len(columns["source_sequence"]) >= self.chunk_size:
            self._flush()

    def _flush(self) -> None:
        if self._columns["source_sequence"]:
            self._chunks.append(pl.DataFrame(self._columns, schema=EVENT_SCHEMA))
            self._columns = {name: [] for name in EVENT_SCHEMA}

    def finish(self) -> pl.DataFrame:
        self._flush()
        if not self._chunks:
            return pl.DataFrame(schema=EVENT_SCHEMA)
        return pl.concat(self._chunks, rechunk=True)


class GroupStatistic(BaseModel):
    groups: int
    events: int
    samples: list[list[int]] = Field(
        description="Source sequences of up to 20 groups, ordered by their first member."
    )


class RejectionSample(BaseModel):
    source_sequence: int
    reason: str
    field: str


class ReportWarning(BaseModel):
    code: str
    count: int
    message: str
    sample_sequences: list[int]


class ReportSource(BaseModel):
    filename: str
    format: str
    sha256: str
    bytes: int


class QualityReport(BaseModel):
    parser_version: str
    source: ReportSource
    policy: str
    settings: dict[str, Any] = Field(description="Mapping and options used.")
    records_total: int
    events_accepted: int
    records_rejected: int
    rejections_by_reason: dict[str, int] = Field(
        description="Rejections per reason. A record with two problems counts under both."
    )
    missing_required_fields: dict[str, int]
    invalid_timestamps: int
    rejection_samples: list[RejectionSample]
    distinct_cases: int
    distinct_activities: int
    duplicate_candidates: GroupStatistic = Field(
        description="Events identical in every canonical field except identity. Kept, not removed."
    )
    ambiguous_ordering: GroupStatistic = Field(
        description="Events sharing a case and a timestamp. Ordered by source position, "
        "which does not establish causal order."
    )
    cases_with_repeated_activities: int = Field(
        description="Cases that perform an activity more than once. Legitimate; not duplicates."
    )
    cases_out_of_source_order: int = Field(
        description="Cases whose source order differs from their time order."
    )
    earliest_timestamp: datetime | None
    latest_timestamp: datetime | None
    warnings: list[ReportWarning]


_TIMESTAMP_REASONS = frozenset(
    {Reason.INVALID_TIMESTAMP, Reason.TIMESTAMP_WITHOUT_TIMEZONE, Reason.NONEXISTENT_LOCAL_TIME}
)


def _groups(events: pl.DataFrame, keys: list[str]) -> GroupStatistic:
    grouped = (
        events.group_by(keys)
        .agg(pl.col("source_sequence").sort().alias("sequences"), pl.len().alias("size"))
        .filter(pl.col("size") > 1)
        .with_columns(pl.col("sequences").list.first().alias("first"))
        .sort("first")
    )
    return GroupStatistic(
        groups=grouped.height,
        events=int(grouped["size"].sum()) if grouped.height else 0,
        samples=[list(sequence) for sequence in grouped["sequences"].head(SAMPLE_LIMIT).to_list()],
    )


def build_report(
    *,
    events: pl.DataFrame,
    rejections: Iterable[Rejection],
    records_total: int,
    warnings: Warnings,
    parser_version: str,
    source: ReportSource,
    policy: str,
    settings: dict[str, Any],
) -> QualityReport:
    rejection_list = sorted(rejections, key=lambda r: (r.source_sequence, r.reason, r.field))
    by_reason = Counter(rejection.reason.value for rejection in rejection_list)
    missing = Counter(
        rejection.field
        for rejection in rejection_list
        if rejection.reason is Reason.MISSING_REQUIRED_FIELD
    )
    rejected_records = len({rejection.source_sequence for rejection in rejection_list})

    duplicates = _groups(
        events, ["case_id", "activity", "timestamp", "resource", "lifecycle", "attributes"]
    )
    ambiguous = _groups(events, ["case_id", "timestamp"])
    repeated = (
        events.group_by(["case_id", "activity"])
        .len()
        .filter(pl.col("len") > 1)["case_id"]
        .n_unique()
    )
    out_of_order_cases = (
        events.sort(["case_id", "source_sequence"])
        .group_by("case_id")
        .agg((pl.col("timestamp").diff().dt.total_microseconds() < 0).any().alias("backwards"))
        .filter(pl.col("backwards"))
    )

    report_warnings: list[ReportWarning] = []
    if warnings.assumed_timezone:
        report_warnings.append(
            ReportWarning(
                code="assumed_timezone",
                count=warnings.assumed_timezone,
                message="Timestamps without an offset were read in the declared time zone.",
                sample_sequences=[],
            )
        )
    if warnings.ambiguous_local_time:
        report_warnings.append(
            ReportWarning(
                code="ambiguous_local_time",
                count=warnings.ambiguous_local_time,
                message="Local times that occur twice (DST change) were read as their first "
                "occurrence.",
                sample_sequences=warnings.samples.get("ambiguous_local_time", []),
            )
        )
    if ambiguous.groups:
        report_warnings.append(
            ReportWarning(
                code="ambiguous_ordering",
                count=ambiguous.events,
                message="Some events share a case and a timestamp; they are ordered by source "
                "position, which does not establish their real order.",
                sample_sequences=[s for group in ambiguous.samples[:3] for s in group],
            )
        )
    if duplicates.groups:
        report_warnings.append(
            ReportWarning(
                code="duplicate_candidates",
                count=duplicates.events,
                message="Some events are identical in every field. They were kept; check whether "
                "the source recorded them twice.",
                sample_sequences=[s for group in duplicates.samples[:3] for s in group],
            )
        )

    return QualityReport(
        parser_version=parser_version,
        source=source,
        policy=policy,
        settings=settings,
        records_total=records_total,
        events_accepted=events.height,
        records_rejected=rejected_records,
        rejections_by_reason=dict(sorted(by_reason.items())),
        missing_required_fields=dict(sorted(missing.items())),
        invalid_timestamps=sum(by_reason[reason.value] for reason in _TIMESTAMP_REASONS),
        rejection_samples=[
            RejectionSample(source_sequence=r.source_sequence, reason=r.reason.value, field=r.field)
            for r in rejection_list[:REJECTION_SAMPLE_LIMIT]
        ],
        distinct_cases=events["case_id"].n_unique() if events.height else 0,
        distinct_activities=events["activity"].n_unique() if events.height else 0,
        duplicate_candidates=duplicates,
        ambiguous_ordering=ambiguous,
        cases_with_repeated_activities=repeated,
        cases_out_of_source_order=out_of_order_cases.height,
        earliest_timestamp=events["timestamp"].min() if events.height else None,  # type: ignore[arg-type]
        latest_timestamp=events["timestamp"].max() if events.height else None,  # type: ignore[arg-type]
        warnings=report_warnings,
    )
