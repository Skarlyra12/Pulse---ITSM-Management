"""HTTP contract of Process Discovery."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pulse.errors import ProblemDetail
from pulse.modules.discovery.engine import Projection
from pulse.modules.discovery.models import (
    DiscoveryJob,
    DiscoveryStatus,
    ModelActivity,
    ProcessModel,
)
from pulse.modules.event_logs.service import EventFacts, EventPair, Lifecycle
from pulse.pseudonyms import ResourceLabel

PROJECTION_HELP = (
    "`activity_lifecycle` (default): one node per activity and lifecycle transition, so "
    "start and complete events stay apart. `activity`: one node per activity; a start "
    "and a complete event of the same activity become two occurrences of one node, and "
    "a self-loop wherever one directly follows the other."
)


class DiscoveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    algorithm: Literal["dfg"] = Field(
        default="dfg", description="Directly-follows graph, the only algorithm so far."
    )
    projection: Projection = Field(
        default=Projection.ACTIVITY_LIFECYCLE, description=PROJECTION_HELP
    )


class DiscoveryError(BaseModel):
    code: str = Field(examples=["too_many_activities"])
    detail: str


class DiscoveryJobView(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    status: DiscoveryStatus
    algorithm: str
    algorithm_version: str
    config: dict[str, Any] = Field(description="The normalized configuration.")
    attempts: int
    model_id: uuid.UUID | None = Field(description="The process model, once completed.")
    error: DiscoveryError | None
    timings: dict[str, int] | None = Field(
        description="Milliseconds per stage of the attempt that completed. Execution "
        "metadata: never part of the model's identity or checksum."
    )
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def of(cls, job: DiscoveryJob) -> "DiscoveryJobView":
        return cls(
            id=job.id,
            dataset_id=job.dataset_id,
            status=job.status,
            algorithm=job.algorithm,
            algorithm_version=job.algorithm_version,
            config=job.config,
            attempts=job.attempts,
            model_id=job.model_id,
            error=DiscoveryError(code=job.error_code, detail=job.error_detail or "")
            if job.error_code
            else None,
            timings=job.timings,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )


class ProcessModelSummary(BaseModel):
    id: uuid.UUID = Field(
        description="Process model identity: one computation for one dataset, algorithm "
        "version, schema version and configuration."
    )
    dataset_id: uuid.UUID
    algorithm: str
    algorithm_version: str
    current: bool = Field(
        description="Computed by the algorithm version and model schema this server runs."
    )
    schema_version: int
    config: dict[str, Any]
    events: int = Field(description="Events counted (every event of the dataset).")
    cases: int
    activities: int = Field(description="Distinct nodes.")
    transitions: int = Field(description="Distinct directly-follows pairs (edges).")
    checksum: str = Field(
        description="Graph checksum: SHA-256 of the canonical graph, independent of the "
        "dataset. Identical graphs from different datasets share it; it never identifies "
        "a model."
    )
    created_at: datetime

    @classmethod
    def of(cls, model: ProcessModel, current: bool) -> "ProcessModelSummary":
        return cls(
            id=model.id,
            dataset_id=model.dataset_id,
            algorithm=model.algorithm,
            algorithm_version=model.algorithm_version,
            current=current,
            schema_version=model.schema_version,
            config=model.config,
            events=model.events,
            cases=model.cases,
            activities=model.activities,
            transitions=model.transitions,
            checksum=model.checksum,
            created_at=model.created_at,
        )


class ProcessModelView(ProcessModelSummary):
    dataset_fingerprint: str = Field(
        description="Identity of the dataset analysed; part of the model's identity."
    )
    start_activities: int = Field(description="Activities that start at least one case.")
    end_activities: int = Field(description="Activities that end at least one case.")


class ActivityRef(BaseModel):
    id: uuid.UUID
    activity: str
    lifecycle: str | None


class ActivityView(ActivityRef):
    rank: int = Field(description="1 = most frequent.")
    occurrences: int = Field(description="Events projected onto this activity.")
    cases: int = Field(description="Distinct cases containing it.")
    starts: int = Field(description="Cases whose first observed event it is.")
    ends: int = Field(description="Cases whose last observed event it is.")

    @classmethod
    def of(cls, node: ModelActivity) -> "ActivityView":
        return cls(
            id=node.node_id,
            activity=node.activity,
            lifecycle=node.lifecycle,
            rank=node.rank,
            occurrences=node.occurrences,
            cases=node.cases,
            starts=node.starts,
            ends=node.ends,
        )


class ActivityPage(BaseModel):
    items: list[ActivityView]
    next_cursor: str | None


class TransitionView(BaseModel):
    id: uuid.UUID
    rank: int = Field(description="1 = most frequent.")
    source: ActivityRef
    target: ActivityRef
    occurrences: int = Field(description="Adjacent event pairs within a case.")
    cases: int = Field(description="Distinct cases with at least one such pair.")


class TransitionPage(BaseModel):
    items: list[TransitionView]
    next_cursor: str | None


class CaseCountView(BaseModel):
    case_id: str
    count: int = Field(description="Matching events (activity) or pairs (transition) in the case.")


class CaseCountPage(BaseModel):
    items: list[CaseCountView]
    next_cursor: str | None


class ProvenanceEvent(BaseModel):
    event_id: uuid.UUID
    case_id: str
    activity: str
    lifecycle: Lifecycle | None
    timestamp: datetime = Field(description="UTC.")
    source_sequence: int = Field(description="1-based position of the record in the source.")
    resource: str | None

    @classmethod
    def of(cls, event: EventFacts, label: ResourceLabel) -> "ProvenanceEvent":
        return cls(
            event_id=event.event_id,
            case_id=event.case_id,
            activity=event.activity,
            lifecycle=event.lifecycle,
            timestamp=event.timestamp,
            source_sequence=event.source_sequence,
            resource=label(event.resource),
        )


class ProvenanceEventPage(BaseModel):
    items: list[ProvenanceEvent]
    next_cursor: str | None


class EventPairView(BaseModel):
    case_id: str
    source: ProvenanceEvent
    target: ProvenanceEvent = Field(description="The event directly after the source.")

    @classmethod
    def of(cls, pair: EventPair, label: ResourceLabel) -> "EventPairView":
        return cls(
            case_id=pair.case_id,
            source=ProvenanceEvent.of(pair.source, label),
            target=ProvenanceEvent.of(pair.target, label),
        )


class EventPairPage(BaseModel):
    items: list[EventPairView]
    next_cursor: str | None


# --- Graph views (ADR-0023) ----------------------------------------------------------------


class ViewFilterView(BaseModel):
    min_activity_occurrences: int = Field(
        description="Activities with fewer events are hidden (an absolute count)."
    )
    min_transition_occurrences: int = Field(
        description="Transitions observed fewer times are hidden (an absolute count)."
    )


class ViewCounts(BaseModel):
    """Model totals and what this view shows. Totals always come from the model."""

    model_events: int
    model_cases: int
    total_activities: int
    total_transitions: int
    visible_activities: int
    visible_transitions: int
    hidden_activities: int
    hidden_transitions: int
    hidden_transitions_below_threshold: int
    hidden_transitions_with_hidden_activity: int = Field(
        description="At or above the threshold, but an end activity is hidden."
    )


class ViewBudget(BaseModel):
    max_activities: int
    max_transitions: int


class ViewActivity(ActivityRef):
    occurrences: int
    cases: int
    starts: int
    ends: int
    hidden_incoming: int = Field(
        description=(
            "Incoming transitions of this activity hidden here. A hidden self-loop is both "
            "incoming and outgoing, so it counts in both."
        )
    )
    hidden_outgoing: int = Field(description="Outgoing transitions of this activity hidden here.")


class ViewTransition(BaseModel):
    id: uuid.UUID
    source: uuid.UUID
    target: uuid.UUID
    occurrences: int
    cases: int


class GraphViewResponse(BaseModel):
    view_id: uuid.UUID = Field(
        description="Identity of this view: the same model, filter and contract version "
        "always give the same ID."
    )
    contract_version: int
    model_id: uuid.UUID
    model_checksum: str = Field(description="Graph checksum of the complete model.")
    dataset_id: uuid.UUID
    algorithm: str
    algorithm_version: str
    config: dict[str, Any]
    filter: ViewFilterView
    complete: bool = Field(
        description="True only when nothing is hidden: the view is the whole discovered model."
    )
    counts: ViewCounts
    budget: ViewBudget
    activities: list[ViewActivity] = Field(description="In the model's canonical order.")
    transitions: list[ViewTransition] = Field(description="In the model's canonical order.")


class GraphViewTooLarge(ProblemDetail):
    """The view would exceed the rendering budget. Nothing is truncated."""

    visible_activities: int
    visible_transitions: int
    max_activities: int
    max_transitions: int
    suggested_filter: ViewFilterView = Field(
        description="The least strict filter at or above the requested one that fits."
    )
    suggested_visible_activities: int = Field(
        description=(
            "Activities the suggested filter shows. 0 when more activities share the count "
            "at the cut-off than the budget allows: no filter both fits and shows any."
        )
    )
    suggested_visible_transitions: int
