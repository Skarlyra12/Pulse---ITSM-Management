"""HTTP contract of the variant explorer.

Times are UTC. Shares are never sent as percentages: a row has its count, and the page has the
total it belongs to. Lists are cut openly: ``first_steps`` always comes with ``step_count``, and
the steps of one variant are paged. Every list is ``items`` and ``next_cursor``. Configuration is
typed: no member of an answer is a free-form dictionary.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from pulse.modules.variants import models as rows
from pulse.modules.variants import service
from pulse.modules.variants.models import VariantKind, VariantStatus

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def utc(microseconds: int) -> datetime:
    """Exact: no floating point between the stored integer and the datetime."""
    return EPOCH + timedelta(microseconds=microseconds)


# --- jobs ----------------------------------------------------------------------------------


class VariantJobError(BaseModel):
    code: str = Field(examples=["invariant_violation"])
    detail: str = Field(description="Counts and limits only, never a name or a case ID.")


class VariantJobTimings(BaseModel):
    """Milliseconds per stage of the attempt that completed. Execution metadata: never part of
    a result's identity or checksum."""

    retrieval_ms: int | None = None
    computation_ms: int | None = None
    verification_ms: int | None = Field(
        default=None, description="The invariants checked before anything is stored."
    )
    serialization_ms: int | None = None
    persistence_ms: int | None = None
    end_to_end_ms: int | None = None


class VariantJobInput(BaseModel):
    """What a comparison or a clustering was asked for. A grouping has no input: it is null."""


class VariantJob(BaseModel):
    id: uuid.UUID
    kind: VariantKind
    status: VariantStatus
    dataset_id: uuid.UUID
    grouping_id: uuid.UUID | None = Field(
        description="The grouping that a comparison or a clustering reads. Null for a grouping."
    )
    outcome_id: uuid.UUID | None = Field(
        description="The stored result, once the job completed: its ID follows from the job's key."
    )
    input: VariantJobInput | None
    algorithm: str
    algorithm_version: str
    attempts: int
    error: VariantJobError | None
    timings: VariantJobTimings | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def of(cls, job: rows.VariantJob) -> "VariantJob":
        return cls(
            id=job.id,
            kind=job.kind,
            status=job.status,
            dataset_id=job.dataset_id,
            grouping_id=job.grouping_id,
            outcome_id=service.grouping_id_of(job),
            input=None,
            algorithm=job.algorithm,
            algorithm_version=job.algorithm_version,
            attempts=job.attempts,
            error=VariantJobError(code=job.error_code, detail=job.error_detail or "")
            if job.error_code
            else None,
            timings=VariantJobTimings.model_validate(job.timings) if job.timings else None,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )


# --- shared shapes -------------------------------------------------------------------------


class VariantStep(BaseModel):
    number: int = Field(description="The place in the sequence, from 1.")
    activity: str


class VariantRef(BaseModel):
    """A variant of one grouping, named by its number, which never changes with a filter."""

    number: int = Field(description="The place among all sequences in sorted order, from 1.")
    position: int = Field(description="The place in the ranking: most cases first (ADR-0039).")
    cases: int = Field(description="Cases of the whole grouping.")
    step_count: int = Field(description="Steps of the sequence. `first_steps` shows up to 30.")
    first_steps: list[str] = Field(description="Up to 30 activity names; the steps are paged.")


class PeriodView(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: datetime | None = Field(alias="from", description="Inclusive, ISO 8601 UTC.")
    to: datetime | None = Field(description="Exclusive, ISO 8601 UTC.")


class CaseFilterView(BaseModel):
    """The normalised filter (ADR-0041): what a ranking or a list was answered for."""

    period: PeriodView | None = Field(description="Null when the period is open at both ends.")
    starts_with: list[str] | None = Field(description="Null when there is no such condition.")
    ends_with: list[str] | None = Field(description="Null when there is no such condition.")
    version: int = Field(description="The version of the filter's meaning.")


class SideTotals(BaseModel):
    """Every case is in exactly one of the first four counts (ADR-0041)."""

    selected: int
    borderline: int
    without_steps: int
    out: int
    order_dependent: int = Field(description="Of the selected cases.")


# --- groupings -----------------------------------------------------------------------------


class VariantGroupingSummary(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    algorithm: str
    algorithm_version: str
    current: bool = Field(description="Whether it comes from the version this code computes.")
    variants: int
    cases: int
    cases_with_steps: int = Field(description="The denominator of every share of a variant.")
    created_at: datetime

    @classmethod
    def of(cls, grouping: rows.VariantGrouping) -> "VariantGroupingSummary":
        return cls(**_summary(grouping))


def _summary(grouping: rows.VariantGrouping) -> dict[str, Any]:
    return {
        "id": grouping.id,
        "dataset_id": grouping.dataset_id,
        "algorithm": grouping.algorithm,
        "algorithm_version": grouping.algorithm_version,
        "current": service.current(grouping),
        "variants": grouping.variants,
        "cases": grouping.cases,
        "cases_with_steps": grouping.cases_with_steps,
        "created_at": grouping.created_at,
    }


class VariantGroupingConfig(BaseModel):
    step_rule: str = Field(description="Which events are steps (ADR-0039): `completed`.")
    same_instant: str = Field(
        description="How steps at one instant are ordered: `source_order`, the order of the source."
    )


class OtherEvents(BaseModel):
    lifecycle: str
    events: int = Field(description="Events with this lifecycle value, which are not steps.")


class LibraryVersions(BaseModel):
    """What computed the result. Stored beside it; in neither its key nor its checksum."""

    pulse: str
    python: str
    polars: str


class VariantGrouping(VariantGroupingSummary):
    schema_version: int
    config: VariantGroupingConfig
    events: int
    steps: int
    other_events: list[OtherEvents] = Field(
        description="Events that are not steps, by lifecycle value in byte order."
    )
    cases_with_other_events: int
    order_dependent_cases: int
    activities: int
    activities_never_completed: int = Field(description="Activities without a single step.")
    dataset_fingerprint: str
    checksum: str
    library_versions: LibraryVersions

    @classmethod
    def detailed(cls, detail: service.GroupingDetail) -> "VariantGrouping":
        grouping = detail.grouping
        return cls(
            **_summary(grouping),
            schema_version=grouping.schema_version,
            config=VariantGroupingConfig.model_validate(grouping.config),
            events=grouping.events,
            steps=grouping.steps,
            other_events=[
                OtherEvents(lifecycle=lifecycle, events=count)
                for lifecycle, count in sorted(
                    grouping.other_events.items(), key=lambda item: item[0].encode()
                )
            ],
            cases_with_other_events=grouping.cases_with_other_events,
            order_dependent_cases=grouping.order_dependent_cases,
            activities=grouping.activities,
            activities_never_completed=detail.activities_never_completed,
            dataset_fingerprint=grouping.dataset_fingerprint,
            checksum=grouping.checksum,
            library_versions=LibraryVersions.model_validate(grouping.library_versions),
        )


class VariantGroupingPage(BaseModel):
    items: list[VariantGroupingSummary]
    next_cursor: str | None


class VariantActivity(BaseModel):
    number: int = Field(description="The place among all activity names, in UTF-8 byte order.")
    activity: str
    steps: int = Field(description="0: the activity never completes.")
    other_events: int

    @classmethod
    def of(cls, row: rows.VariantActivity) -> "VariantActivity":
        return cls(
            number=row.number, activity=row.activity, steps=row.steps, other_events=row.other_events
        )


class VariantActivityPage(BaseModel):
    items: list[VariantActivity]
    next_cursor: str | None


# --- the ranking and one variant -----------------------------------------------------------


def _ref(variant: service.RankedVariant) -> VariantRef:
    return VariantRef(
        number=variant.number,
        position=variant.position,
        cases=variant.cases,
        step_count=variant.step_count,
        first_steps=variant.first_steps,
    )


class RankedVariant(BaseModel):
    variant: VariantRef
    position: int
    rank: int = Field(description="One plus the number of variants with more cases.")
    tied: bool = Field(description="Another variant has as many cases.")
    cases: int = Field(description="Cases of the selection.")
    order_dependent_cases: int = Field(description="Of those, the order-dependent ones.")


class VariantRankingPage(BaseModel):
    filter: CaseFilterView
    totals: SideTotals
    variants: int = Field(description="Variants with a selected case.")
    variants_for_80_percent: int = Field(
        description="The fewest variants, from the top of the ranking, that hold at least 80% "
        "of the selected cases. 0 when no case is selected."
    )
    items: list[RankedVariant]
    next_cursor: str | None

    @classmethod
    def of(cls, page: service.RankingPage, next_cursor: str | None) -> "VariantRankingPage":
        grouping = page.grouping
        return cls(
            filter=CaseFilterView(period=None, starts_with=None, ends_with=None, version=1),
            totals=SideTotals(
                selected=grouping.cases_with_steps,
                borderline=0,
                without_steps=grouping.cases - grouping.cases_with_steps,
                out=0,
                order_dependent=grouping.order_dependent_cases,
            ),
            variants=grouping.variants,
            variants_for_80_percent=page.variants_for_80_percent,
            items=[
                RankedVariant(
                    variant=_ref(item),
                    position=item.position,
                    rank=item.rank,
                    tied=item.tied,
                    cases=item.cases,
                    order_dependent_cases=item.order_dependent_cases,
                )
                for item in page.items
            ],
            next_cursor=next_cursor,
        )


class RepeatedActivity(BaseModel):
    activity: str
    times: int = Field(description="How often it is a step of the sequence; at least 2.")


class Variant(VariantRef):
    rank: int
    tied: bool
    order_dependent_cases: int
    repeated: list[RepeatedActivity] = Field(
        description="Activities that occur more than once in the sequence, by activity number."
    )
    cases_with_steps: int = Field(description="The denominator of a share of this variant.")

    @classmethod
    def of(cls, detail: service.VariantDetail) -> "Variant":
        variant = detail.variant
        return cls(
            **_ref(variant).model_dump(),
            rank=variant.rank,
            tied=variant.tied,
            order_dependent_cases=variant.order_dependent_cases,
            repeated=[
                RepeatedActivity(activity=found.activity, times=found.times)
                for found in detail.repeated
            ],
            cases_with_steps=detail.cases_with_steps,
        )


class VariantStepPage(BaseModel):
    items: list[VariantStep]
    next_cursor: str | None


# --- cases ---------------------------------------------------------------------------------


class VariantCase(BaseModel):
    case_id: str
    variant_number: int | None = Field(description="Null for a case without a step.")
    started_at: datetime = Field(description="The earliest event of the case, of any lifecycle.")
    ended_at: datetime = Field(description="The latest event. Shown only, to find the case.")
    other_events: int = Field(description="Events of the case that are not steps.")
    order_dependent: bool = Field(
        description="Steps of two activities share an instant, so another order would give "
        "another sequence."
    )

    @classmethod
    def of(cls, row: service.VariantCaseRow) -> "VariantCase":
        return cls(
            case_id=row.case_id,
            variant_number=row.variant_number,
            started_at=utc(row.started_us),
            ended_at=utc(row.ended_us),
            other_events=row.other_events,
            order_dependent=row.order_dependent,
        )


class VariantCasePage(BaseModel):
    items: list[VariantCase]
    next_cursor: str | None
