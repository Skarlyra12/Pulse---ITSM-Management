"""Public interface of Organizational Intelligence: organisational analyses (ADR-0047) and SLA
rules and evaluations (ADR-0049), both stored computations (ADR-0050).

An analysis of a dataset, and an evaluation of a dataset under a rule, are jobs of the worker.
Identical requests share one job, and a request whose result is stored already is answered with
the job of that result. A stored result is immutable, and every total of it is a stored column:
nothing is counted per request. A rule is read by the engine off the event loop, refused with the
rule of the format that it breaks, or stored once: the same content is the same rule, under the
name it was first given. It leaves only while no result and no live job names it.

The lists behind a result are keyset pages of its rows, each in a total order. A resource is
addressed by its number in a result. Its name is returned here as recorded, and the schemas of the
API send it only through ``pulse.pseudonyms``. These are counts of recorded steps and cases: no
measure of productivity, utilisation or individual performance.

Every read runs under ``PULSE_PROVENANCE_TIMEOUT_MS`` (this transaction only). No error and no
log line of this module holds a submitted value, a resource name, an activity name or a case ID.
"""

import hashlib
import uuid
from collections.abc import AsyncIterator, Iterable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from typing import Any

import structlog
from fastapi.concurrency import run_in_threadpool
from psycopg.errors import LockNotAvailable, QueryCanceled
from sqlalchemy import ColumnElement, Select, and_, func, or_, select, text, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError, IntegrityError, NoResultFound
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from pulse.config import Settings
from pulse.errors import PulseError
from pulse.http_limits import BodyTooLargeError
from pulse.leasing import JobQueue
from pulse.modules.event_logs import service as event_logs
from pulse.modules.organization.engine import (
    FORMAT_VERSION,
    NETWORK_ALGORITHM,
    NETWORK_ALGORITHM_VERSION,
    NETWORK_CONFIG,
    SCHEMA_VERSION,
    SLA_ALGORITHM,
    SLA_ALGORITHM_VERSION,
    SLA_CONFIG,
    Rule,
    RuleLimits,
    RuleRefused,
    read_rule,
)
from pulse.modules.organization.identity import (
    analysis_cache_key,
    analysis_id_for,
    evaluation_cache_key,
    evaluation_id_for,
    rule_id_for,
)
from pulse.modules.organization.models import (
    OrganizationCase,
    OrganizationHandover,
    OrganizationJob,
    OrganizationKind,
    OrganizationPair,
    OrganizationResource,
    OrganizationResult,
    OrganizationStatus,
    SlaCase,
    SlaResult,
    SlaRule,
)

__all__ = [
    "FIRST_RESOURCES",
    "VERDICT_DETAILS",
    "CaseRow",
    "CaseSelection",
    "DatasetTooLargeError",
    "HandoverSelection",
    "InvalidOrganizationRequestError",
    "InvalidSlaRequestError",
    "Listing",
    "OrganizationJobNotFoundError",
    "OrganizationResultNotFoundError",
    "PairSelection",
    "RuleDetail",
    "RuleUsage",
    "SlaCaseSelection",
    "SlaResultNotFoundError",
    "SlaRuleInUseError",
    "SlaRuleNotFoundError",
    "SlaRuleNotValidError",
    "StoredEvaluation",
    "UnknownResourceError",
    "current_analysis",
    "current_evaluation",
    "delete_rule",
    "get_analysis",
    "get_evaluation",
    "get_job",
    "get_rule",
    "handover_key",
    "import_rule",
    "list_analyses_of_dataset",
    "list_cases",
    "list_evaluations_of_dataset",
    "list_handovers",
    "list_pairs",
    "list_resources",
    "list_rules",
    "list_sla_cases",
    "outcome_id_of",
    "request_analysis",
    "request_evaluation",
]

logger = structlog.get_logger("pulse.organization")

FIRST_RESOURCES = 10  # the resources of a case that a row names; the others are counted

# The details that each verdict can have (ADR-0049). The other verdicts have none.
VERDICT_DETAILS: Mapping[str, tuple[str, ...]] = {
    "breached": ("end_recorded", "end_not_recorded"),
    "undetermined": ("order", "attribute"),
    "not_applicable": ("other_value", "attribute_not_recorded"),
}
# The verdicts of each side of "does the rule apply".
_APPLIES_VERDICTS: Mapping[str, tuple[str, ...]] = {
    "yes": ("met", "breached", "open", "undetermined"),
    "no": ("not_applicable",),
    "not_recorded": ("undetermined",),
}


class SlaRuleNotValidError(PulseError):
    """A document that rules 2 to 11 refuse. The extensions are the engine's answer, which holds
    no submitted value; a member that a rule does not have is null."""

    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "SLA rule not valid"
    code = "sla-rule-not-valid"

    def __init__(self, refused: RuleRefused) -> None:
        super().__init__(
            f"The document is refused by the rule `{refused.rule}`.",
            {
                "rule": refused.rule,
                "limit": refused.limit,
                "count": refused.count,
                "position": refused.position,
            },
        )


class SlaRuleNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "SLA rule not found"
    code = "sla-rule-not-found"


class SlaRuleInUseError(PulseError):
    status = HTTPStatus.CONFLICT
    title = "SLA rule in use"
    code = "sla-rule-in-use"


class OrganizationJobNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Organization job not found"
    code = "organization-job-not-found"


class OrganizationResultNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Organization result not found"
    code = "organization-result-not-found"


class SlaResultNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "SLA result not found"
    code = "sla-result-not-found"


class DatasetTooLargeError(PulseError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Dataset exceeds the event limit"
    code = "dataset-too-large"


class InvalidOrganizationRequestError(PulseError):
    """The detail says which rule was broken, never what was submitted."""

    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Invalid organization request"
    code = "invalid-organization-request"


class InvalidSlaRequestError(PulseError):
    """The detail says which rule was broken, never what was submitted."""

    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Invalid SLA request"
    code = "invalid-sla-request"


class UnknownResourceError(PulseError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Resource not in the result"
    code = "unknown-resource"


@dataclass(frozen=True)
class RuleUsage:
    """What names a rule: its stored results, and its jobs that are pending or running."""

    results: int
    live_jobs: int

    @property
    def deletable(self) -> bool:
        return not (self.results or self.live_jobs)


@dataclass(frozen=True)
class RuleDetail:
    rule: SlaRule
    usage: RuleUsage


@dataclass(frozen=True)
class StoredEvaluation:
    """A stored evaluation, with the label and the time limit of its rule."""

    result: SlaResult
    rule_name: str
    within_seconds: int


@dataclass(frozen=True)
class Listing[Row]:
    """The rows of one page of a list behind a result, before the answer is measured."""

    dataset_id: uuid.UUID
    rows: Sequence[Row]
    names: Mapping[int, str]  # the recorded names behind the resource numbers of the rows
    more: bool  # rows follow the last of these


def outcome_id_of(job: OrganizationJob) -> uuid.UUID | None:
    """The stored result of a completed job: the UUIDv5 of its cache key."""
    if job.status is not OrganizationStatus.COMPLETED:
        return None
    if job.kind is OrganizationKind.SLA:
        return evaluation_id_for(job.cache_key)
    return analysis_id_for(job.cache_key)


def current_analysis(result: OrganizationResult) -> bool:
    """Whether the analysis comes from the version that this code computes."""
    return (result.algorithm, result.algorithm_version, result.schema_version) == (
        NETWORK_ALGORITHM,
        NETWORK_ALGORITHM_VERSION,
        SCHEMA_VERSION,
    )


def current_evaluation(result: SlaResult) -> bool:
    return (result.algorithm, result.algorithm_version, result.schema_version) == (
        SLA_ALGORITHM,
        SLA_ALGORITHM_VERSION,
        SCHEMA_VERSION,
    )


@asynccontextmanager
async def _bounded(session: AsyncSession, timeout_ms: int) -> AsyncIterator[None]:
    """Run under the provenance statement timeout (this transaction only), with the same problem
    as the event provenance queries."""
    await session.execute(text(f"SET LOCAL statement_timeout = {int(timeout_ms)}"))
    try:
        yield
    except DBAPIError as exc:
        if isinstance(exc.orig, QueryCanceled):
            raise event_logs.ProvenanceTimeoutError(
                f"The query was stopped after {timeout_ms} ms."
            ) from exc
        raise


# --- rules -----------------------------------------------------------------------------------


def _no_rule(rule_id: uuid.UUID) -> SlaRuleNotFoundError:
    return SlaRuleNotFoundError(f"No SLA rule with id {rule_id}.")


async def _usage(session: AsyncSession, rule_id: uuid.UUID) -> RuleUsage:
    results = await session.scalar(
        select(func.count()).select_from(SlaResult).where(SlaResult.rule_id == rule_id)
    )
    live_jobs = await session.scalar(
        select(func.count())
        .select_from(OrganizationJob)
        .where(
            OrganizationJob.rule_id == rule_id,
            OrganizationJob.status.in_([OrganizationStatus.PENDING, OrganizationStatus.RUNNING]),
        )
    )
    return RuleUsage(results=results or 0, live_jobs=live_jobs or 0)


async def _store(session: AsyncSession, rule: Rule, submitted_sha256: str) -> bool:
    """Insert the rule unless its content is stored already; whether this call stored it."""
    statement = (
        pg_insert(SlaRule)
        .values(
            id=rule_id_for(rule.checksum),
            name=rule.name,
            format_version=FORMAT_VERSION,
            document=rule.canonical.decode(),
            checksum=rule.checksum,
            submitted_sha256=submitted_sha256,
            conditions=len(rule.conditions),
            within_seconds=rule.within_seconds,
        )
        .on_conflict_do_nothing()  # the ID follows from the checksum: either names this content
        .returning(SlaRule.id)
    )
    try:
        inserted = await session.scalar(statement)
        await session.commit()
    except DBAPIError as exc:
        # The message of this error quotes the statement's values, the name and the document
        # among them, and must not reach the server log.
        state = getattr(exc.orig, "sqlstate", None)
        cause = f"SQLSTATE {state}" if state else f"no SQLSTATE, {type(exc.orig).__name__}"
        msg = f"an SLA rule could not be stored ({cause})"
        raise RuntimeError(msg) from None
    return inserted is not None


async def import_rule(
    session: AsyncSession, settings: Settings, body: bytes
) -> tuple[RuleDetail, bool]:
    """Read a submitted document and store its rule once; (rule, created).

    The engine's rules are the only ones (ADR-0049). Reading runs off the event loop.
    """
    limits = RuleLimits(
        max_bytes=settings.sla_rule_max_bytes, max_field_length=settings.max_field_length
    )
    try:
        rule = await run_in_threadpool(read_rule, body, limits)
    except RuleRefused as refused:
        if refused.rule == "too_large":  # the platform's body limit answers before this
            raise BodyTooLargeError(
                f"This endpoint accepts at most {limits.max_bytes} bytes."
            ) from None
        raise SlaRuleNotValidError(refused) from None
    submitted_sha256 = hashlib.sha256(body).hexdigest()
    for _ in range(3):  # a stored rule can be deleted between our insert and our read
        created = await _store(session, rule, submitted_sha256)
        async with _bounded(session, settings.provenance_timeout_ms):
            found = await session.get(SlaRule, rule_id_for(rule.checksum))
            if found is not None:
                return RuleDetail(found, await _usage(session, found.id)), created
        await session.commit()
    msg = "could not settle on an SLA rule"
    raise RuntimeError(msg)


async def get_rule(session: AsyncSession, rule_id: uuid.UUID, timeout_ms: int) -> RuleDetail:
    async with _bounded(session, timeout_ms):
        found = await session.get(SlaRule, rule_id)
        if found is None:
            raise _no_rule(rule_id)
        return RuleDetail(found, await _usage(session, rule_id))


async def list_rules(
    session: AsyncSession,
    *,
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
    timeout_ms: int,
) -> tuple[Sequence[SlaRule], bool]:
    """The rules, newest first, then by ID: a total order. Documents are not read."""
    query = select(SlaRule).options(defer(SlaRule.document, raiseload=True))
    if after is not None:
        query = query.where(tuple_(SlaRule.created_at, SlaRule.id) < after)
    ordered = query.order_by(SlaRule.created_at.desc(), SlaRule.id.desc())
    async with _bounded(session, timeout_ms):
        rows = (await session.scalars(ordered.limit(limit + 1))).all()
    return rows[:limit], len(rows) > limit


async def _in_use(
    session: AsyncSession, rule_id: uuid.UUID, *, held: bool = False
) -> SlaRuleInUseError:
    usage = await _usage(session, rule_id)
    # A held lock refuses also a rule that nothing names yet, so the counts alone give no reason.
    reason = "A request or a publication of an evaluation holds the rule at this moment. "
    return SlaRuleInUseError(
        f"{reason if held else ''}"
        f"The rule is named by {usage.results} results and {usage.live_jobs} jobs that are "
        "pending or running.",
        {"results": usage.results, "live_jobs": usage.live_jobs},
    )


async def delete_rule(session: AsyncSession, rule_id: uuid.UUID, timeout_ms: int) -> None:
    """Delete a rule that nothing names. The row is locked first, without waiting: the request
    and the publication of an evaluation hold it, and a deletion that meets one is refused."""
    held = False
    async with _bounded(session, timeout_ms):
        try:
            found = await session.scalar(
                select(SlaRule).where(SlaRule.id == rule_id).with_for_update(nowait=True)
            )
        except DBAPIError as exc:
            if not isinstance(exc.orig, LockNotAvailable):
                raise
            held = True
        else:
            if found is None:
                raise _no_rule(rule_id)
            if not (await _usage(session, rule_id)).deletable:
                raise await _in_use(session, rule_id)
            await session.delete(found)
            await session.commit()
    if held:
        await session.rollback()  # the failed statement ended the transaction
        async with _bounded(session, timeout_ms):
            raise await _in_use(session, rule_id, held=True)


# --- jobs ------------------------------------------------------------------------------------


async def _within_limit(
    session: AsyncSession, settings: Settings, dataset_id: uuid.UUID
) -> event_logs.DatasetIdentity:
    identity = await event_logs.get_dataset_identity(session, dataset_id)
    if identity.event_count > settings.organization_max_events:
        raise DatasetTooLargeError(
            f"The dataset has {identity.event_count} events; the limit is "
            f"{settings.organization_max_events}."
        )
    return identity


def _new_job(values: dict[str, Any]) -> Any:
    """The insert of a job, unless a job with its cache key is live or completed."""
    return (
        pg_insert(OrganizationJob)
        .values(**values, status=OrganizationStatus.PENDING, attempts=0)
        .on_conflict_do_nothing(
            index_elements=[OrganizationJob.cache_key], index_where=text("status <> 'failed'")
        )
        .returning(OrganizationJob.id)
    )


async def _live_job(session: AsyncSession, cache_key: str) -> OrganizationJob | None:
    found: OrganizationJob | None = await session.scalar(
        select(OrganizationJob).where(
            OrganizationJob.cache_key == cache_key,
            OrganizationJob.status != OrganizationStatus.FAILED,
        )
    )
    return found


async def _enqueue(queue: JobQueue, job_id: uuid.UUID) -> None:
    try:
        await run_in_threadpool(queue.enqueue, job_id)
    except Exception:  # broker down: the reconciler hands the job over later
        logger.warning("organization.enqueue_deferred", job_id=str(job_id), exc_info=True)


async def request_analysis(
    session: AsyncSession, settings: Settings, queue: JobQueue, dataset_id: uuid.UUID
) -> tuple[OrganizationJob, bool]:
    """The job of the analysis of this dataset, created if needed; (job, created).

    Identical concurrent requests share one job (a partial unique index on the cache key), and a
    completed job stays the answer for its inputs. A failed job does not block a new request.
    """
    identity = await _within_limit(session, settings, dataset_id)
    fingerprint = identity.fingerprint()
    key = analysis_cache_key(fingerprint)
    for _ in range(3):  # a live job can fail between our insert and our read
        job_id = uuid.uuid4()
        try:
            async with _bounded(session, settings.provenance_timeout_ms):
                inserted = await session.scalar(
                    _new_job(
                        {
                            "id": job_id,
                            "dataset_id": dataset_id,
                            "kind": OrganizationKind.ORGANIZATION,
                            "cache_key": key,
                            "dataset_fingerprint": fingerprint,
                            "algorithm": NETWORK_ALGORITHM,
                            "algorithm_version": NETWORK_ALGORITHM_VERSION,
                            "config": NETWORK_CONFIG,
                        }
                    )
                )
                await session.commit()
        except IntegrityError:
            await session.rollback()
            # 404 when the dataset was deleted after its identity was read.
            await event_logs.get_dataset_identity(session, dataset_id)
            raise
        if inserted is not None:
            await _enqueue(queue, job_id)
            return await get_job(session, job_id, settings.provenance_timeout_ms), True
        async with _bounded(session, settings.provenance_timeout_ms):
            existing = await _live_job(session, key)
        if existing is not None:
            return existing, False
        await session.commit()
    msg = "could not settle on an organization job"
    raise RuntimeError(msg)


async def request_evaluation(
    session: AsyncSession,
    settings: Settings,
    queue: JobQueue,
    dataset_id: uuid.UUID,
    rule_id: uuid.UUID,
) -> tuple[OrganizationJob, bool]:
    """The job of the evaluation of this dataset under this rule, created if needed.

    Like ``request_analysis``. The rule's row is locked in the transaction that inserts the job,
    so a job cannot appear while its rule is being deleted.
    """
    identity = await _within_limit(session, settings, dataset_id)
    fingerprint = identity.fingerprint()
    for _ in range(3):
        job_id = uuid.uuid4()
        try:
            async with _bounded(session, settings.provenance_timeout_ms):
                checksum = await session.scalar(
                    select(SlaRule.checksum)
                    .where(SlaRule.id == rule_id)
                    .with_for_update(read=True, key_share=True)
                )
                if checksum is None:
                    raise _no_rule(rule_id)
                key = evaluation_cache_key(fingerprint, checksum)
                inserted = await session.scalar(
                    _new_job(
                        {
                            "id": job_id,
                            "dataset_id": dataset_id,
                            "kind": OrganizationKind.SLA,
                            "rule_id": rule_id,
                            "rule_checksum": checksum,
                            "cache_key": key,
                            "dataset_fingerprint": fingerprint,
                            "algorithm": SLA_ALGORITHM,
                            "algorithm_version": SLA_ALGORITHM_VERSION,
                            "config": SLA_CONFIG,
                        }
                    )
                )
                await session.commit()
        except IntegrityError:
            await session.rollback()
            await event_logs.get_dataset_identity(session, dataset_id)
            raise
        if inserted is not None:
            await _enqueue(queue, job_id)
            return await get_job(session, job_id, settings.provenance_timeout_ms), True
        async with _bounded(session, settings.provenance_timeout_ms):
            existing = await _live_job(session, key)
        if existing is not None:
            return existing, False
        await session.commit()
    msg = "could not settle on an organization job"
    raise RuntimeError(msg)


async def get_job(session: AsyncSession, job_id: uuid.UUID, timeout_ms: int) -> OrganizationJob:
    async with _bounded(session, timeout_ms):
        job = await session.get(OrganizationJob, job_id)
    if job is None:
        raise OrganizationJobNotFoundError(f"No organization job with id {job_id}.")
    return job


# --- results ---------------------------------------------------------------------------------


def _no_analysis(result_id: uuid.UUID) -> OrganizationResultNotFoundError:
    return OrganizationResultNotFoundError(f"No organization result with id {result_id}.")


def _no_evaluation(result_id: uuid.UUID) -> SlaResultNotFoundError:
    return SlaResultNotFoundError(f"No SLA result with id {result_id}.")


async def get_analysis(
    session: AsyncSession, result_id: uuid.UUID, timeout_ms: int
) -> OrganizationResult:
    async with _bounded(session, timeout_ms):
        found = await session.get(OrganizationResult, result_id)
    if found is None:
        raise _no_analysis(result_id)
    return found


async def get_evaluation(
    session: AsyncSession, result_id: uuid.UUID, timeout_ms: int
) -> StoredEvaluation:
    async with _bounded(session, timeout_ms):
        query = _evaluations().where(SlaResult.id == result_id)
        found = (await session.execute(query)).one_or_none()
    if found is None:
        raise _no_evaluation(result_id)
    return StoredEvaluation(found[0], found[1], found[2])


def _evaluations() -> Select[SlaResult, str, int]:
    """Stored evaluations with what their rule says of them."""
    return select(SlaResult, SlaRule.name, SlaRule.within_seconds).join(
        SlaRule, SlaRule.id == SlaResult.rule_id
    )


async def list_analyses_of_dataset(
    session: AsyncSession,
    dataset_id: uuid.UUID,
    *,
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
    timeout_ms: int,
) -> tuple[Sequence[OrganizationResult], bool]:
    """The analyses of a dataset, newest first, then by ID: a total order."""
    result = OrganizationResult
    query = select(result).where(result.dataset_id == dataset_id)
    if after is not None:
        query = query.where(tuple_(result.created_at, result.id) < after)
    ordered = query.order_by(result.created_at.desc(), result.id.desc()).limit(limit + 1)
    async with _bounded(session, timeout_ms):
        await event_logs.get_dataset(session, dataset_id)  # 404 for no published dataset
        rows = (await session.scalars(ordered)).all()
    return rows[:limit], len(rows) > limit


async def list_evaluations_of_dataset(
    session: AsyncSession,
    dataset_id: uuid.UUID,
    *,
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
    timeout_ms: int,
) -> tuple[list[StoredEvaluation], bool]:
    query = _evaluations().where(SlaResult.dataset_id == dataset_id)
    if after is not None:
        query = query.where(tuple_(SlaResult.created_at, SlaResult.id) < after)
    ordered = query.order_by(SlaResult.created_at.desc(), SlaResult.id.desc()).limit(limit + 1)
    async with _bounded(session, timeout_ms):
        await event_logs.get_dataset(session, dataset_id)
        rows = (await session.execute(ordered)).all()
    page = [StoredEvaluation(result, name, within) for result, name, within in rows[:limit]]
    return page, len(rows) > limit


# --- the lists behind a result ----------------------------------------------------------------


@dataclass(frozen=True)
class _Owner:
    dataset_id: uuid.UUID
    resources: int  # the resource numbers of an analysis are 1 to this; 0 for an evaluation


async def _owner(session: AsyncSession, result_id: uuid.UUID) -> _Owner:
    result = OrganizationResult
    found = (
        await session.execute(
            select(result.dataset_id, result.resources).where(result.id == result_id)
        )
    ).one_or_none()
    if found is None:
        raise _no_analysis(result_id)
    return _Owner(found.dataset_id, found.resources)


async def _evaluation_owner(session: AsyncSession, result_id: uuid.UUID) -> _Owner:
    dataset_id = await session.scalar(select(SlaResult.dataset_id).where(SlaResult.id == result_id))
    if dataset_id is None:
        raise _no_evaluation(result_id)
    return _Owner(dataset_id, 0)


@asynccontextmanager
async def _reading(
    session: AsyncSession, result_id: uuid.UUID, timeout_ms: int
) -> AsyncIterator[_Owner]:
    """The statements of one answer about a stored analysis, under ``_bounded``; 404 for one that
    is not stored.

    Each statement sees its own snapshot, and a result can leave between two of them with all its
    rows (the deletion of its dataset, in one transaction). So the result is looked up before the
    first read and again after the last: if it is still there, every read saw all of it."""
    async with _bounded(session, timeout_ms):
        owner = await _owner(session, result_id)
        try:
            yield owner
        except (LookupError, NoResultFound, PulseError):
            await _owner(session, result_id)
            raise
        await _owner(session, result_id)


def _known(owner: _Owner, *numbers: int | None) -> None:
    if any(number is not None and number > owner.resources for number in numbers):
        raise UnknownResourceError(
            f"A resource number has to be one of this result: 1 to {owner.resources}."
        )


async def _names(
    session: AsyncSession, result_id: uuid.UUID, numbers: Iterable[int]
) -> dict[int, str]:
    """The recorded names behind some resource numbers of one result."""
    wanted = sorted(set(numbers))
    if not wanted:
        return {}
    resource = OrganizationResource
    found = await session.execute(
        select(resource.number, resource.name).where(
            resource.result_id == result_id, resource.number.in_(wanted)
        )
    )
    return {row.number: row.name for row in found.all()}


async def list_resources(
    session: AsyncSession,
    result_id: uuid.UUID,
    *,
    number: int | None,
    after: tuple[int, int] | None,
    limit: int,
    timeout_ms: int,
) -> Listing[OrganizationResource]:
    """Resources by steps, most first, then by number. ``number`` keeps exactly that resource:
    one row, or none."""
    resource = OrganizationResource
    query = select(resource).where(resource.result_id == result_id)
    if number is not None:
        query = query.where(resource.number == number)
    if after is not None:
        steps, last = after
        query = query.where(
            or_(resource.steps < steps, and_(resource.steps == steps, resource.number > last))
        )
    ordered = query.order_by(resource.steps.desc(), resource.number).limit(limit + 1)
    async with _reading(session, result_id, timeout_ms) as owner:
        rows = (await session.scalars(ordered)).all()
    page = rows[:limit]
    names = {row.number: row.name for row in page}
    return Listing(owner.dataset_id, page, names, len(rows) > limit)


@dataclass(frozen=True)
class PairSelection:
    """Which pairs of an analysis to list. Every member that is set has to hold: *and*."""

    resource: int | None = None
    handovers: bool | None = None


async def list_pairs(
    session: AsyncSession,
    result_id: uuid.UUID,
    selection: PairSelection,
    *,
    after: tuple[int, int, int, int] | None,
    limit: int,
    timeout_ms: int,
) -> Listing[OrganizationPair]:
    """Pairs in the order of their index: most handovers, then most common cases, then the
    numbers."""
    pair = OrganizationPair
    query = select(pair).where(pair.result_id == result_id)
    if selection.resource is not None:
        query = query.where(or_(pair.a == selection.resource, pair.b == selection.resource))
    if selection.handovers is not None:
        query = query.where(pair.handovers > 0 if selection.handovers else pair.handovers == 0)
    if after is not None:
        handovers, cases, a, b = after
        level = and_(pair.handovers == handovers, pair.cases == cases)
        query = query.where(
            or_(
                pair.handovers < handovers,
                and_(pair.handovers == handovers, pair.cases < cases),
                and_(level, tuple_(pair.a, pair.b) > (a, b)),
            )
        )
    ordered = query.order_by(pair.handovers.desc(), pair.cases.desc(), pair.a, pair.b)
    async with _reading(session, result_id, timeout_ms) as owner:
        _known(owner, selection.resource)
        rows = (await session.scalars(ordered.limit(limit + 1))).all()
        page = rows[:limit]
        names = await _names(session, result_id, (end for row in page for end in (row.a, row.b)))
    return Listing(owner.dataset_id, page, names, len(rows) > limit)


@dataclass(frozen=True)
class CaseSelection:
    """Which cases of an analysis to list. Every member that is set has to hold: *and*.
    ``returns`` ``without_steps`` selects the cases that have none; ``with_resource`` belongs
    with ``resource``."""

    case_id: str | None = None
    returns: str | None = None
    resource: int | None = None
    with_resource: int | None = None
    returned_to: int | None = None
    may_return_to: int | None = None
    pair_class: str | None = None
    unattributed_step: bool | None = None
    other_events: bool | None = None


@dataclass(frozen=True)
class CaseRow:
    """A case of an analysis. The resources are numbers: the first of each list, with its
    length."""

    case_id: str
    steps: int
    attributed_steps: int
    other_events: int
    resources: int
    first_resources: list[int]
    handovers: int
    same_resource: int
    resource_not_recorded: int
    order_not_recorded: int
    returns: str | None
    returned_to: int
    first_returned_to: list[int]
    may_return_to: int
    first_may_return_to: list[int]


def _case_conditions(selection: CaseSelection) -> list[ColumnElement[bool]]:
    case = OrganizationCase
    found: list[ColumnElement[bool]] = []
    if selection.case_id is not None:
        found.append(case.case_id == selection.case_id)
    if selection.returns == "without_steps":
        found.append(case.returns.is_(None))
    elif selection.returns is not None:
        found.append(case.returns == selection.returns)
    for column, number in (
        (case.resources, selection.resource),
        (case.resources, selection.with_resource),
        (case.returned_to, selection.returned_to),
        (case.may_return_to, selection.may_return_to),
    ):
        if number is not None:
            found.append(column.contains([number]))
    if selection.pair_class is not None:
        classes = {
            "handover": case.handovers,
            "same_resource": case.same_resource,
            "resource_not_recorded": case.resource_not_recorded,
            "order_not_recorded": case.order_not_recorded,
        }
        found.append(classes[selection.pair_class] > 0)
    if selection.unattributed_step is not None:
        unattributed = case.attributed_steps < case.steps
        found.append(unattributed if selection.unattributed_step else ~unattributed)
    if selection.other_events is not None:
        found.append(case.other_events > 0 if selection.other_events else case.other_events == 0)
    return found


def _cases_query(result_id: uuid.UUID, selection: CaseSelection) -> Select[*tuple[Any, ...]]:
    case = OrganizationCase

    def length(column: Any) -> Any:
        return func.cardinality(column)

    return select(
        case.case_id,
        case.steps,
        case.attributed_steps,
        case.other_events,
        length(case.resources).label("resources"),
        case.resources[1:FIRST_RESOURCES].label("first_resources"),
        case.handovers,
        case.same_resource,
        case.resource_not_recorded,
        case.order_not_recorded,
        case.returns,
        length(case.returned_to).label("returned_to"),
        case.returned_to[1:FIRST_RESOURCES].label("first_returned_to"),
        length(case.may_return_to).label("may_return_to"),
        case.may_return_to[1:FIRST_RESOURCES].label("first_may_return_to"),
    ).where(case.result_id == result_id, *_case_conditions(selection))


async def list_cases(
    session: AsyncSession,
    result_id: uuid.UUID,
    selection: CaseSelection,
    *,
    after: str | None,
    limit: int,
    timeout_ms: int,
) -> Listing[CaseRow]:
    """Cases by case ID (UTF-8 byte order), in a total order: the case ID is the key."""
    if selection.with_resource is not None and selection.resource is None:
        raise InvalidOrganizationRequestError("`with` is given only together with `resource`.")
    query = _cases_query(result_id, selection)
    if after is not None:
        query = query.where(OrganizationCase.case_id > after)
    async with _reading(session, result_id, timeout_ms) as owner:
        _known(
            owner,
            selection.resource,
            selection.with_resource,
            selection.returned_to,
            selection.may_return_to,
        )
        rows = (
            await session.execute(query.order_by(OrganizationCase.case_id).limit(limit + 1))
        ).all()
        page = [CaseRow(**row._asdict()) for row in rows[:limit]]
        names = await _names(
            session,
            result_id,
            (
                number
                for row in page
                for number in (
                    *row.first_resources,
                    *row.first_returned_to,
                    *row.first_may_return_to,
                )
            ),
        )
    return Listing(owner.dataset_id, page, names, len(rows) > limit)


@dataclass(frozen=True)
class HandoverSelection:
    """The handovers of a case, of a pair in one direction, or those that one resource gives or
    receives: exactly one of the four."""

    case_id: str | None = None
    from_number: int | None = None
    to_number: int | None = None


def _handover_order(selection: HandoverSelection) -> tuple[str, ...]:
    """The columns of a handover that order the list of one narrowing, a total order."""
    if selection.case_id is not None:
        return ("place",)
    if selection.from_number is not None and selection.to_number is None:
        return ("to_number", "case_id", "place")
    return ("case_id", "place")


async def list_handovers(
    session: AsyncSession,
    result_id: uuid.UUID,
    selection: HandoverSelection,
    *,
    after: Sequence[Any] | None,
    limit: int,
    timeout_ms: int,
) -> Listing[OrganizationHandover]:
    """Handovers under one narrowing. ``after`` holds the values of ``handover_key``."""
    ends = (selection.from_number, selection.to_number)
    if (selection.case_id is None) == (ends == (None, None)):
        raise InvalidOrganizationRequestError(
            "The handovers are listed by `case_id`, by `from` with `to`, by `from` or by `to`: "
            "exactly one of the four."
        )
    handover = OrganizationHandover
    query = select(handover).where(handover.result_id == result_id)
    if selection.case_id is not None:
        query = query.where(handover.case_id == selection.case_id)
    if selection.from_number is not None:
        query = query.where(handover.from_number == selection.from_number)
    if selection.to_number is not None:
        query = query.where(handover.to_number == selection.to_number)
    columns = [getattr(handover, name) for name in _handover_order(selection)]
    if after is not None:
        query = query.where(tuple_(*columns) > tuple(after))
    ordered = query.order_by(*columns).limit(limit + 1)
    async with _reading(session, result_id, timeout_ms) as owner:
        _known(owner, *ends)
        rows = (await session.scalars(ordered)).all()
        page = rows[:limit]
        names = await _names(
            session,
            result_id,
            (number for row in page for number in (row.from_number, row.to_number)),
        )
    return Listing(owner.dataset_id, page, names, len(rows) > limit)


def handover_key(selection: HandoverSelection, row: OrganizationHandover) -> list[Any]:
    """The place of a handover in the list of one narrowing."""
    return [getattr(row, name) for name in _handover_order(selection)]


@dataclass(frozen=True)
class SlaCaseSelection:
    """Which cases of an evaluation to list. Every member that is set has to hold: *and*."""

    case_id: str | None = None
    verdict: str | None = None
    detail: str | None = None
    applies: str | None = None
    attribute_changed: bool | None = None


def _sla_parameters_fit(selection: SlaCaseSelection) -> None:
    """Refuse parameters that no case can have together. The message names the rule, never a
    submitted value."""
    verdict = selection.verdict
    if verdict is None:
        return
    if selection.detail is not None and selection.detail not in VERDICT_DETAILS.get(verdict, ()):
        raise InvalidSlaRequestError("`detail` is one of the details of its `verdict`.")
    if selection.applies is not None and verdict not in _APPLIES_VERDICTS[selection.applies]:
        raise InvalidSlaRequestError("`applies` is that of the group of its `verdict`.")


def _applies(side: str) -> ColumnElement[bool]:
    case = SlaCase
    if side == "no":
        return case.verdict == "not_applicable"
    if side == "not_recorded":
        return and_(case.verdict == "undetermined", case.detail == "attribute")
    return or_(
        case.verdict.in_(["met", "breached", "open"]),
        and_(case.verdict == "undetermined", case.detail == "order"),
    )


async def list_sla_cases(
    session: AsyncSession,
    result_id: uuid.UUID,
    selection: SlaCaseSelection,
    *,
    after: str | None,
    limit: int,
    timeout_ms: int,
) -> Listing[SlaCase]:
    """Cases of an evaluation by case ID (UTF-8 byte order)."""
    _sla_parameters_fit(selection)
    case = SlaCase
    query = select(case).where(case.result_id == result_id)
    for column, wanted in (
        (case.case_id, selection.case_id),
        (case.verdict, selection.verdict),
        (case.detail, selection.detail),
    ):
        if wanted is not None:
            query = query.where(column == wanted)
    if selection.applies is not None:
        query = query.where(_applies(selection.applies))
    if selection.attribute_changed is not None:
        query = query.where(case.attribute_changed.is_(selection.attribute_changed))
    if after is not None:
        query = query.where(case.case_id > after)
    async with _bounded(session, timeout_ms):
        owner = await _evaluation_owner(session, result_id)
        rows = (await session.scalars(query.order_by(case.case_id).limit(limit + 1))).all()
        await _evaluation_owner(session, result_id)  # still there: every row was seen
    return Listing(owner.dataset_id, rows[:limit], {}, len(rows) > limit)
