"""One attempt at an analysis or an evaluation (ADR-0050):
claim → read → compute → verify → publish.

The sixth job on the shared runner of ``pulse.leasing`` (ADR-0043), of two kinds. Every write
transaction starts with a fenced lease renewal, so a stale attempt writes nothing. The lease is
renewed at each stage boundary, and from inside the engine while it works. A result is published
in one transaction with all its tables and the job's completion, while the dataset, and for an
evaluation the rule, are held against deletion. A limit, a missing dataset or rule, a version this
worker does not compute or a broken invariant ends the job as failed with a stable code and the
fixed text of that code. The text holds at most the limit: never a resource name, an activity
name, a case ID or an attribute value. An incomplete result is never stored.
"""

import io
import platform
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict
from typing import Any, Final

import polars as pl
import structlog
from psycopg import sql
from sqlalchemy import Connection, Engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pulse import __version__
from pulse.config import Settings
from pulse.leasing import JobFailedError, LeasedPipeline, Stopwatch
from pulse.modules.event_logs.service import (
    DatasetIdentity,
    lock_published_dataset,
    read_attribute_events,
    read_dataset_identity,
    read_resource_events,
)
from pulse.modules.organization import jobs
from pulse.modules.organization.engine import (
    NETWORK_ALGORITHM,
    NETWORK_ALGORITHM_VERSION,
    NETWORK_CONFIG,
    SCHEMA_VERSION,
    SLA_ALGORITHM,
    SLA_ALGORITHM_VERSION,
    SLA_CONFIG,
    Evaluation,
    Network,
    NetworkLimits,
    Rule,
    TooManyResourcePairs,
    TooManyResources,
    analyse,
    evaluate,
    evaluation_violations,
    network_violations,
    read_canonical,
)
from pulse.modules.organization.identity import (
    analysis_cache_key,
    analysis_id_for,
    evaluation_cache_key,
    evaluation_id_for,
)
from pulse.modules.organization.jobs import JOBS, ClaimedOrganizationJob
from pulse.modules.organization.models import (
    OrganizationKind,
    OrganizationResult,
    SlaResult,
    SlaRule,
)

logger = structlog.get_logger("pulse.organization")

# The text that a failed job stores, fixed for its code (ADR-0050). ``attempts_exhausted`` and
# ``internal_error`` have the texts of the shared runner.
FAILURE_TEXTS: Final = {
    "dataset_not_found": "the dataset no longer exists",
    "dataset_changed": "the dataset is not the one requested",
    "too_many_events": "the dataset has more events than the limit of {limit}",
    "too_many_resources": "the log has more resources than the limit of {limit}",
    "too_many_resource_pairs": (  # true of either bound: the pairs, and their sum over the cases
        "the log has more pairs of resources, or more of them summed over its cases, "
        "than the limit of {limit}"
    ),
    "rule_not_found": "the SLA rule no longer exists",
    "algorithm_version_mismatch": (
        "this worker does not compute what was requested; request the computation again"
    ),
    "invariant_violation": "the computed result failed its consistency checks",
    "checksum_mismatch": "a recomputed result differs from the stored one",
}

# A computation reports progress far more often than a lease needs renewing.
_RENEWAL_SECONDS = 5.0


class OrganizationFailedError(JobFailedError):
    """An analysis or an evaluation that ends as failed, with a stable code."""

    def __init__(self, code: str, detail: str | None = None, *, limit: int | None = None) -> None:
        if detail is None:
            detail = FAILURE_TEXTS[code].format(limit=limit)
        super().__init__(code, detail)


class OrganizationPipeline(LeasedPipeline[ClaimedOrganizationJob]):
    jobs = JOBS
    logger = logger
    events = "organization"
    failure = OrganizationFailedError
    subject = "the computation"

    def __init__(self, engine: Engine, settings: Settings, owner: str | None = None) -> None:
        super().__init__(
            engine,
            owner,
            lease_seconds=settings.organization_lease_seconds,
            max_attempts=settings.organization_max_attempts,
        )
        self.settings = settings

    def _claim(self, connection: Connection, job_id: uuid.UUID) -> ClaimedOrganizationJob | None:
        return jobs.claim(connection, job_id, self.owner, self.lease_seconds)

    def _log_context(self, job: ClaimedOrganizationJob) -> dict[str, Any]:
        return {"kind": job.kind.value}

    # --- stages ---------------------------------------------------------------------------

    def _process(self, job: ClaimedOrganizationJob) -> None:
        self._heartbeat(job)
        if job.kind is OrganizationKind.SLA:
            self._evaluate(job)
        else:
            self._analyse(job)

    def _analyse(self, job: ClaimedOrganizationJob) -> None:
        clock = Stopwatch()
        started_all = time.perf_counter()
        requested = (job.algorithm, job.algorithm_version, job.cache_key)
        computed = (
            NETWORK_ALGORITHM,
            NETWORK_ALGORITHM_VERSION,
            analysis_cache_key(job.dataset_fingerprint),
        )
        if requested != computed:
            raise OrganizationFailedError("algorithm_version_mismatch")

        started = time.perf_counter()
        with self._snapshot() as reader, reader.begin():
            identity = self._identity(reader, job)
            events = read_resource_events(reader, job.dataset_id)
        clock.measure("retrieval_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        network = self._network(job, events)
        del events
        clock.measure("analysis_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        problems = network_violations(
            network, events=identity.event_count, cases=identity.case_count
        )
        clock.measure("verification_ms", started)
        self._refuse_violations(job, problems)

        started = time.perf_counter()
        checksum = network.checksum()
        clock.measure("serialization_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        with self.engine.begin() as connection:  # publication: one transaction
            self._renew(connection, job)
            if not lock_published_dataset(connection, job.dataset_id):
                raise OrganizationFailedError("dataset_not_found")
            _publish_analysis(connection, job, network, checksum)
            clock.measure("persistence_ms", started)
            clock.measure("end_to_end_ms", started_all)
            jobs.JOBS.complete(connection, job.id, job.lease, timings=clock.timings)

    def _evaluate(self, job: ClaimedOrganizationJob) -> None:
        clock = Stopwatch()
        started_all = time.perf_counter()
        requested = (job.algorithm, job.algorithm_version, job.cache_key)
        computed = (
            SLA_ALGORITHM,
            SLA_ALGORITHM_VERSION,
            evaluation_cache_key(job.dataset_fingerprint, job.rule_checksum or ""),
        )
        if requested != computed:
            raise OrganizationFailedError("algorithm_version_mismatch")

        started = time.perf_counter()
        with self._snapshot() as reader, reader.begin():
            identity = self._identity(reader, job)
            rule_started = time.perf_counter()
            rule = _stored_rule(reader, job)
            clock.measure("rule_ms", rule_started)
            # In the order of the canonical document, which is the order of the columns.
            attributes = [condition.attribute for condition in rule.conditions]
            events = read_attribute_events(reader, job.dataset_id, attributes)
        clock.measure("retrieval_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        evaluation = evaluate(events, rule, self._throttled_heartbeat(job))
        del events
        clock.measure("evaluation_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        problems = evaluation_violations(
            evaluation, events=identity.event_count, cases=identity.case_count
        )
        clock.measure("verification_ms", started)
        self._refuse_violations(job, problems)

        started = time.perf_counter()
        checksum = evaluation.checksum()
        clock.measure("serialization_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        with self.engine.begin() as connection:  # publication: one transaction
            self._renew(connection, job)
            if not lock_published_dataset(connection, job.dataset_id):
                raise OrganizationFailedError("dataset_not_found")
            if not _lock_rule(connection, job):
                raise OrganizationFailedError("rule_not_found")
            _publish_evaluation(connection, job, evaluation, checksum)
            clock.measure("persistence_ms", started)
            clock.measure("end_to_end_ms", started_all)
            jobs.JOBS.complete(connection, job.id, job.lease, timings=clock.timings)

    def _snapshot(self) -> Connection:
        return self.engine.connect().execution_options(isolation_level="REPEATABLE READ")

    def _identity(self, reader: Connection, job: ClaimedOrganizationJob) -> DatasetIdentity:
        identity = read_dataset_identity(reader, job.dataset_id)
        if identity is None:
            raise OrganizationFailedError("dataset_not_found")
        if identity.fingerprint() != job.dataset_fingerprint:
            raise OrganizationFailedError("dataset_changed")
        limit = self.settings.organization_max_events
        if identity.event_count > limit:
            raise OrganizationFailedError("too_many_events", limit=limit)
        return identity

    def _network(self, job: ClaimedOrganizationJob, events: pl.DataFrame) -> Network:
        """The analysis, or the end of the job when the log is over one of its limits. The same
        log passes it again, so it is a failure and no retry."""
        limits = NetworkLimits(
            max_resources=self.settings.organization_max_resources,
            max_pairs=self.settings.organization_max_pairs,
        )
        try:
            return analyse(events, limits, self._throttled_heartbeat(job))
        except TooManyResources as refused:  # counts only, never a name
            logger.warning(
                "organization.too_many_resources",
                job_id=str(job.id),
                count=refused.count,
                limit=refused.limit,
            )
            raise OrganizationFailedError("too_many_resources", limit=refused.limit) from None
        except TooManyResourcePairs as refused:
            logger.warning(
                "organization.too_many_resource_pairs",
                job_id=str(job.id),
                count=refused.count,
                limit=refused.limit,
                over_cases=refused.over_cases,
            )
            raise OrganizationFailedError("too_many_resource_pairs", limit=refused.limit) from None

    def _refuse_violations(self, job: ClaimedOrganizationJob, problems: list[str]) -> None:
        if problems:  # lines with counts only, never a name, a case ID or a value
            logger.error(
                "organization.invariant_violation", job_id=str(job.id), problems=problems[:10]
            )
            raise OrganizationFailedError("invariant_violation")
        self._heartbeat(job)

    # --- the lease ------------------------------------------------------------------------

    def _heartbeat(self, job: ClaimedOrganizationJob) -> None:
        self._beat(job)

    def _throttled_heartbeat(self, job: ClaimedOrganizationJob) -> Callable[[], None]:
        """Renews the lease when some time has passed since the last renewal: every few seconds,
        and well before a short lease runs out. A lost lease ends the computation."""
        interval = min(_RENEWAL_SECONDS, self.lease_seconds / 4)
        renewed = time.monotonic()

        def progress() -> None:
            nonlocal renewed
            if time.monotonic() - renewed >= interval:
                self._heartbeat(job)
                renewed = time.monotonic()

        return progress


# --- the rule ---------------------------------------------------------------------------------


def _stored_rule(reader: Connection, job: ClaimedOrganizationJob) -> Rule:
    row = reader.execute(
        select(SlaRule.name, SlaRule.document, SlaRule.checksum).where(SlaRule.id == job.rule_id)
    ).one_or_none()
    if row is None or row.checksum != job.rule_checksum:
        raise OrganizationFailedError("rule_not_found")
    return read_canonical(row.document.encode(), row.name)


def _lock_rule(connection: Connection, job: ClaimedOrganizationJob) -> bool:
    """Hold the rule until the transaction ends, ``FOR KEY SHARE``; False when it is gone."""
    checksum = connection.scalar(
        select(SlaRule.checksum)
        .where(SlaRule.id == job.rule_id)
        .with_for_update(read=True, key_share=True)
    )
    return checksum is not None and checksum == job.rule_checksum


# --- publication ------------------------------------------------------------------------------


def _publish_analysis(
    connection: Connection, job: ClaimedOrganizationJob, network: Network, checksum: str
) -> None:
    """The result and its tables, in the caller's transaction. A result that is stored already
    must be the one just computed: nothing is overwritten."""
    result_id = analysis_id_for(job.cache_key)
    inserted = connection.scalar(
        pg_insert(OrganizationResult)
        .values(
            id=result_id,
            dataset_id=job.dataset_id,
            cache_key=job.cache_key,
            dataset_fingerprint=job.dataset_fingerprint,
            checksum=checksum,
            algorithm=NETWORK_ALGORITHM,
            algorithm_version=NETWORK_ALGORITHM_VERSION,
            schema_version=SCHEMA_VERSION,
            config=NETWORK_CONFIG,
            library_versions=library_versions(),
            **asdict(network.totals),
        )
        .on_conflict_do_nothing(index_elements=[OrganizationResult.id])
        .returning(OrganizationResult.id)
    )
    if inserted is None:  # stored earlier: identical inputs must give identical results
        stored = connection.scalar(
            select(OrganizationResult.checksum).where(OrganizationResult.id == result_id)
        )
        if stored != checksum:
            raise OrganizationFailedError("checksum_mismatch")
        return
    # In the order in which the foreign keys allow the rows to be written.
    for table, frame in (
        ("organization_resource", network.resources),
        ("organization_pair", network.pairs),
        ("organization_case", network.cases),
        ("organization_handover", network.handovers),
    ):
        _copy_frame(connection, table, _as_rows(frame, result_id))


def _publish_evaluation(
    connection: Connection, job: ClaimedOrganizationJob, evaluation: Evaluation, checksum: str
) -> None:
    result_id = evaluation_id_for(job.cache_key)
    inserted = connection.scalar(
        pg_insert(SlaResult)
        .values(
            id=result_id,
            dataset_id=job.dataset_id,
            rule_id=job.rule_id,
            cache_key=job.cache_key,
            dataset_fingerprint=job.dataset_fingerprint,
            rule_checksum=evaluation.rule_checksum,
            checksum=checksum,
            algorithm=SLA_ALGORITHM,
            algorithm_version=SLA_ALGORITHM_VERSION,
            schema_version=SCHEMA_VERSION,
            config=SLA_CONFIG,
            library_versions=library_versions(),
            **asdict(evaluation.totals),
        )
        .on_conflict_do_nothing(index_elements=[SlaResult.id])
        .returning(SlaResult.id)
    )
    if inserted is None:
        stored = connection.scalar(select(SlaResult.checksum).where(SlaResult.id == result_id))
        if stored != checksum:
            raise OrganizationFailedError("checksum_mismatch")
        return
    _copy_frame(connection, "sla_case", _as_rows(evaluation.cases, result_id))


def library_versions() -> dict[str, str]:
    """What computed a result. Stored beside it; in neither its key nor its checksum."""
    return {"pulse": __version__, "python": platform.python_version(), "polars": pl.__version__}


def _as_rows(frame: pl.DataFrame, result_id: uuid.UUID) -> pl.DataFrame:
    """The rows of one result as ``COPY`` reads them: the result's ID first, and a list column as
    the text of a PostgreSQL array such as ``{1,2,3}``."""
    arrays = [name for name, dtype in frame.schema.items() if isinstance(dtype, pl.List)]
    return frame.with_columns(
        pl.concat_str(
            pl.lit("{"),
            pl.col(name).list.eval(pl.element().cast(pl.String)).list.join(","),
            pl.lit("}"),
        ).alias(name)
        for name in arrays
    ).select(pl.lit(str(result_id)).alias("result_id"), pl.all())


def _copy_frame(connection: Connection, table: str, frame: pl.DataFrame) -> None:
    """Bulk-insert a frame with ``COPY … (FORMAT csv)``, inside the caller's transaction.

    Every text value is quoted and every null left bare, so PostgreSQL tells an empty string
    from a missing value. Booleans are written as true and false.
    """
    if frame.is_empty():
        return
    statement = sql.SQL("COPY {} ({}) FROM STDIN (FORMAT csv)").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, frame.columns))
    )
    buffer = io.BytesIO()
    frame.write_csv(buffer, include_header=False, null_value="", quote_style="non_numeric")
    raw: Any = connection.connection.driver_connection
    with raw.cursor() as cursor, cursor.copy(statement) as copy:
        copy.write(buffer.getvalue())
