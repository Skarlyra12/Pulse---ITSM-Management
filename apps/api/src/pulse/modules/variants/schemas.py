"""HTTP contract of the variant explorer.

Times are UTC. Shares are never sent as percentages: a row has its count, and the page has the
total it belongs to. Lists are cut openly: ``first_steps`` always comes with ``step_count``, and
the steps of one variant are paged. Every list is ``items`` and ``next_cursor``. Configuration is
typed: no member of an answer is a free-form dictionary.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from pulse.modules.variants import models as rows
from pulse.modules.variants import service
from pulse.modules.variants.engine import comparison
from pulse.modules.variants.engine.filters import CaseFilter, reads_as_change
from pulse.modules.variants.models import VariantKind, VariantStatus

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def utc(microseconds: int) -> datetime:
    """Exact: no floating point between the stored integer and the datetime."""
    return EPOCH + timedelta(microseconds=microseconds)


# --- filters -------------------------------------------------------------------------------

MAX_NAMES = 50
MAX_NAME_LENGTH = 4096
MAX_TIME_LENGTH = 64
ActivityName = Annotated[str, StringConstraints(max_length=MAX_NAME_LENGTH)]
Change = Literal["common", "only_in_a", "only_in_b", "undetermined", "not_checked"]
CaseOutcome = Literal["selected", "borderline", "without_steps", "out"]
Side = Literal[
    "a",
    "b",
    "both",
    "neither",
    "borderline_a",
    "borderline_b",
    "without_steps_a",
    "without_steps_b",
    "out_a",
    "out_b",
]

# What a filter refuses, for the descriptions of every place that takes one.
FILTER_RULES = (
    "A time is RFC 3339 with an offset from UTC. Refused: a time without an offset, with more "
    "than six fractional digits, or that does not exist, such as second 60, 24:00, or a year "
    "outside 1 to 9999 in UTC; a `from` that is not before `to`; more than 50 activity names "
    "in one list; and a name that is not an activity with a step in the grouping, refused with "
    "the number of such names."
)


class PeriodInput(BaseModel):
    """Cases that start in `[from, to)`. Either end may be open."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    from_: str | None = Field(
        default=None, alias="from", max_length=MAX_TIME_LENGTH, description="Inclusive."
    )
    to: str | None = Field(default=None, max_length=MAX_TIME_LENGTH, description="Exclusive.")


class CaseFilterInput(BaseModel):
    """A case has to satisfy every part that is given (ADR-0041)."""

    model_config = ConfigDict(extra="forbid")

    period: PeriodInput | None = None
    starts_with: list[ActivityName] | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_NAMES,
        description="The case's first step is one of these.",
    )
    ends_with: list[ActivityName] | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_NAMES,
        description="The case's last step is one of these.",
    )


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

    @classmethod
    def of(cls, case_filter: CaseFilter | None) -> "CaseFilterView":
        """None stands for no condition at all."""
        found = case_filter or CaseFilter()
        start, end = found.from_us, found.to_us
        period = None
        if start is not None or end is not None:
            period = PeriodView.model_validate(
                {
                    "from": None if start is None else utc(start),
                    "to": None if end is None else utc(end),
                }
            )
        return cls(
            period=period,
            starts_with=None if found.starts_with is None else list(found.starts_with),
            ends_with=None if found.ends_with is None else list(found.ends_with),
            version=found.canonical()["version"],
        )

    @classmethod
    def stored(cls, canonical: dict[str, Any]) -> "CaseFilterView":
        return cls.of(CaseFilter.from_canonical(canonical))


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

    a: CaseFilterView | None = Field(default=None, description="A comparison's filter A.")
    b: CaseFilterView | None = Field(default=None, description="A comparison's filter B.")
    max_variants: int | None = Field(
        default=None, description="A clustering's budget of variants."
    )
    max_steps: int | None = Field(
        default=None, description="A clustering's budget of steps in one variant."
    )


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
            outcome_id=service.outcome_id_of(job),
            input=_job_input(job),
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


def _job_input(job: rows.VariantJob) -> VariantJobInput | None:
    if job.kind is VariantKind.COMPARISON:
        a, b = (CaseFilterView.stored(job.config[side]) for side in ("a", "b"))
        return VariantJobInput(a=a, b=b)
    if job.kind is VariantKind.CLUSTERING:
        return VariantJobInput(
            max_variants=job.config["max_variants"], max_steps=job.config["max_steps"]
        )
    return None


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


class SideTotals(BaseModel):
    """Every case is in exactly one of the first four counts (ADR-0041)."""

    selected: int
    borderline: int
    without_steps: int
    out: int
    order_dependent: int = Field(description="Of the selected cases.")

    @classmethod
    def of(cls, totals: comparison.SideTotals) -> "SideTotals":
        return cls(**totals.canonical())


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
        return cls(
            filter=CaseFilterView.of(page.filter),
            totals=SideTotals.of(page.totals),
            variants=page.variants,
            variants_for_80_percent=page.variants_for_80_percent,
            items=[
                RankedVariant(
                    variant=_ref(item.variant),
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
    outcome: CaseOutcome | None = Field(
        default=None, description="The case under the filter. Null when no filter is given."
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
            outcome=cast("CaseOutcome | None", row.outcome),
        )


class VariantCasePage(BaseModel):
    items: list[VariantCase]
    next_cursor: str | None


# --- comparisons ---------------------------------------------------------------------------


class VariantComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    a: CaseFilterInput
    b: CaseFilterInput


class VariantComparisonSummary(BaseModel):
    id: uuid.UUID
    grouping_id: uuid.UUID
    a: CaseFilterView
    b: CaseFilterView
    created_at: datetime

    @classmethod
    def of(cls, found: rows.VariantComparison) -> "VariantComparisonSummary":
        return cls(**_comparison_summary(found))


def _comparison_summary(found: rows.VariantComparison) -> dict[str, Any]:
    return {
        "id": found.id,
        "grouping_id": found.grouping_id,
        "a": CaseFilterView.stored(found.filter_a),
        "b": CaseFilterView.stored(found.filter_b),
        "created_at": found.created_at,
    }


class VariantComparisonPage(BaseModel):
    items: list[VariantComparisonSummary]
    next_cursor: str | None


class VariantClassTotals(BaseModel):
    """The variants of one class, and their selected cases on each side."""

    change: Change
    variants: int
    a_cases: int
    b_cases: int


class VariantUnsureTotals(BaseModel):
    """The part of `common` that may rest on the recorded order alone."""

    variants: int
    a_cases: int
    b_cases: int


class LargestShare(BaseModel):
    """One variant's cases of one side over that side's selected cases."""

    cases: int
    selected: int


class VariantComparison(VariantComparisonSummary):
    totals_a: SideTotals
    totals_b: SideTotals
    both: int = Field(description="Cases selected on both sides.")
    neither: int = Field(description="Cases selected on neither side.")
    classes: list[VariantClassTotals] = Field(description="Every class, also an empty one.")
    common_unsure: VariantUnsureTotals
    reads_as_change: bool = Field(
        description='Whether "only in B" may be called new, and "only in A" disappeared.'
    )
    largest_share: LargestShare | None = Field(
        description="The largest share of any row on either side, for one scale of the bars. "
        "Null when there is no row."
    )
    max_steps: int = Field(description="The limit on compared steps.")
    compared_steps: int
    limit_reached: bool = Field(description="A check was left out because of the limit.")
    algorithm: str
    algorithm_version: str
    current: bool = Field(description="Whether it comes from the version this code computes.")
    checksum: str
    library_versions: LibraryVersions

    @classmethod
    def detailed(cls, detail: service.ComparisonDetail) -> "VariantComparison":
        found = detail.comparison
        totals = found.totals
        largest = detail.largest_share
        return cls(
            **_comparison_summary(found),
            totals_a=SideTotals.model_validate(totals["a"]),
            totals_b=SideTotals.model_validate(totals["b"]),
            both=totals["both"],
            neither=totals["neither"],
            classes=[
                VariantClassTotals.model_validate({"change": change, **totals["classes"][change]})
                for change in comparison.CHANGES
            ],
            common_unsure=VariantUnsureTotals.model_validate(totals["common_unsure"]),
            reads_as_change=reads_as_change(
                CaseFilter.from_canonical(found.filter_a),
                CaseFilter.from_canonical(found.filter_b),
            ),
            largest_share=None
            if largest is None
            else LargestShare(cases=largest.cases, selected=largest.selected),
            max_steps=found.max_steps,
            compared_steps=found.compared_steps,
            limit_reached=found.limit_reached,
            algorithm=found.algorithm,
            algorithm_version=found.algorithm_version,
            current=service.current_comparison(found),
            checksum=found.checksum,
            library_versions=LibraryVersions.model_validate(found.library_versions),
        )


class VariantComparisonItem(BaseModel):
    place: int = Field(description="The place in the display order.")
    variant: VariantRef
    change: Change
    a_cases: int
    b_cases: int
    a_order_dependent: int
    b_order_dependent: int
    unsure: bool = Field(description="Common through unrecorded order alone, possibly.")
    could_be: VariantRef | None = Field(
        description="For `undetermined`: a variant of the other side that it could be."
    )

    @classmethod
    def of(cls, row: service.ComparisonItemRow) -> "VariantComparisonItem":
        item = row.item
        return cls(
            place=item.place,
            variant=_ref(row.variant),
            change=cast("Change", item.change),
            a_cases=item.a_cases,
            b_cases=item.b_cases,
            a_order_dependent=item.a_order_dependent,
            b_order_dependent=item.b_order_dependent,
            unsure=item.unsure,
            could_be=None if row.could_be is None else _ref(row.could_be),
        )


class VariantComparisonItemPage(BaseModel):
    items: list[VariantComparisonItem]
    next_cursor: str | None


# --- clusters (ADR-0042) -------------------------------------------------------------------

# The sentence of the interface specification on the guarantee, at the default threshold, and
# what else a reader of the contract must not assume.
CLUSTER_GUARANTEE = (
    "Every variant is within 1 step of the first one of its group. Two others in a group can be "
    "up to 2 steps apart."
)
CLUSTER_GUARANTEE_RULES = (
    "The guarantee, at `max_edits` 1: "
    + CLUSTER_GUARANTEE
    + " At another threshold the two numbers are `max_edits` and `max_edits_between_members`. "
    "A step is added, removed or replaced; two swapped steps count as two. Guaranteed: the "
    "distance of each member to its representative, the first one of its group. Not "
    "guaranteed: that two members are within `max_edits` of each other."
)

ClusteringUnavailable = Literal["too_few_variants", "too_many_distinct"]
LeftOutReason = Literal["too_long", "too_rare", "alone"]


class VariantScopeCount(BaseModel):
    variants: int
    cases: int


class VariantClusteringScope(BaseModel):
    """Every variant of the grouping, and every case of one, is in exactly one of these."""

    taking_part: VariantScopeCount = Field(description="Variants that are grouped.")
    too_long: VariantScopeCount = Field(description="Left out: more than `max_steps` steps.")
    too_rare: VariantScopeCount = Field(
        description="Left out: fewer than `min_cases` cases, to stay within `max_variants`."
    )
    alone: VariantScopeCount = Field(
        description="Left out: the one variant that was left, with nothing to compare it with."
    )


class VariantClusteringSummary(BaseModel):
    """One clustering of near-identical variants. Another budget is another clustering."""

    id: uuid.UUID
    grouping_id: uuid.UUID
    max_variants: int = Field(description="The budget of variants that take part.")
    max_steps: int = Field(description="The budget of steps in one variant.")
    unavailable: ClusteringUnavailable | None = Field(
        description="Why there are no clusters. Null when there are."
    )
    created_at: datetime

    @classmethod
    def of(cls, found: rows.VariantClustering) -> "VariantClusteringSummary":
        return cls(**_clustering_summary(found))


def _clustering_summary(found: rows.VariantClustering) -> dict[str, Any]:
    return {
        "id": found.id,
        "grouping_id": found.grouping_id,
        "max_variants": found.max_variants,
        "max_steps": found.max_steps,
        "unavailable": found.unavailable,
        "created_at": found.created_at,
    }


class VariantClusteringPage(BaseModel):
    items: list[VariantClusteringSummary]
    next_cursor: str | None


class VariantClustering(VariantClusteringSummary):
    min_cases: int = Field(
        description="Variants with fewer cases are left out as too rare. 1 leaves out none."
    )
    scope: VariantClusteringScope
    algorithm: str
    algorithm_version: str
    current: bool = Field(description="Whether it comes from the version this code computes.")
    checksum: str
    library_versions: LibraryVersions

    @classmethod
    def detailed(cls, found: rows.VariantClustering) -> "VariantClustering":
        return cls(
            **_clustering_summary(found),
            min_cases=found.min_cases,
            scope=VariantClusteringScope.model_validate(found.scope),
            algorithm=found.algorithm,
            algorithm_version=found.algorithm_version,
            current=service.current_clustering(found),
            checksum=found.checksum,
            library_versions=LibraryVersions.model_validate(found.library_versions),
        )


class VariantCluster(BaseModel):
    """A representative and the variants within `max_edits` steps of it that joined it."""

    representative: VariantRef = Field(description="The first one of the group in the ranking.")
    variants: int = Field(description="Variants of the group, the representative included.")
    cases: int = Field(description="Cases of those variants, of the whole grouping.")


class VariantClusterPage(BaseModel):
    __doc__ = "The groups at one threshold. " + CLUSTER_GUARANTEE_RULES

    max_edits: int = Field(
        description="The most steps between a member and its representative. Guaranteed."
    )
    max_edits_between_members: int = Field(
        description="Two members of one group can be up to this many steps apart: twice "
        "`max_edits`."
    )
    clusters: int = Field(description="Groups at this threshold, on all pages.")
    items: list[VariantCluster]
    next_cursor: str | None

    @classmethod
    def of(
        cls, page: service.ClusterPage, max_edits: int, next_cursor: str | None
    ) -> "VariantClusterPage":
        return cls(
            max_edits=max_edits,
            max_edits_between_members=2 * max_edits,
            clusters=page.clusters,
            items=[
                VariantCluster(
                    representative=_ref(row.representative), variants=row.variants, cases=row.cases
                )
                for row in page.items
            ],
            next_cursor=next_cursor,
        )


class VariantClusterMember(BaseModel):
    variant: VariantRef
    representative: int = Field(description="The number of the group's representative.")
    distance: int = Field(
        description="Steps added, removed or replaced between this variant and the "
        "representative; 0 for the representative itself. It says nothing about the distance "
        "to another member."
    )

    @classmethod
    def of(cls, row: service.ClusterMemberRow) -> "VariantClusterMember":
        return cls(
            variant=_ref(row.variant), representative=row.representative, distance=row.distance
        )


class VariantClusterMemberPage(BaseModel):
    items: list[VariantClusterMember]
    next_cursor: str | None


class VariantExcludedPage(BaseModel):
    """Variants that a clustering left out for one reason, by ranking position."""

    items: list[VariantRef]
    next_cursor: str | None

    @classmethod
    def of(
        cls, found: list[service.RankedVariant], next_cursor: str | None
    ) -> "VariantExcludedPage":
        return cls(items=[_ref(variant) for variant in found], next_cursor=next_cursor)


class VariantChange(BaseModel):
    """One line of a difference. A side that does not have the step is null."""

    op: Literal["keep", "replace", "remove", "add"]
    from_step: int | None = Field(description="The place in `from`, from 1.")
    from_activity: str | None
    to_step: int | None = Field(description="The place in `to`, from 1.")
    to_activity: str | None


class VariantDifference(BaseModel):
    """One shortest list of operations that turns `from` into `to`, always the same one."""

    model_config = ConfigDict(populate_by_name=True)

    from_: VariantRef = Field(alias="from")
    to: VariantRef
    distance: int = Field(description="Steps added, removed or replaced; `keep` does not count.")
    changes: list[VariantChange] = Field(description="In order, the kept steps included.")

    @classmethod
    def of(cls, found: service.VariantDifference) -> "VariantDifference":
        def name(number: int | None) -> str | None:
            return None if number is None else found.names[number]

        return cls.model_validate(
            {
                "from": _ref(found.source),
                "to": _ref(found.target),
                "distance": found.distance,
                "changes": [
                    VariantChange(
                        op=change.op,
                        from_step=change.from_step,
                        from_activity=name(change.from_activity),
                        to_step=change.to_step,
                        to_activity=name(change.to_activity),
                    )
                    for change in found.changes
                ],
            }
        )
