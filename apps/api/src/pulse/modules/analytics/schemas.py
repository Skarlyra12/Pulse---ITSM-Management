"""HTTP contract of Process Analytics.

Durations are integers in **microseconds** (``*_us``). Sums of durations (``total_us``,
and a ranking ``value_us``) are decimal strings, because they can exceed 2^53, beyond
which JavaScript numbers are not exact. Times are UTC.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pulse.modules.analytics.engine import HISTOGRAM_EDGES, ResourcePolicy
from pulse.modules.analytics.models import (
    ActivityMetricRow,
    AnalyticsJob,
    AnalyticsResult,
    AnalyticsStatus,
    CaseRow,
    ExecutionRow,
    ReworkRow,
    TransitionMetricRow,
)
from pulse.modules.event_logs.service import EventFacts, EventPair
from pulse.pseudonyms import ResourceLabel

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def utc(microseconds: int) -> datetime:
    """Exact: no floating point between the stored integer and the datetime."""
    return EPOCH + timedelta(microseconds=microseconds)


class AnalyticsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    end_activities: list[str] = Field(
        default_factory=list,
        max_length=1000,
        description="Activities that end a case when they are its last event, finished. "
        "None declared: no case is known to be complete, and case throughput is "
        "unavailable (the observed span is still measured).",
    )
    start_activities: list[str] = Field(
        default_factory=list,
        max_length=1000,
        description="With end activities: a complete case must also begin with one of "
        "these. A case that does not is reported as `missing_start`.",
    )
    resources: ResourcePolicy = Field(
        default=ResourcePolicy.DISAMBIGUATE,
        description="`disambiguate` (default): resources separate overlapping executions, "
        "and a start and a complete by different resources are not paired. `ignore`: "
        "resources are not consulted.",
    )

    @model_validator(mode="after")
    def _names(self) -> Self:
        for name in (*self.end_activities, *self.start_activities):
            if not name or len(name) > 4096:
                raise ValueError("activity names are 1 to 4,096 characters")
        if self.start_activities and not self.end_activities:
            raise ValueError("start_activities need end_activities")
        return self


class AnalyticsError(BaseModel):
    code: str = Field(examples=["invariant_violation"])
    detail: str


class AnalyticsJobView(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    model_id: uuid.UUID
    status: AnalyticsStatus
    algorithm: str
    algorithm_version: str
    config: dict[str, Any] = Field(description="The normalized configuration, policies included.")
    attempts: int
    result_id: uuid.UUID | None = Field(description="The analytics result, once completed.")
    error: AnalyticsError | None
    timings: dict[str, int] | None = Field(
        description="Milliseconds per stage of the attempt that completed. Execution "
        "metadata: never part of the result's identity or checksum."
    )
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def of(cls, job: AnalyticsJob) -> "AnalyticsJobView":
        return cls(
            id=job.id,
            dataset_id=job.dataset_id,
            model_id=job.model_id,
            status=job.status,
            algorithm=job.algorithm,
            algorithm_version=job.algorithm_version,
            config=job.config,
            attempts=job.attempts,
            result_id=job.result_id,
            error=AnalyticsError(code=job.error_code, detail=job.error_detail or "")
            if job.error_code
            else None,
            timings=job.timings,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )


class DistributionView(BaseModel):
    """Statistics of a set of durations (ADR-0031): quantiles by linear interpolation
    (Hyndman and Fan, definition 7), rounded half to even to the microsecond."""

    count: int = Field(description="Values in the distribution.")
    zero: int = Field(description="Values equal to 0: events at the same instant.")
    min_us: int
    max_us: int
    median_us: int
    mean_us: int
    p90_us: int
    p95_us: int
    total_us: str = Field(description="Sum of the values, as a decimal string.")
    histogram: list[int] = Field(description="Counts per bin; the bins are `histogram_edges_us`.")

    @classmethod
    def of(cls, value: dict[str, Any]) -> "DistributionView":
        return cls(
            count=value["count"],
            zero=value["zero"],
            min_us=value["min"],
            max_us=value["max"],
            median_us=value["median"],
            mean_us=value["mean"],
            p90_us=value["p90"],
            p95_us=value["p95"],
            total_us=str(value["total"]),
            histogram=value["histogram"],
        )

    @classmethod
    def of_transition(cls, row: TransitionMetricRow) -> "DistributionView":
        return cls(
            count=row.pairs,
            zero=row.zero,
            min_us=row.min_us,
            max_us=row.max_us,
            median_us=row.median_us,
            mean_us=row.mean_us,
            p90_us=row.p90_us,
            p95_us=row.p95_us,
            total_us=str(int(row.total_us)),
            histogram=row.histogram,
        )


class MetricView(BaseModel):
    """A measure over a population, with what was left out and why."""

    available: bool = Field(description="False when these events cannot support the measure.")
    reason: str | None = Field(
        description="Why the measure is unavailable: `no_completion_policy` or `no_start_events`."
    )
    considered: int = Field(description="Observations looked at.")
    eligible: int = Field(description="Observations with a value: the distribution's count.")
    excluded: dict[str, int] = Field(description="Observations left out, by reason.")
    distribution: DistributionView | None = Field(description="None when no value is eligible.")

    @classmethod
    def of(cls, value: dict[str, Any]) -> "MetricView":
        distribution = value["distribution"]
        return cls(
            available=value["available"],
            reason=value["reason"],
            considered=value["considered"],
            eligible=value["eligible"],
            excluded=value["excluded"],
            distribution=None if distribution is None else DistributionView.of(distribution),
        )


class CompletenessCounts(BaseModel):
    complete: int
    open: int = Field(description="Last event not a finished end activity: possibly still running.")
    missing_start: int = Field(description="First event not a declared start activity.")
    undetermined: int = Field(description="No policy declared, or tied events at a boundary.")


class LifecycleCounts(BaseModel):
    recorded_activities: int = Field(description="Activities with at least one start event.")
    start_events: int
    complete_events: int = Field(description="Of those activities: complete or no lifecycle.")
    paired: int = Field(description="Executions with a start and a complete.")
    missing_start: int
    missing_complete: int
    ambiguous: int = Field(description="Events that could not be paired without guessing.")


class ReworkCounts(BaseModel):
    executions: int = Field(description="Finished executions of every activity.")
    cases_with_rework: int
    extra_executions: int = Field(description="Executions beyond the first, per case and activity.")


class AnalyticsSummary(BaseModel):
    events: int
    cases: int
    single_event_cases: int
    completeness: CompletenessCounts
    adjacent_pairs: int = Field(description="Pairs of consecutive events within a case.")
    zero_elapsed_pairs: int
    events_at_shared_instants: int = Field(
        description="Events sharing their case and timestamp with another: their order is "
        "the source order, not an observed one."
    )
    duplicate_looking_events: int = Field(
        description="Events identical to another of their case in activity, lifecycle, "
        "time and resource. Kept, as imported."
    )
    lifecycle: LifecycleCounts
    rework: ReworkCounts


class AnalyticsResultSummary(BaseModel):
    id: uuid.UUID = Field(
        description="Result identity: the dataset, the model, the algorithm version and "
        "the normalized configuration."
    )
    dataset_id: uuid.UUID
    model_id: uuid.UUID
    algorithm: str
    algorithm_version: str
    schema_version: int
    config: dict[str, Any]
    checksum: str = Field(description="SHA-256 of the canonical result, observations included.")
    created_at: datetime

    @classmethod
    def of(cls, result: AnalyticsResult) -> "AnalyticsResultSummary":
        return cls(
            id=result.id,
            dataset_id=result.dataset_id,
            model_id=result.model_id,
            algorithm=result.algorithm,
            algorithm_version=result.algorithm_version,
            schema_version=result.schema_version,
            config=result.config,
            checksum=result.checksum,
            created_at=result.created_at,
        )


class AnalyticsResultView(AnalyticsResultSummary):
    dataset_fingerprint: str
    model_checksum: str
    unit: Literal["microseconds"] = "microseconds"
    histogram_edges_us: list[int] = Field(
        description="Lower edges of the histogram bins; the last bin has no upper edge."
    )
    summary: AnalyticsSummary
    case_throughput: MetricView = Field(
        description="First to last event of the cases the policy declares complete."
    )
    observed_span: MetricView = Field(
        description="First to last observed event of every case with two events or more. "
        "Open cases may continue after the log ends: this is not throughput."
    )

    @classmethod
    def of(cls, result: AnalyticsResult) -> "AnalyticsResultView":
        return cls(
            **AnalyticsResultSummary.of(result).model_dump(),
            dataset_fingerprint=result.dataset_fingerprint,
            model_checksum=result.model_checksum,
            histogram_edges_us=list(HISTOGRAM_EDGES),
            summary=AnalyticsSummary.model_validate(result.summary),
            case_throughput=MetricView.of(result.case_throughput),
            observed_span=MetricView.of(result.observed_span),
        )


class NodeRefView(BaseModel):
    id: uuid.UUID
    activity: str
    lifecycle: str | None


class TransitionMetricView(BaseModel):
    edge_id: uuid.UUID
    position: int = Field(description="The model's canonical order.")
    source: NodeRefView
    target: NodeRefView
    elapsed: DistributionView = Field(
        description="Time from each source event to the next event of its case, the target: "
        "observed elapsed time between events, not processing time."
    )


class TransitionMetricPage(BaseModel):
    items: list[TransitionMetricView]
    next_cursor: str | None


class ActivityMetricView(BaseModel):
    activity: str
    executions: int = Field(
        description="Finished executions: events without lifecycle or complete."
    )
    cases: int = Field(description="Cases with at least one execution.")
    rework_cases: int = Field(description="Cases with more than one execution.")
    extra_executions: int
    lifecycle_recorded: bool = Field(description="The log has start events for this activity.")
    processing: MetricView = Field(description="From a start to the complete paired with it.")
    waiting: MetricView = Field(
        description="From the case's latest earlier finished execution to a paired start."
    )

    @classmethod
    def of(cls, row: ActivityMetricRow) -> "ActivityMetricView":
        return cls(
            activity=row.activity,
            executions=row.executions,
            cases=row.cases,
            rework_cases=row.rework_cases,
            extra_executions=row.extra_executions,
            lifecycle_recorded=row.lifecycle_recorded,
            processing=MetricView.of(row.processing),
            waiting=MetricView.of(row.waiting),
        )


class ActivityMetricItem(ActivityMetricView):
    nodes: list[NodeRefView] = Field(
        description="The model's nodes of this activity: one, or one per lifecycle transition."
    )


class ActivityMetricPage(BaseModel):
    items: list[ActivityMetricItem]
    next_cursor: str | None


class NodeMetricView(ActivityMetricView):
    node: NodeRefView = Field(description="The node asked for; its activity's metrics.")


class RankedTransitionView(BaseModel):
    rank: int = Field(description="Competition rank: equal values share it (1, 2, 2, 4).")
    tied: bool
    value_us: str = Field(description="The ranking statistic, as a decimal string.")
    transition: TransitionMetricView


class BottleneckPage(BaseModel):
    statistic: Literal["median", "p90", "p95", "mean", "total"]
    min_samples: int
    considered: int = Field(description="Transitions of the model.")
    ranked: int = Field(description="Transitions with at least `min_samples` pairs.")
    below_min_samples: int
    interpretation: str = Field(
        description="Fixed: what a ranking means, and does not.",
        examples=[
            "Observed elapsed time between consecutive events of a case: ... Not a cause: ..."
        ],
    )
    items: list[RankedTransitionView]


class OverlayActivity(BaseModel):
    node: NodeRefView
    metrics: ActivityMetricView


class OverlayTransition(BaseModel):
    edge_id: uuid.UUID
    elapsed: DistributionView


class OverlayView(BaseModel):
    """Metrics of exactly the elements of one graph view (ADR-0032)."""

    result_id: uuid.UUID
    result_checksum: str
    model_id: uuid.UUID
    model_checksum: str
    view_id: uuid.UUID = Field(description="The graph view these metrics cover.")
    min_activity_occurrences: int
    min_transition_occurrences: int
    activities: list[OverlayActivity] = Field(description="The view's activities, in its order.")
    transitions: list[OverlayTransition] = Field(
        description="The view's transitions, in its order."
    )


class EventRefView(BaseModel):
    event_id: uuid.UUID
    activity: str | None = Field(default=None, description="When it is not the row's own.")
    timestamp: datetime
    resource: str | None = None


class CaseContributionView(BaseModel):
    case_id: str
    events: int
    first_event: EventRefView
    last_event: EventRefView
    span_us: int
    status: Literal["complete", "open", "missing_start", "undetermined"]
    status_reason: str | None
    rework_executions: int
    contributes_to_throughput: bool = Field(
        description="Complete, with two events or more: counted in case throughput."
    )

    @classmethod
    def of(cls, row: CaseRow, label: ResourceLabel) -> "CaseContributionView":
        return cls(
            case_id=row.case_id,
            events=row.events,
            first_event=EventRefView(
                event_id=row.first_event_id,
                activity=row.first_activity,
                timestamp=utc(row.first_us),
                resource=label(None),  # a stored case row holds no resource (TB-21)
            ),
            last_event=EventRefView(
                event_id=row.last_event_id,
                activity=row.last_activity,
                timestamp=utc(row.last_us),
                resource=label(None),
            ),
            span_us=row.span_us,
            status=row.status,  # type: ignore[arg-type]
            status_reason=row.status_reason,
            rework_executions=row.rework_executions,
            contributes_to_throughput=row.status == "complete" and row.events > 1,
        )


class CaseContributionPage(BaseModel):
    items: list[CaseContributionView]
    next_cursor: str | None


class ExecutionView(BaseModel):
    case_id: str
    activity: str
    status: Literal["paired", "missing_start", "missing_complete", "ambiguous"]
    reason: str | None = Field(
        description="For ambiguous events: `overlapping_executions`, `resources_differ` or "
        "`suspended_or_resumed`."
    )
    start: EventRefView | None
    complete: EventRefView | None
    duration_us: int | None = Field(description="Processing time; paired executions only.")
    previous_completion: EventRefView | None = Field(
        description="The latest earlier finished execution of the case, if any."
    )
    waiting_us: int | None

    @classmethod
    def of(cls, row: ExecutionRow, label: ResourceLabel) -> "ExecutionView":
        def ref(
            event_id: uuid.UUID | None, us: int | None, resource: str | None
        ) -> EventRefView | None:
            if event_id is None or us is None:
                return None
            return EventRefView(event_id=event_id, timestamp=utc(us), resource=label(resource))

        return cls(
            case_id=row.case_id,
            activity=row.activity,
            status=row.status,  # type: ignore[arg-type]
            reason=row.reason,
            start=ref(row.start_event_id, row.start_us, row.start_resource),
            complete=ref(row.complete_event_id, row.complete_us, row.complete_resource),
            duration_us=row.duration_us,
            previous_completion=ref(row.previous_event_id, row.previous_us, None),
            waiting_us=row.waiting_us,
        )


class ExecutionPage(BaseModel):
    node: NodeRefView
    items: list[ExecutionView]
    next_cursor: str | None


class ReworkCaseView(BaseModel):
    case_id: str
    executions: int = Field(description="Finished executions of the activity in the case (> 1).")

    @classmethod
    def of(cls, row: ReworkRow) -> "ReworkCaseView":
        return cls(case_id=row.case_id, executions=row.executions)


class ReworkCasePage(BaseModel):
    node: NodeRefView
    items: list[ReworkCaseView]
    next_cursor: str | None


class PairEventView(BaseModel):
    event_id: uuid.UUID
    activity: str
    lifecycle: str | None
    timestamp: datetime
    source_sequence: int
    resource: str | None

    @classmethod
    def of(cls, event: EventFacts, label: ResourceLabel) -> "PairEventView":
        return cls(
            event_id=event.event_id,
            activity=event.activity,
            lifecycle=event.lifecycle.value if event.lifecycle is not None else None,
            timestamp=event.timestamp,
            source_sequence=event.source_sequence,
            resource=label(event.resource),
        )


class ElapsedPairView(BaseModel):
    case_id: str
    source: PairEventView
    target: PairEventView = Field(description="The event directly after the source in its case.")
    elapsed_us: int

    @classmethod
    def of(cls, pair: EventPair, elapsed: int, label: ResourceLabel) -> "ElapsedPairView":
        return cls(
            case_id=pair.case_id,
            source=PairEventView.of(pair.source, label),
            target=PairEventView.of(pair.target, label),
            elapsed_us=elapsed,
        )


class ElapsedPairPage(BaseModel):
    items: list[ElapsedPairView]
    next_cursor: str | None
