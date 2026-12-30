"""HTTP contract of organisational analyses, SLA rules and SLA evaluations.

Times are UTC. Every list is ``items`` and ``next_cursor``. A figure is whole numbers: no share,
ratio or percentage is sent. A resource is a ``ResourceRef``, its number in the result and the
label that ``pulse.pseudonyms`` gives for its recorded name; pseudonyms are not anonymity.

The counts of a resource are recorded steps and cases. They are no measure of productivity,
utilisation or individual performance, and a return is by itself neither rework nor inefficiency.
"""

import json
import uuid
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field

from pulse.errors import ProblemDetail
from pulse.modules.organization import models as rows
from pulse.modules.organization import service
from pulse.pseudonyms import ResourceLabel

# No answer of a list is above this many bytes: a page ends before the row that would pass it,
# and holds at least one row.
MAX_PAGE_BYTES = 1_048_576

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def fitting(items: Sequence[BaseModel], cursor_of: Callable[[int], str | None]) -> int:
    """How many of the first ``items`` fit into one answer of ``MAX_PAGE_BYTES``; at least one.

    ``cursor_of(count)`` is the cursor that an answer with the first ``count`` items would carry.
    """
    sizes = [len(item.model_dump_json(by_alias=True).encode()) for item in items]
    count, total = len(sizes), sum(sizes)
    while count > 1:
        cursor = json.dumps(cursor_of(count))
        answer = len('{"items":[],"next_cursor":}') + total + (count - 1) + len(cursor)
        if answer <= MAX_PAGE_BYTES:
            break
        count -= 1
        total -= sizes[count]
    return count


# --- the refusal of a rule --------------------------------------------------------------------

RefusalRule = Literal[
    "not_json",
    "duplicate_member",
    "wrong_shape",
    "unsupported_format",
    "invalid_name",
    "too_many_conditions",
    "too_many_values",
    "duplicate_condition",
    "invalid_limit",
    "same_activity",
]


class SlaRuleProblem(ProblemDetail):
    """Why a document is refused (ADR-0049, rules 2 to 11). No member holds a submitted value."""

    rule: RefusalRule
    limit: int | None = Field(description="The limit that was passed. Null for a rule without one.")
    count: int | None = Field(description="For the two `too_many` rules: what was counted.")
    position: str | None = Field(
        description="A JSON Pointer (RFC 6901) through the format's own members and indexes. "
        'Null for a rule without one; `""` is the whole document.'
    )


# --- shared shapes ----------------------------------------------------------------------------


class ResourceRef(BaseModel):
    number: int = Field(description="The resource's number in this result, from 1.")
    label: str = Field(
        description="The recorded name, or its pseudonym. Pseudonyms are not anonymity."
    )


def _ref(labels: ResourceLabel, names: Mapping[int, str], number: int) -> ResourceRef:
    return ResourceRef(number=number, label=cast(str, labels(names[number])))


class OrganizationConfig(BaseModel):
    """The rules of ADR-0047 that an analysis follows. Part of its identity."""

    model_config = ConfigDict(extra="forbid")

    missing_resource: str
    numbering: str
    places: str
    returns: str
    steps: str


class SlaConfig(BaseModel):
    """The rules of ADR-0049 that an evaluation follows. Part of its identity."""

    model_config = ConfigDict(extra="forbid")

    applies: str
    clock: str
    end: str
    open: str
    orders: str
    start: str
    steps: str


class OrganizationLibraryVersions(BaseModel):
    pulse: str
    python: str
    polars: str


# --- jobs -------------------------------------------------------------------------------------


class OrganizationJobError(BaseModel):
    code: str
    detail: str = Field(description="The fixed text of the code; it holds at most a limit.")


class OrganizationJobTimings(BaseModel):
    """Milliseconds per stage of the attempt that completed the job. A job of each kind has the
    stages of its kind."""

    retrieval_ms: int | None = None
    analysis_ms: int | None = None
    rule_ms: int | None = None
    evaluation_ms: int | None = None
    verification_ms: int | None = None
    serialization_ms: int | None = None
    persistence_ms: int | None = None
    end_to_end_ms: int | None = None


class OrganizationJob(BaseModel):
    id: uuid.UUID
    kind: rows.OrganizationKind
    status: rows.OrganizationStatus
    dataset_id: uuid.UUID
    rule_id: uuid.UUID | None = Field(description="The rule of an evaluation; null otherwise.")
    outcome_id: uuid.UUID | None = Field(
        description="The result, once the job is completed: of the kind of the job."
    )
    config: OrganizationConfig | SlaConfig
    algorithm: str
    algorithm_version: str
    attempts: int
    error: OrganizationJobError | None
    timings: OrganizationJobTimings | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def of(cls, job: rows.OrganizationJob) -> "OrganizationJob":
        config = SlaConfig if job.kind is rows.OrganizationKind.SLA else OrganizationConfig
        return cls(
            id=job.id,
            kind=job.kind,
            status=job.status,
            dataset_id=job.dataset_id,
            rule_id=job.rule_id,
            outcome_id=service.outcome_id_of(job),
            config=config.model_validate(job.config),
            algorithm=job.algorithm,
            algorithm_version=job.algorithm_version,
            attempts=job.attempts,
            error=OrganizationJobError(code=job.error_code, detail=job.error_detail or "")
            if job.error_code is not None
            else None,
            timings=OrganizationJobTimings.model_validate(job.timings)
            if job.timings is not None
            else None,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )


# --- organisational analyses ------------------------------------------------------------------


class OrganizationResultSummary(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    algorithm: str
    algorithm_version: str
    current: bool = Field(description="The result comes from the version this code computes.")
    cases: int
    cases_with_steps: int = Field(description="Cases with a completed activity.")
    resources: int
    handovers: int = Field(description="The handovers that every admissible order holds.")
    order_not_recorded: int = Field(
        description="Neighbouring steps of which the log does not record the order."
    )
    cases_returning: int
    created_at: datetime

    @classmethod
    def of(cls, result: rows.OrganizationResult) -> "OrganizationResultSummary":
        return cls(**_analysis_summary(result))


def _analysis_summary(result: rows.OrganizationResult) -> dict[str, Any]:
    return {
        "id": result.id,
        "dataset_id": result.dataset_id,
        "algorithm": result.algorithm,
        "algorithm_version": result.algorithm_version,
        "current": service.current_analysis(result),
        "cases": result.cases,
        "cases_with_steps": result.cases - result.cases_without_steps,
        "resources": result.resources,
        "handovers": result.handovers,
        "order_not_recorded": result.order_not_recorded,
        "cases_returning": result.cases_returning,
        "created_at": result.created_at,
    }


class OrganizationOtherEvents(BaseModel):
    lifecycle: str
    events: int


class NeighbouringClass(BaseModel):
    pairs: int = Field(description="The neighbouring pairs of steps of this class.")
    cases: int = Field(description="The cases that hold at least one of them.")


class Neighbouring(BaseModel):
    """The neighbouring pairs of steps, in four classes (ADR-0047)."""

    pairs: int = Field(description="The sum of the four classes.")
    handovers: NeighbouringClass
    same_resource: NeighbouringClass
    resource_not_recorded: NeighbouringClass
    order_not_recorded: NeighbouringClass
    at_least: int = Field(description="The least the handovers can be: `handovers`.")
    at_most: int = Field(
        description="A bound: `handovers` plus `order_not_recorded`. An order need not reach it."
    )


class Returns(BaseModel):
    """The cases with a completed activity, by whether they return to a resource."""

    returning: int
    order_not_recorded: int
    none: int
    no_resource: int


def _neighbouring(result: rows.OrganizationResult) -> dict[str, Any]:
    classes = {
        "handovers": (result.handovers, result.cases_with_handover),
        "same_resource": (result.same_resource, result.cases_with_same_resource),
        "resource_not_recorded": (
            result.resource_not_recorded,
            result.cases_with_resource_not_recorded,
        ),
        "order_not_recorded": (result.order_not_recorded, result.cases_with_order_not_recorded),
    }
    return {
        "pairs": sum(pairs for pairs, _ in classes.values()),
        **{name: {"pairs": pairs, "cases": cases} for name, (pairs, cases) in classes.items()},
        "at_least": result.handovers,
        "at_most": result.handovers + result.order_not_recorded,
    }


class OrganizationResult(OrganizationResultSummary):
    schema_version: int
    config: OrganizationConfig
    events: int
    steps: int = Field(description="Events that are completed activities.")
    attributed_steps: int = Field(description="Steps that name a resource.")
    other_events: list[OrganizationOtherEvents] = Field(
        description="The other events, by lifecycle value."
    )
    cases_with_other_events: int
    cases_without_steps: int
    cases_without_resource: int = Field(
        description="Cases with a completed activity and none that names a resource."
    )
    cases_with_unattributed_step: int
    pairs: int = Field(description="Pairs of resources with a common case.")
    handover_pairs: int = Field(description="Ordered pairs with at least one handover.")
    neighbouring: Neighbouring
    returns: Returns
    dataset_fingerprint: str
    checksum: str = Field(description="SHA-256 of the canonical result.")
    library_versions: OrganizationLibraryVersions

    @classmethod
    def detailed(cls, result: rows.OrganizationResult) -> "OrganizationResult":
        return cls.model_validate(
            {
                **_analysis_summary(result),
                "schema_version": result.schema_version,
                "config": result.config,
                "events": result.events,
                "steps": result.steps,
                "attributed_steps": result.attributed_steps,
                "other_events": [
                    {"lifecycle": lifecycle, "events": events}
                    for lifecycle, events in sorted(result.other_events.items())
                ],
                "cases_with_other_events": result.cases_with_other_events,
                "cases_without_steps": result.cases_without_steps,
                "cases_without_resource": result.cases_without_resource,
                "cases_with_unattributed_step": result.cases_with_unattributed_step,
                "pairs": result.pairs,
                "handover_pairs": result.handover_pairs,
                "neighbouring": _neighbouring(result),
                "returns": {
                    "returning": result.cases_returning,
                    "order_not_recorded": result.cases_return_order_not_recorded,
                    "none": result.cases_not_returning,
                    "no_resource": result.cases_without_resource,
                },
                "dataset_fingerprint": result.dataset_fingerprint,
                "checksum": result.checksum,
                "library_versions": result.library_versions,
            }
        )


class OrganizationResultPage(BaseModel):
    items: list[OrganizationResultSummary]
    next_cursor: str | None


# --- the lists behind an analysis -------------------------------------------------------------


class OrganizationResource(BaseModel):
    """The recorded steps and cases of one resource. No measure of productivity, utilisation or
    individual performance."""

    resource: ResourceRef
    steps: int
    cases: int
    handovers_out: int
    handovers_in: int
    partners: int = Field(description="Resources with a common case.")
    cases_returned_to: int
    cases_may_return_to: int = Field(
        description="Cases whose order does not say whether they return to it."
    )

    @classmethod
    def of(cls, row: rows.OrganizationResource, labels: ResourceLabel) -> "OrganizationResource":
        return cls(
            resource=_ref(labels, {row.number: row.name}, row.number),
            steps=row.steps,
            cases=row.cases,
            handovers_out=row.handovers_out,
            handovers_in=row.handovers_in,
            partners=row.partners,
            cases_returned_to=row.cases_returned_to,
            cases_may_return_to=row.cases_may_return_to,
        )


class OrganizationResourcePage(BaseModel):
    items: list[OrganizationResource]
    next_cursor: str | None


class OrganizationPair(BaseModel):
    """Two resources with a common case, the handovers between them in each direction, and the
    cases in which both have a step."""

    a: ResourceRef
    b: ResourceRef
    handovers_ab: int
    handovers_ba: int
    cases: int

    @classmethod
    def of(
        cls, row: rows.OrganizationPair, labels: ResourceLabel, names: Mapping[int, str]
    ) -> "OrganizationPair":
        return cls(
            a=_ref(labels, names, row.a),
            b=_ref(labels, names, row.b),
            handovers_ab=row.handovers_ab,
            handovers_ba=row.handovers_ba,
            cases=row.cases,
        )


class OrganizationPairPage(BaseModel):
    items: list[OrganizationPair]
    next_cursor: str | None


ReturnClass = Literal["returns", "order_not_recorded", "none", "no_resource"]
ReturnFilter = Literal["returns", "order_not_recorded", "none", "no_resource", "without_steps"]
PairClass = Literal["handover", "same_resource", "resource_not_recorded", "order_not_recorded"]


class ResourceList(BaseModel):
    """The length of a list of resources of a case, and its first resources by number."""

    count: int
    first_resources: list[ResourceRef] = Field(description="At most 10, by number.")


class OrganizationCase(BaseModel):
    case_id: str
    steps: int
    attributed_steps: int
    other_events: int = Field(description="The case's events that are not steps.")
    resources: int = Field(description="Resources with a step in the case.")
    first_resources: list[ResourceRef] = Field(description="At most 10, by number.")
    handovers: int
    same_resource: int
    resource_not_recorded: int
    order_not_recorded: int
    returns: ReturnClass | None = Field(description="Null for a case without a completed activity.")
    returned_to: ResourceList
    may_return_to: ResourceList

    @classmethod
    def of(
        cls, row: service.CaseRow, labels: ResourceLabel, names: Mapping[int, str]
    ) -> "OrganizationCase":
        def refs(numbers: list[int]) -> list[ResourceRef]:
            return [_ref(labels, names, number) for number in numbers]

        return cls.model_validate(
            {
                "case_id": row.case_id,
                "steps": row.steps,
                "attributed_steps": row.attributed_steps,
                "other_events": row.other_events,
                "resources": row.resources,
                "first_resources": refs(row.first_resources),
                "handovers": row.handovers,
                "same_resource": row.same_resource,
                "resource_not_recorded": row.resource_not_recorded,
                "order_not_recorded": row.order_not_recorded,
                "returns": row.returns,
                "returned_to": {
                    "count": row.returned_to,
                    "first_resources": refs(row.first_returned_to),
                },
                "may_return_to": {
                    "count": row.may_return_to,
                    "first_resources": refs(row.first_may_return_to),
                },
            }
        )


class OrganizationCasePage(BaseModel):
    items: list[OrganizationCase]
    next_cursor: str | None


class Handover(BaseModel):
    """Two neighbouring steps of a case with two resources. A record is an event's position in
    the source file, as the events of a case show it."""

    case_id: str
    place: int = Field(description="The place in the case of the first of the two steps, from 1.")
    from_resource: ResourceRef = Field(alias="from")
    to: ResourceRef
    from_record: int
    to_record: int

    @classmethod
    def of(
        cls, row: rows.OrganizationHandover, labels: ResourceLabel, names: Mapping[int, str]
    ) -> "Handover":
        return cls.model_validate(
            {
                "case_id": row.case_id,
                "place": row.place,
                "from": _ref(labels, names, row.from_number),
                "to": _ref(labels, names, row.to_number),
                "from_record": row.from_record,
                "to_record": row.to_record,
            }
        )


class HandoverPage(BaseModel):
    items: list[Handover]
    next_cursor: str | None


# --- SLA rules --------------------------------------------------------------------------------


class SlaRuleCondition(BaseModel):
    attribute: str
    values: list[str]


class SlaRuleStep(BaseModel):
    activity: str


class SlaRuleDocument(BaseModel):
    """What the canonical document says, apart from its format."""

    applies_to: list[SlaRuleCondition]
    start: SlaRuleStep
    end: SlaRuleStep


class SlaRuleSummary(BaseModel):
    id: uuid.UUID
    name: str = Field(description="A label, given by the first import of this content.")
    format_version: int
    conditions: int = Field(description="How many conditions the rule has.")
    within_seconds: int
    checksum: str = Field(description="SHA-256 of the canonical document.")
    created_at: datetime

    @classmethod
    def of(cls, rule: rows.SlaRule) -> "SlaRuleSummary":
        return cls(**_rule_summary(rule))


def _rule_summary(rule: rows.SlaRule) -> dict[str, Any]:
    return {
        "id": rule.id,
        "name": rule.name,
        "format_version": rule.format_version,
        "conditions": rule.conditions,
        "within_seconds": rule.within_seconds,
        "checksum": rule.checksum,
        "created_at": rule.created_at,
    }


class SlaRule(SlaRuleSummary):
    rule: SlaRuleDocument
    submitted_sha256: str = Field(
        description="SHA-256 of the body of the first import, as it was sent."
    )
    results: int = Field(description="Stored evaluations that name the rule.")
    live_jobs: int = Field(description="Pending or running jobs that name the rule.")
    deletable: bool = Field(description="Nothing names the rule, so it can be deleted.")

    @classmethod
    def detailed(cls, detail: service.RuleDetail) -> "SlaRule":
        rule, usage = detail.rule, detail.usage
        document = json.loads(rule.document)
        return cls.model_validate(
            {
                **_rule_summary(rule),
                "rule": {name: document[name] for name in ("applies_to", "start", "end")},
                "submitted_sha256": rule.submitted_sha256,
                "results": usage.results,
                "live_jobs": usage.live_jobs,
                "deletable": usage.deletable,
            }
        )


class SlaRulePage(BaseModel):
    items: list[SlaRuleSummary]
    next_cursor: str | None


class SlaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: uuid.UUID = Field(description="The SLA rule to evaluate the dataset under.")


# --- SLA evaluations --------------------------------------------------------------------------

Verdict = Literal["met", "breached", "open", "undetermined", "not_applicable", "no_start"]
VerdictDetail = Literal[
    "end_recorded",
    "end_not_recorded",
    "order",
    "attribute",
    "other_value",
    "attribute_not_recorded",
]
Applies = Literal["yes", "no", "not_recorded"]


class SlaRuleLabel(BaseModel):
    id: uuid.UUID
    name: str


class SlaResultSummary(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    rule: SlaRuleLabel
    algorithm: str
    algorithm_version: str
    current: bool = Field(description="The result comes from the version this code computes.")
    cases: int
    applicable: int = Field(
        description="Cases to which the rule applies: met, breached, open and undetermined for "
        "an order."
    )
    met: int
    breached: int
    breached_end_not_recorded: int = Field(description="The breaches without a recorded end.")
    open: int
    undetermined_order: int = Field(
        description="Cases to which the rule applies and whose verdict depends on an order."
    )
    undetermined_attribute: int = Field(
        description="Cases of which the log does not record whether the rule applies. They are "
        "not in `applicable`."
    )
    created_at: datetime

    @classmethod
    def of(cls, stored: service.StoredEvaluation) -> "SlaResultSummary":
        return cls.model_validate(_evaluation_summary(stored))


def _applicable(result: rows.SlaResult) -> int:
    return (
        result.met
        + result.breached_end_recorded
        + result.breached_end_not_recorded
        + result.open
        + result.undetermined_order
    )


def _evaluation_summary(stored: service.StoredEvaluation) -> dict[str, Any]:
    result = stored.result
    return {
        "id": result.id,
        "dataset_id": result.dataset_id,
        "rule": {"id": result.rule_id, "name": stored.rule_name},
        "algorithm": result.algorithm,
        "algorithm_version": result.algorithm_version,
        "current": service.current_evaluation(result),
        "cases": result.cases,
        "applicable": _applicable(result),
        "met": result.met,
        "breached": result.breached_end_recorded + result.breached_end_not_recorded,
        "breached_end_not_recorded": result.breached_end_not_recorded,
        "open": result.open,
        "undetermined_order": result.undetermined_order,
        "undetermined_attribute": result.undetermined_attribute,
        "created_at": result.created_at,
    }


class SlaNotApplicable(BaseModel):
    other_value: int
    attribute_not_recorded: int


class SlaBreachedBy(BaseModel):
    end_recorded: int
    end_not_recorded: int


class SlaCompliance(BaseModel):
    """Whole numbers of cases; the API sends no share. ``decided`` 0 means there is no figure."""

    met: int
    decided: int = Field(description="Met plus breached.")
    applicable: int
    at_least: int = Field(description="The least the met cases can be: met.")
    at_most: int = Field(description="The most: met, open and undetermined for an order.")
    may_belong: int = Field(
        description="Cases of which the log does not record whether the rule applies: in neither "
        "end and not in `applicable`."
    )


class SlaChanged(BaseModel):
    """Cases in which an attribute of the rule changes after the start."""

    applicable: int
    not_applicable: int


class SlaResult(SlaResultSummary):
    schema_version: int
    config: SlaConfig
    rule_checksum: str
    within_seconds: int
    events: int
    steps: int = Field(description="Events that are completed activities.")
    no_start: int
    not_applicable: SlaNotApplicable
    breached_by: SlaBreachedBy
    compliance: SlaCompliance
    changed: SlaChanged
    dataset_fingerprint: str
    checksum: str = Field(description="SHA-256 of the canonical result.")
    library_versions: OrganizationLibraryVersions

    @classmethod
    def detailed(cls, stored: service.StoredEvaluation) -> "SlaResult":
        result = stored.result
        summary = _evaluation_summary(stored)
        return cls.model_validate(
            {
                **summary,
                "schema_version": result.schema_version,
                "config": result.config,
                "rule_checksum": result.rule_checksum,
                "within_seconds": stored.within_seconds,
                "events": result.events,
                "steps": result.steps,
                "no_start": result.no_start,
                "not_applicable": {
                    "other_value": result.not_applicable_other_value,
                    "attribute_not_recorded": result.not_applicable_not_recorded,
                },
                "breached_by": {
                    "end_recorded": result.breached_end_recorded,
                    "end_not_recorded": result.breached_end_not_recorded,
                },
                "compliance": {
                    "met": result.met,
                    "decided": result.met + summary["breached"],
                    "applicable": summary["applicable"],
                    "at_least": result.met,
                    "at_most": result.met + result.open + result.undetermined_order,
                    "may_belong": result.undetermined_attribute,
                },
                "changed": {
                    "applicable": result.changed_applicable,
                    "not_applicable": result.changed_not_applicable,
                },
                "dataset_fingerprint": result.dataset_fingerprint,
                "checksum": result.checksum,
                "library_versions": result.library_versions,
            }
        )


class SlaResultPage(BaseModel):
    items: list[SlaResultSummary]
    next_cursor: str | None


def _moment(microseconds: int | None) -> datetime | None:
    return None if microseconds is None else _EPOCH + timedelta(microseconds=microseconds)


class SlaCase(BaseModel):
    """The verdict of one case and the records it rests on."""

    case_id: str
    verdict: Verdict
    detail: VerdictDetail | None
    start_record: int | None = Field(description="The record of the first step of the start.")
    started_at: datetime | None
    end_record: int | None = Field(description="The record of the step that decided the verdict.")
    ended_at: datetime | None
    elapsed_us: int | None
    last_record: int | None = Field(
        description="For a breach without a recorded end: the record of the case's latest event."
    )
    end_at_start_instant: bool = Field(
        description="A step of the end activity shares the instant of the start."
    )
    attribute_changed: bool

    @classmethod
    def of(cls, row: rows.SlaCase) -> "SlaCase":
        return cls.model_validate(
            {
                "case_id": row.case_id,
                "verdict": row.verdict,
                "detail": row.detail,
                "start_record": row.start_record,
                "started_at": _moment(row.start_us),
                "end_record": row.end_record,
                "ended_at": _moment(row.end_us),
                "elapsed_us": row.elapsed_us,
                "last_record": row.last_record,
                "end_at_start_instant": row.end_at_start_instant,
                "attribute_changed": row.attribute_changed,
            }
        )


class SlaCasePage(BaseModel):
    items: list[SlaCase]
    next_cursor: str | None
