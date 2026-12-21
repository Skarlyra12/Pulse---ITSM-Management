"""Analytics benchmark: temporal metrics, lifecycle pairing and their provenance on 10k,
100k and 1M events, a high-cardinality log and an adversarial temporal log, through the
production pipeline.

For each log this script:

1. generates it (``pulse.synthetic``, or the adversarial generator below), imports it into
   a throwaway, migrated database and discovers its model (none of this is measured);
2. requests analytics through the service, as the API does, and runs one attempt in a fresh
   subprocess, so peak memory belongs to that attempt alone. The pipeline records each
   stage: retrieval (COPY into Polars), ordering, computation (observations: pairs, cases,
   lifecycle pairing, waiting), aggregation (distributions), serialization (canonical form
   and checksum) and persistence. This is repeated ``--runs`` times, the result deleted in
   between, and medians and ranges are reported;
3. requests the same analytics again (a cache hit) five times;
4. times the first page (100 rows) of each provenance list;
5. fetches the overlay of the complete view through the HTTP API, and its size.

The adversarial log is the engine's worst case by construction: cases whose events share
a few instants, lifecycle starts and completes overlapping in clusters, resources missing
or mixed, duplicates, and spans of years beside spans of microseconds.

Usage (from the repository root, with ``make services`` running):

    uv run --project apps/api python scripts/benchmark_analytics.py [--only itsm:10000]

Prints a JSON report. It records a baseline; nothing here is a target.
"""

import argparse
import asyncio
import gzip
import hashlib
import json
import random
import resource
import shutil
import statistics
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from benchmark_ingestion import (  # same directory: run as a script
    GENERATED,
    _drop_database,
    _environment,
    _fresh_database,
)

DATASETS = [
    ("itsm", 10_000),
    ("itsm", 100_000),
    ("itsm", 1_000_000),
    ("o2c", 1_000_000),
    ("high-cardinality", 1_000_000),
    ("adversarial", 200_000),
]
EVENTS_PER_CASE = {"itsm": 5.7, "o2c": 7.4, "high-cardinality": 10.2}
END_ACTIVITIES = {
    "itsm": ["Close"],
    "o2c": ["Receive payment", "Reject order"],
    "adversarial": ["Close"],
}
MAPPING = {
    "case_id": "case_id",
    "activity": "activity",
    "timestamp": "timestamp",
    "resource": "resource",
    "lifecycle": "lifecycle",
}


def _settings(database_url: str) -> Any:
    from pulse.config import Settings  # noqa: PLC0415  # app imports stay lazy

    return Settings.model_validate(
        {
            "database_url": database_url,
            "redis_url": "redis://127.0.0.1:6379/15",
            "upload_dir": GENERATED / "uploads",
            "log_level": "WARNING",
            "graph_view_max_activities": 300,
            "graph_view_max_transitions": 1500,
            # Raised from the 1,000,000 default: the high-cardinality log has 1,003,536 events.
            "analytics_max_events": 2_000_000,
        }
    )


def _adversarial(events: int, seed: int) -> bytes:
    """Ties, overlapping lifecycle clusters, missing and mixed resources, duplicates and
    extreme spans, in cases of 20 events. Deterministic for a seed."""
    rng = random.Random(seed)  # noqa: S311  # test data, not cryptography
    start = datetime(2020, 1, 6, 8, tzinfo=UTC)
    lines = ["case_id,activity,timestamp,lifecycle,resource"]
    cases = events // 20
    for index in range(cases):
        case = f"ADV-{index:07d}"
        base = start + timedelta(minutes=index)
        instants = [base + timedelta(seconds=rng.choice([0, 0, 0, 1, 60])) for _ in range(4)]
        for step in range(19):
            activity = rng.choice(["Work", "Work", "Check", "Fix"])
            lifecycle = rng.choice(["start", "start", "complete", "complete", ""])
            resource_name = rng.choice(["R1", "R2", "", "R3"])
            moment = rng.choice(instants) + timedelta(microseconds=rng.choice([0, 1, 7]))
            lines.append(f"{case},{activity},{moment.isoformat()},{lifecycle},{resource_name}")
            if step == 5 and rng.random() < 0.1:  # an exact duplicate
                lines.append(lines[-1])
                break
        span = timedelta(days=rng.choice([0, 1, 30, 3650]), microseconds=rng.randrange(10**6))
        lines.append(f"{case},Close,{(base + span).isoformat()},complete,R1")
    return ("\n".join(lines) + "\n").encode()


def _source(scenario: str, events: int) -> Path:
    from pulse.synthetic.generator import GENERATOR_VERSION, generate, to_csv  # noqa: PLC0415

    version = GENERATOR_VERSION.replace("/", "-")
    path = GENERATED / f"bench-{scenario}-{events}-{version}" / "events.csv"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        if scenario == "adversarial":
            path.write_bytes(_adversarial(events, seed=events))
        else:
            log = generate(scenario, int(events / EVENTS_PER_CASE[scenario]) + 1, seed=events)
            path.write_bytes(to_csv(log))
    return path


def _import(database_url: str, source: Path) -> uuid.UUID:
    from sqlalchemy import create_engine  # noqa: PLC0415

    from pulse.modules.ingestion.models import IngestionJob, JobStatus  # noqa: PLC0415
    from pulse.modules.ingestion.options import IngestionOptions  # noqa: PLC0415
    from pulse.modules.ingestion.pipeline import IngestionPipeline  # noqa: PLC0415
    from pulse.modules.ingestion.uploads import staged_path  # noqa: PLC0415

    settings = _settings(database_url)
    engine = create_engine(database_url)
    job_id = uuid.uuid4()
    staged = staged_path(settings.upload_dir, job_id)
    staged.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, staged)
    options = IngestionOptions.model_validate({"dataset_name": "bench", "mapping": MAPPING})
    with engine.begin() as connection:
        connection.execute(
            IngestionJob.__table__.insert().values(  # type: ignore[attr-defined]
                id=job_id,
                status=JobStatus.PENDING,
                dataset_name="bench",
                source_filename=source.name,
                source_format="csv",
                source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                source_bytes=source.stat().st_size,
                options=options.model_dump(mode="json"),
                attempts=0,
                records_processed=0,
            )
        )
    IngestionPipeline(engine, settings).run(job_id)
    with engine.connect() as connection:
        dataset_id = connection.scalar(
            IngestionJob.__table__.select()
            .with_only_columns(IngestionJob.dataset_id)
            .where(IngestionJob.id == job_id)
        )
    engine.dispose()
    assert dataset_id is not None  # noqa: S101
    return dataset_id


class _NoQueue:
    def enqueue(self, job_id: uuid.UUID) -> None:
        pass


def _discover(database_url: str, dataset_id: uuid.UUID) -> uuid.UUID:
    from sqlalchemy import create_engine  # noqa: PLC0415

    from pulse.database import create_engine as create_async_engine  # noqa: PLC0415
    from pulse.database import create_sessionmaker  # noqa: PLC0415
    from pulse.modules.discovery import service  # noqa: PLC0415
    from pulse.modules.discovery.engine import DiscoveryConfig  # noqa: PLC0415
    from pulse.modules.discovery.pipeline import DiscoveryPipeline  # noqa: PLC0415

    settings = _settings(database_url).model_copy(update={"discovery_max_transitions": 100_000})

    async def request() -> uuid.UUID:
        engine = create_async_engine(settings)
        try:
            async with create_sessionmaker(engine)() as session:
                job, _ = await service.request_discovery(
                    session, settings, _NoQueue(), dataset_id, DiscoveryConfig()
                )
                return job.id
        finally:
            await engine.dispose()

    job_id = asyncio.run(request())
    sync = create_engine(database_url)
    DiscoveryPipeline(sync, settings).run(job_id)
    with sync.connect() as connection:
        from pulse.modules.discovery.models import DiscoveryJob  # noqa: PLC0415

        model_id = connection.scalar(
            DiscoveryJob.__table__.select()
            .with_only_columns(DiscoveryJob.model_id)
            .where(DiscoveryJob.id == job_id)
        )
    sync.dispose()
    assert model_id is not None  # noqa: S101
    return model_id


def _config(scenario: str) -> Any:
    from pulse.modules.analytics.engine import AnalyticsConfig, CompletionPolicy  # noqa: PLC0415

    return AnalyticsConfig(CompletionPolicy(tuple(END_ACTIVITIES.get(scenario, ()))))


async def _request(
    database_url: str, model_id: uuid.UUID, scenario: str
) -> tuple[uuid.UUID, str, float]:
    """(job id, its status, milliseconds) for one analytics request, as the API makes it."""
    from pulse.database import create_engine, create_sessionmaker  # noqa: PLC0415
    from pulse.modules.analytics import service  # noqa: PLC0415

    settings = _settings(database_url)
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            started = time.perf_counter()
            job, _created = await service.request_analytics(
                session, settings, _NoQueue(), model_id, _config(scenario)
            )
            elapsed = (time.perf_counter() - started) * 1000
            return job.id, job.status.value, round(elapsed, 1)
    finally:
        await engine.dispose()


def _run_one(database_url: str, job_id: str) -> dict[str, Any]:
    """Runs inside the subprocess: one analytics attempt, measured."""
    from sqlalchemy import create_engine  # noqa: PLC0415

    from pulse.modules.analytics.models import AnalyticsJob, AnalyticsResult  # noqa: PLC0415
    from pulse.modules.analytics.pipeline import AnalyticsPipeline  # noqa: PLC0415

    engine = create_engine(database_url)
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    started = time.perf_counter()
    outcome = AnalyticsPipeline(engine, _settings(database_url)).run(uuid.UUID(job_id))
    elapsed = time.perf_counter() - started
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with engine.connect() as connection:
        job = connection.execute(
            AnalyticsJob.__table__.select().where(AnalyticsJob.id == uuid.UUID(job_id))
        ).one()
        result = connection.execute(
            AnalyticsResult.__table__.select().where(AnalyticsResult.id == job.result_id)
        ).one()
    engine.dispose()
    scale = 1 if sys.platform == "darwin" else 1024  # ru_maxrss: bytes on macOS, KiB on Linux
    summary = result.summary
    return {
        "outcome": outcome.value,
        "error": job.error_code,
        "result_id": str(result.id),
        "checksum": result.checksum,
        "events": summary["events"],
        "cases": summary["cases"],
        "adjacent_pairs": summary["adjacent_pairs"],
        "lifecycle": summary["lifecycle"],
        "stages_ms": job.timings,
        "attempt_ms": round(elapsed * 1000),
        "peak_rss_mib": round(peak * scale / 2**20, 1),
        "rss_before_mib": round(before * scale / 2**20, 1),
    }


def _forget(database_url: str, result_id: str) -> None:
    """Delete a result and its job, so the next run computes it again."""
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM analytics_job"))
        connection.execute(text("DELETE FROM analytics_result WHERE id = :id"), {"id": result_id})
    engine.dispose()


async def _provenance(database_url: str, result_id: uuid.UUID) -> dict[str, float]:
    """Milliseconds for the first page (100 rows) of each provenance list."""
    from sqlalchemy import func, select  # noqa: PLC0415

    from pulse.database import create_engine, create_sessionmaker  # noqa: PLC0415
    from pulse.modules.analytics import service  # noqa: PLC0415
    from pulse.modules.analytics.models import (  # noqa: PLC0415
        ActivityMetricRow,
        ExecutionRow,
        TransitionMetricRow,
    )
    from pulse.modules.discovery import service as discovery  # noqa: PLC0415

    settings = _settings(database_url)
    engine = create_engine(settings)
    timings: dict[str, float] = {}

    async def timed(name: str, call: Any) -> None:
        async with create_sessionmaker(engine)() as session:
            started = time.perf_counter()
            await call(session)
            timings[name] = round((time.perf_counter() - started) * 1000, 1)

    try:
        async with create_sessionmaker(engine)() as session:
            result = await service.get_result(session, result_id)
            edges = (
                (
                    await session.execute(
                        select(TransitionMetricRow.edge_id)
                        .where(TransitionMetricRow.result_id == result_id)
                        .order_by(TransitionMetricRow.pairs.desc(), TransitionMetricRow.position)
                    )
                )
                .scalars()
                .all()
            )
            busiest = await session.scalar(
                select(ExecutionRow.activity)
                .where(ExecutionRow.result_id == result_id)
                .group_by(ExecutionRow.activity)
                .order_by(func.count().desc())
                .limit(1)
            )
            reworked = await session.scalar(
                select(ActivityMetricRow.activity)
                .where(ActivityMetricRow.result_id == result_id, ActivityMetricRow.rework_cases > 0)
                .order_by(ActivityMetricRow.rework_cases.desc())
                .limit(1)
            )
            labels = await discovery.node_labels(session, result.model_id)
        node_of = {activity: node for node, (activity, _lc) in labels.items()}
        for order in ("case", "longest"):
            await timed(
                f"cases.{order}",
                lambda s, order=order: service.case_contributions(
                    s,
                    result_id,
                    status=None,
                    rework_only=False,
                    order=order,
                    after=None,
                    limit=100,
                    timeout_ms=None,  # the offline benchmark runs unbounded
                ),
            )
        if busiest:
            await timed(
                "executions.busiest_activity",
                lambda s: service.executions(
                    s,
                    result_id,
                    node_of[busiest],
                    status=None,
                    after_position=None,
                    limit=100,
                    timeout_ms=None,  # the offline benchmark runs unbounded
                ),
            )
        if reworked:
            await timed(
                "rework.most_reworked_activity",
                lambda s: service.rework_cases(
                    s,
                    result_id,
                    node_of[reworked],
                    after=None,
                    limit=100,
                    timeout_ms=None,  # the offline benchmark runs unbounded
                ),
            )
        for which, edge in (("most_frequent", edges[0]), ("least_frequent", edges[-1])):
            await timed(
                f"transition_pairs.{which}",
                lambda s, edge=edge: service.transition_pairs(
                    s, settings, result_id, edge, after=None, limit=100
                ),
            )
        await timed(
            "bottlenecks.median_top20",
            lambda s: service.bottlenecks(
                s, result_id, statistic="median", min_samples=5, limit=20
            ),
        )
    finally:
        await engine.dispose()
    return timings


def _overlay(database_url: str, result_id: str) -> dict[str, Any]:
    """The complete view's overlay through the HTTP API: status, latency, payload."""
    from fastapi.testclient import TestClient  # noqa: PLC0415

    from pulse.main import create_app  # noqa: PLC0415

    with TestClient(create_app(_settings(database_url))) as client:
        latencies = []
        response = None
        for _ in range(5):
            started = time.perf_counter()
            response = client.get(f"/api/v1/analytics/{result_id}/overlay")
            latencies.append((time.perf_counter() - started) * 1000)
        assert response is not None  # noqa: S101
        body = response.content
        return {
            "status": response.status_code,
            "median_ms": round(statistics.median(latencies), 1),
            "bytes": len(body),
            "gzip_bytes": len(gzip.compress(body)),
            "refused": response.status_code == 422,
        }


def _summary(values: list[float]) -> dict[str, float]:
    return {"median": statistics.median(values), "min": min(values), "max": max(values)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", nargs=2, metavar=("DATABASE_URL", "JOB_ID"))
    parser.add_argument("--only", help="scenario:events, e.g. itsm:10000")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--out", type=Path, help="also write the JSON report here")
    args = parser.parse_args()
    if args.run:  # subprocess mode
        sys.stdout.write(json.dumps(_run_one(*args.run)) + "\n")
        return 0

    selected = DATASETS
    if args.only:
        scenario, events = args.only.split(":")
        selected = [(scenario, int(events))]
    results: list[dict[str, Any]] = []
    environment: dict[str, Any] = {}
    for scenario, size in selected:
        source = _source(scenario, size)
        name, url = _fresh_database()
        try:
            environment = environment or _environment(url)
            dataset_id = _import(url, source)
            model_id = _discover(url, dataset_id)
            runs: list[dict[str, Any]] = []
            for run in range(args.runs):
                job_id, _status, request_ms = asyncio.run(_request(url, model_id, scenario))
                completed = subprocess.run(  # noqa: S603
                    [sys.executable, __file__, "--run", url, str(job_id)],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                measured = json.loads(completed.stdout.strip().splitlines()[-1])
                measured["cold_request_ms"] = request_ms
                runs.append(measured)
                if run + 1 < args.runs:
                    _forget(url, measured["result_id"])
            assert len({r["checksum"] for r in runs}) == 1, "a rerun gave another checksum"  # noqa: S101
            hits = [asyncio.run(_request(url, model_id, scenario)) for _ in range(5)]
            last = runs[-1]
            stage_names = sorted({key for r in runs for key in (r["stages_ms"] or {})})
            result = {
                "scenario": scenario,
                "requested_events": size,
                "events": last["events"],
                "cases": last["cases"],
                "adjacent_pairs": last["adjacent_pairs"],
                "lifecycle": last["lifecycle"],
                "runs": len(runs),
                "stages_ms": {
                    stage: _summary(
                        [r["stages_ms"][stage] for r in runs if stage in r["stages_ms"]]
                    )
                    for stage in stage_names
                },
                "attempt_ms": _summary([r["attempt_ms"] for r in runs]),
                "peak_rss_mib": _summary([r["peak_rss_mib"] for r in runs]),
                "cold_request_ms": _summary([r["cold_request_ms"] for r in runs]),
                "cache_hit": {
                    "statuses": sorted({status for _id, status, _ms in hits}),
                    "request_ms": _summary([ms for _id, _s, ms in hits]),
                },
                "provenance_first_page_ms": asyncio.run(
                    _provenance(url, uuid.UUID(last["result_id"]))
                ),
                "overlay_complete_view": _overlay(url, last["result_id"]),
            }
            results.append(result)
            sys.stderr.write(f"{scenario} {size}: {json.dumps(result)}\n")
        finally:
            _drop_database(name)
    report = json.dumps({"environment": environment, "results": results}, indent=2) + "\n"
    if args.out:
        args.out.write_text(report)
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
