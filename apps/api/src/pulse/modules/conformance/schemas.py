"""HTTP contract of conformance checking: reference models, check jobs and results.

Times are UTC. A stored model is its summary and the block of its canonical document. Every list is
``items`` and ``next_cursor``. A figure of a result is whole numbers: no share, ratio or
percentage is sent.
"""

import json
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pulse.errors import ProblemDetail
from pulse.modules.conformance import models as rows
from pulse.modules.conformance import service

# --- the refusal of a document ---------------------------------------------------------------

RefusalRule = Literal[
    "not_json",
    "duplicate_member",
    "wrong_shape",
    "unsupported_format",
    "invalid_name",
    "too_many_blocks",
    "too_deep",
    "empty_block",
    "empty_repetition",
    "too_many_states",
]
# Whose limit ``limit`` is, for ``too_many_states``. A further limit of that rule is one more value.
ExceededLimit = Literal["built_states", "transitions", "state_size"]


class ReferenceModelProblem(ProblemDetail):
    """Why a document is refused (ADR-0044, rules 2 to 11). No member holds a submitted value."""

    rule: RefusalRule
    limit: int | None = Field(description="The limit that was passed. Null for a rule without one.")
    exceeded: ExceededLimit | None = Field(
        description="For `too_many_states`: which limit `limit` is. Null for every other rule."
    )
    count: int | None = Field(description="For `too_many_blocks`: the number of blocks.")
    position: str | None = Field(
        description="A JSON Pointer (RFC 6901) to the value that breaks the rule, cut back to the "
        'format\'s own members; `""` is the whole document. Null for a rule without one.'
    )


# --- the blocks of a model -------------------------------------------------------------------


class _Block(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ActivityBlock(_Block):
    activity: str


class SequenceBlock(_Block):
    sequence: list["Block"]


class ChoiceBlock(_Block):
    choice: list["Block"]


class ParallelBlock(_Block):
    parallel: list["Block"]


class RepeatBlock(_Block):
    repeat: "Block"


class OptionalBlock(_Block):
    optional: "Block"


type Block = (
    ActivityBlock | SequenceBlock | ChoiceBlock | ParallelBlock | RepeatBlock | OptionalBlock
)

for _kind in (SequenceBlock, ChoiceBlock, ParallelBlock, RepeatBlock, OptionalBlock):
    _kind.model_rebuild()


# --- reference models ------------------------------------------------------------------------


class ReferenceModelSummary(BaseModel):
    id: uuid.UUID
    name: str = Field(description="A label, given by the first import of this content.")
    format_version: int
    blocks: int = Field(description="The blocks of the model, activities included.")
    activities: int = Field(description="Distinct activity names.")
    states: int = Field(description="The states of the model's runs (ADR-0044).")
    shortest_run: int = Field(description="The fewest steps of any run.")
    checksum: str = Field(description="SHA-256 of the canonical document.")
    created_at: datetime

    @classmethod
    def of(cls, model: rows.ReferenceModel) -> "ReferenceModelSummary":
        return cls(**_summary(model))


def _summary(model: rows.ReferenceModel) -> dict[str, Any]:
    return {
        "id": model.id,
        "name": model.name,
        "format_version": model.format_version,
        "blocks": model.blocks,
        "activities": model.activities,
        "states": model.states,
        "shortest_run": model.shortest_run,
        "checksum": model.checksum,
        "created_at": model.created_at,
    }


class ReferenceModel(ReferenceModelSummary):
    model: Block = Field(description="The block of the canonical document, as it was written.")
    submitted_sha256: str = Field(
        description="SHA-256 of the body of the first import, as it was sent."
    )
    results: int = Field(description="Stored results that name the model.")
    live_jobs: int = Field(description="Pending or running jobs that name the model.")
    deletable: bool = Field(description="Nothing names the model, so it can be deleted.")

    @classmethod
    def detailed(cls, detail: service.ModelDetail) -> "ReferenceModel":
        model, usage = detail.model, detail.usage
        return cls.model_validate(
            {
                **_summary(model),
                "model": json.loads(model.document)["model"],
                "submitted_sha256": model.submitted_sha256,
                "results": usage.results,
                "live_jobs": usage.live_jobs,
                "deletable": usage.deletable,
            }
        )


class ReferenceModelPage(BaseModel):
    items: list[ReferenceModelSummary]
    next_cursor: str | None


# --- the request of a check ------------------------------------------------------------------


class CheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: uuid.UUID = Field(description="The reference model to check the dataset against.")


# --- jobs ------------------------------------------------------------------------------------


class ConformanceCheckConfig(BaseModel):
    per_form: int = Field(description="Budget: pairs of the check of one form.")
    per_result: int = Field(description="Budget: pairs of all the checks of one result.")


class ConformanceAlignmentConfig(BaseModel):
    cost: str
    order: str
    per_form: int = Field(description="Budget: the size of the alignment search of one form.")
    per_result: int = Field(description="Budget: the size of all the searches of one result.")


class ConformanceConfig(BaseModel):
    """What was asked for. It is part of a result's identity (ADR-0046)."""

    steps: str
    orders: str
    check: ConformanceCheckConfig
    alignment: ConformanceAlignmentConfig


class ConformanceJobError(BaseModel):
    code: str
    detail: str = Field(description="The fixed text of the code.")


class ConformanceJobTimings(BaseModel):
    """Milliseconds per stage of the attempt that completed the job."""

    retrieval_ms: int | None = None
    model_ms: int | None = None
    forms_ms: int | None = None
    checks_ms: int | None = None
    alignments_ms: int | None = None
    verification_ms: int | None = None
    serialization_ms: int | None = None
    persistence_ms: int | None = None
    end_to_end_ms: int | None = None


class ConformanceJob(BaseModel):
    id: uuid.UUID
    status: rows.ConformanceStatus
    dataset_id: uuid.UUID
    model_id: uuid.UUID
    outcome_id: uuid.UUID | None = Field(description="The result, once the job is completed.")
    config: ConformanceConfig
    algorithm: str
    algorithm_version: str
    attempts: int
    error: ConformanceJobError | None
    timings: ConformanceJobTimings | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def of(cls, job: rows.ConformanceJob) -> "ConformanceJob":
        return cls(
            id=job.id,
            status=job.status,
            dataset_id=job.dataset_id,
            model_id=job.model_id,
            outcome_id=service.outcome_id_of(job),
            config=ConformanceConfig.model_validate(job.config),
            algorithm=job.algorithm,
            algorithm_version=job.algorithm_version,
            attempts=job.attempts,
            error=ConformanceJobError(code=job.error_code, detail=job.error_detail or "")
            if job.error_code is not None
            else None,
            timings=ConformanceJobTimings.model_validate(job.timings)
            if job.timings is not None
            else None,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )


# --- results ---------------------------------------------------------------------------------


class Count(BaseModel):
    """One stored number of cases and one of forms."""

    cases: int
    forms: int


class ConformanceDeviating(Count):
    may_be_incomplete: Count = Field(description="Deviating, and may only be incomplete.")
    cannot_be_completed: Count = Field(description="Deviating, and no steps can complete it.")


class ConformanceUndetermined(Count):
    order: Count = Field(description="The verdict depends on an order that the log does not say.")
    limit_form: Count = Field(description="The check of the form reached its budget.")
    limit_result: Count = Field(description="The budget of the whole result was used up.")


class ConformanceVerdicts(BaseModel):
    """The three verdicts of the cases with a completed activity. No case has two of them, and
    an undetermined case is never counted as conforming."""

    conforming: Count
    deviating: ConformanceDeviating
    undetermined: ConformanceUndetermined


class CaseFitness(BaseModel):
    """Whole numbers of cases; the API sends no share. ``decided`` 0 means there is no figure."""

    conforming: int
    decided: int = Field(description="Conforming plus deviating.")
    with_steps: int = Field(description="Cases with a completed activity.")
    at_least: int = Field(description="The least the conforming cases can be: conforming.")
    at_most: int = Field(description="The most: conforming plus undetermined.")


class AlignmentLeftOut(BaseModel):
    undetermined: int = Field(description="Cases without a verdict.")
    not_listed: int = Field(description="Deviating cases whose changes were not computed.")


class AlignmentFitness(BaseModel):
    """Changes against the worst case, over ``cases``. ``cases`` 0 means there is no figure."""

    cost: int
    worst: int
    cases: int = Field(description="The cases that the two numbers cover.")
    left_out: AlignmentLeftOut


class ConformanceBudgetUse(BaseModel):
    per_form: int
    per_result: int
    used: int
    left_out_form: Count = Field(description="Left out by the budget of one form.")
    left_out_result: Count = Field(description="Left out by the budget of the result.")


class ConformanceBudgets(BaseModel):
    check: ConformanceBudgetUse = Field(description="Left out: no verdict.")
    alignment: ConformanceBudgetUse = Field(description="Left out: deviating, changes not listed.")


class ConformanceOtherEvents(BaseModel):
    lifecycle: str
    events: int


class ConformanceLibraryVersions(BaseModel):
    pulse: str
    python: str
    polars: str


class ConformanceModelLabel(BaseModel):
    id: uuid.UUID
    name: str


class ConformanceResultSummary(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    model: ConformanceModelLabel
    algorithm: str
    algorithm_version: str
    current: bool = Field(description="The result comes from the version this code computes.")
    cases: int
    cases_with_steps: int = Field(description="Cases with a completed activity.")
    conforming: int
    deviating: int
    deviating_may_be_incomplete: int = Field(
        description="Deviating cases that may only be incomplete. The other deviating cases "
        "cannot be completed."
    )
    undetermined: int
    undetermined_order: int = Field(
        description="Undetermined cases whose verdict depends on an order that the log does not "
        "say."
    )
    undetermined_limit: int = Field(
        description="Undetermined cases that were not checked, by the limit for one form or for "
        "the whole result."
    )
    created_at: datetime

    @classmethod
    def of(cls, stored: service.StoredResult) -> "ConformanceResultSummary":
        return cls(**_result_summary(stored))


def _result_summary(stored: service.StoredResult) -> dict[str, Any]:
    result = stored.result
    return {
        "id": result.id,
        "dataset_id": result.dataset_id,
        "model": {"id": result.model_id, "name": stored.model_name},
        "algorithm": result.algorithm,
        "algorithm_version": result.algorithm_version,
        "current": service.current(result),
        "cases": result.cases,
        "cases_with_steps": result.cases - result.cases_without_steps,
        "conforming": result.conforming,
        "deviating": result.deviating,
        "deviating_may_be_incomplete": result.deviating_may_be_incomplete,
        "undetermined": _undetermined(result),
        "undetermined_order": result.undetermined_order,
        "undetermined_limit": result.undetermined_limit_form + result.undetermined_limit_result,
        "created_at": result.created_at,
    }


def _undetermined(result: rows.ConformanceResult) -> int:
    return (
        result.undetermined_order
        + result.undetermined_limit_form
        + result.undetermined_limit_result
    )


def _verdicts(result: rows.ConformanceResult) -> dict[str, Any]:
    order = {"cases": result.undetermined_order, "forms": result.forms_undetermined_order}
    limit_form = {
        "cases": result.undetermined_limit_form,
        "forms": result.forms_undetermined_limit_form,
    }
    limit_result = {
        "cases": result.undetermined_limit_result,
        "forms": result.forms_undetermined_limit_result,
    }
    return {
        "conforming": {"cases": result.conforming, "forms": result.forms_conforming},
        "deviating": {
            "cases": result.deviating,
            "forms": result.forms_deviating,
            "may_be_incomplete": {
                "cases": result.deviating_may_be_incomplete,
                "forms": result.forms_deviating_may_be_incomplete,
            },
            "cannot_be_completed": {
                "cases": result.deviating - result.deviating_may_be_incomplete,
                "forms": result.forms_deviating - result.forms_deviating_may_be_incomplete,
            },
        },
        "undetermined": {
            "cases": _undetermined(result),
            "forms": result.forms_undetermined_order
            + result.forms_undetermined_limit_form
            + result.forms_undetermined_limit_result,
            "order": order,
            "limit_form": limit_form,
            "limit_result": limit_result,
        },
    }


def _budgets(result: rows.ConformanceResult, config: ConformanceConfig) -> dict[str, Any]:
    return {
        "check": {
            "per_form": config.check.per_form,
            "per_result": config.check.per_result,
            "used": result.check_pairs_used,
            "left_out_form": {
                "cases": result.undetermined_limit_form,
                "forms": result.forms_undetermined_limit_form,
            },
            "left_out_result": {
                "cases": result.undetermined_limit_result,
                "forms": result.forms_undetermined_limit_result,
            },
        },
        "alignment": {
            "per_form": config.alignment.per_form,
            "per_result": config.alignment.per_result,
            "used": result.alignment_size_used,
            "left_out_form": {
                "cases": result.not_listed_form,
                "forms": result.forms_not_listed_form,
            },
            "left_out_result": {
                "cases": result.not_listed_result,
                "forms": result.forms_not_listed_result,
            },
        },
    }


class ConformanceResult(ConformanceResultSummary):
    schema_version: int
    config: ConformanceConfig
    model_checksum: str
    events: int
    steps: int = Field(description="Events that are completed activities.")
    other_events: list[ConformanceOtherEvents] = Field(
        description="The other events, by lifecycle value."
    )
    cases_without_steps: int
    cases_with_other_events: int
    activities: int
    activities_not_in_model: int
    activities_not_in_log: int
    forms: int = Field(description="Distinct forms among the cases.")
    model_states: int
    shortest_run: int
    verdicts: ConformanceVerdicts
    case_fitness: CaseFitness
    alignment_fitness: AlignmentFitness
    budgets: ConformanceBudgets
    dataset_fingerprint: str
    checksum: str = Field(description="SHA-256 of the canonical result.")
    library_versions: ConformanceLibraryVersions

    @classmethod
    def detailed(cls, stored: service.StoredResult) -> "ConformanceResult":
        result = stored.result
        config = ConformanceConfig.model_validate(result.config)
        undetermined = _undetermined(result)
        return cls.model_validate(
            {
                **_result_summary(stored),
                "schema_version": result.schema_version,
                "config": config,
                "model_checksum": result.model_checksum,
                "events": result.events,
                "steps": result.steps,
                "other_events": [
                    {"lifecycle": lifecycle, "events": events}
                    for lifecycle, events in sorted(result.other_events.items())
                ],
                "cases_without_steps": result.cases_without_steps,
                "cases_with_other_events": result.cases_with_other_events,
                "activities": result.activities,
                "activities_not_in_model": result.activities_not_in_model,
                "activities_not_in_log": result.activities_not_in_log,
                "forms": result.forms,
                "model_states": result.model_states,
                "shortest_run": result.shortest_run,
                "verdicts": _verdicts(result),
                "case_fitness": {
                    "conforming": result.conforming,
                    "decided": result.conforming + result.deviating,
                    "with_steps": result.cases - result.cases_without_steps,
                    "at_least": result.conforming,
                    "at_most": result.conforming + undetermined,
                },
                "alignment_fitness": {
                    "cost": result.alignment_cost,
                    "worst": result.alignment_worst,
                    "cases": result.aligned_cases,
                    "left_out": {
                        "undetermined": undetermined,
                        "not_listed": result.not_listed_form + result.not_listed_result,
                    },
                },
                "budgets": _budgets(result, config),
                "dataset_fingerprint": result.dataset_fingerprint,
                "checksum": result.checksum,
                "library_versions": result.library_versions,
            }
        )


class ConformanceResultPage(BaseModel):
    items: list[ConformanceResultSummary]
    next_cursor: str | None


# --- the lists behind a result ---------------------------------------------------------------

Verdict = Literal["conforming", "deviating", "undetermined"]
CaseVerdict = Literal["conforming", "deviating", "undetermined", "without_steps"]
Reason = Literal["order", "limit"]
# Which budget stopped a check, and which left a deviating form without an alignment: each can
# gain a value of its own.
LimitScope = Literal["form", "result"]
NotListedScope = Literal["form", "result"]
DeviationKind = Literal["extra", "missing"]
MoveKind = Literal["synchronous", "extra", "missing"]


class FormRef(BaseModel):
    """A form of a result: its instants, each with its steps in name order. The names of the
    first steps are sent; ``step_count`` says how many steps there are."""

    number: int = Field(description="The form's place in form order, from 1.")
    step_count: int
    instants: list[int] = Field(description="The number of steps of each instant, in order.")
    first_steps: list[str] = Field(description="The names of the first steps, at most 30.")
    cases: int

    @classmethod
    def of(cls, form: service.FormRow) -> "FormRef":
        return cls(**_form_ref(form))


def _form_ref(form: service.FormRow) -> dict[str, Any]:
    return {
        "number": form.number,
        "step_count": form.step_count,
        "instants": form.instants,
        "first_steps": form.first_steps,
        "cases": form.cases,
    }


class ConformanceForm(FormRef):
    order_dependent: bool = Field(description="The log allows more than one order of the steps.")
    verdict: Verdict
    reason: Reason | None = Field(description="Why the form is undetermined.")
    limit_scope: LimitScope | None = Field(description="Which budget stopped the check.")
    may_be_incomplete: bool | None = Field(description="The mark of a deviating form.")
    pairs: int | None = Field(description="The reachable pairs of a completed check of orders.")
    cost: int | None = Field(
        description="The changes of a deviating form. Null when its alignment was not computed."
    )
    not_listed: NotListedScope | None = Field(
        description="Which budget left a deviating form without an alignment."
    )

    @classmethod
    def of(cls, form: service.FormRow) -> "ConformanceForm":
        return cls.model_validate(
            {
                **_form_ref(form),
                "order_dependent": form.order_dependent,
                "verdict": form.verdict,
                "reason": form.reason,
                "limit_scope": form.limit_scope,
                "may_be_incomplete": form.may_be_incomplete,
                "pairs": form.pairs,
                "cost": form.cost,
                "not_listed": form.not_listed,
            }
        )


class ConformanceFormPage(BaseModel):
    items: list[ConformanceForm]
    next_cursor: str | None


class FormStep(BaseModel):
    place: int = Field(description="The place in the form's steps, from 1.")
    instant: int = Field(description="The number of the instant in the form, from 1.")
    activity: str


class FormStepPage(BaseModel):
    items: list[FormStep]
    next_cursor: str | None


class AlignmentMove(BaseModel):
    place: int = Field(description="The place among all moves of the alignment, from 1.")
    kind: MoveKind
    activity: str
    instant: int | None = Field(
        description="The instant of the step that the move reads. A missing move reads none."
    )


class AlignmentMovePage(BaseModel):
    items: list[AlignmentMove]
    next_cursor: str | None


class ConformanceActivity(BaseModel):
    """An activity of the log or the model. The deviations are those of the deviating cases
    whose alignment was computed."""

    number: int
    activity: str
    in_model: bool
    steps: int = Field(description="Its steps in the log. 0: only the model names it.")
    extra: int
    extra_cases: int
    missing: int
    missing_cases: int

    @classmethod
    def of(cls, row: rows.ConformanceActivity) -> "ConformanceActivity":
        return cls(
            number=row.number,
            activity=row.activity,
            in_model=row.in_model,
            steps=row.steps,
            extra=row.extra,
            extra_cases=row.extra_cases,
            missing=row.missing,
            missing_cases=row.missing_cases,
        )


class ConformanceActivityPage(BaseModel):
    items: list[ConformanceActivity]
    next_cursor: str | None


class ConformanceCase(BaseModel):
    case_id: str
    form: FormRef | None = Field(description="Null for a case without a completed activity.")
    verdict: Verdict | None
    reason: Reason | None
    limit_scope: LimitScope | None
    may_be_incomplete: bool | None
    cost: int | None = Field(description="The number of the case's deviations, when listed.")
    not_listed: NotListedScope | None
    other_events: int = Field(description="The case's events that are not steps.")

    @classmethod
    def of(cls, case: service.CaseRow) -> "ConformanceCase":
        form = case.form
        return cls.model_validate(
            {
                "case_id": case.case_id,
                "form": None if form is None else FormRef.of(form),
                "verdict": case.verdict,
                "reason": case.reason,
                "limit_scope": case.limit_scope,
                "may_be_incomplete": case.may_be_incomplete,
                "cost": None if form is None else form.cost,
                "not_listed": None if form is None else form.not_listed,
                "other_events": case.other_events,
            }
        )


class ConformanceCasePage(BaseModel):
    items: list[ConformanceCase]
    next_cursor: str | None


class Deviation(BaseModel):
    """One change that separates a case from the model. A record is an event's position in the
    source file, as the events of a case show it."""

    place: int = Field(description="The place of the move in the form's alignment.")
    kind: DeviationKind
    activity: str
    record: int | None = Field(description="The record of an extra step.")
    before_record: int | None = Field(
        description="For a missing step: the record of the nearest step before it."
    )
    after_record: int | None = Field(
        description="For a missing step: the record of the nearest step after it."
    )


class DeviationPage(BaseModel):
    items: list[Deviation]
    next_cursor: str | None
