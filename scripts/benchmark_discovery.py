"""Discovery benchmark: the directly-follows graph on 10k, 100k and 1M events, plus a
high-cardinality log, through the production pipeline.

For each dataset this script:

1. generates a synthetic log (``pulse.synthetic``) and imports it into a throwaway,
   migrated database with the production ingestion pipeline (not measured);
2. requests discovery through the service, as the API does, then runs one discovery
   attempt in a fresh subprocess, so peak memory belongs to that attempt alone. The
   pipeline records each stage: retrieval (COPY into Polars), ordering, the algorithm,
   canonical serialization with its checksum, and persistence;
3. requests the same model again (a cache hit) and times it;
4. times the first page (100 rows) of each provenance query for the most and the least
   frequent activity and transition.

Usage (from the repository root, with ``make services`` running):

    uv run --project apps/api python scripts/benchmark_discovery.py

Prints a JSON report. It records a baseline; nothing here is a target.
"""

import argparse
import asyncio
import json
import resource
import subprocess
import sys
import time
import uuid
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
    ("high-cardinality", 1_000_000),
]
EVENTS_PER_CASE = {"itsm": 5.7, "high-cardinality": 10.2}  # measured on each scenario
MAPPING = {
    "case_id": "case_id",
    "activity": "activity",
    "timestamp": "timestamp",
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
        }
    )


def _source(scenario: str, events: int) -> Path:
    from pulse.synthetic.generator import GENERATOR_VERSION, generate, to_csv  # noqa: PLC0415

    version = GENERATOR_VERSION.replace("/", "-")
    path = GENERATED / f"bench-{scenario}-{events}-{version}" / "events.csv"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        log = generate(scenario, int(events / EVENTS_PER_CASE[scenario]) + 1, seed=events)
        path.write_bytes(to_csv(log))
    return path


def _import(database_url: str, source: Path) -> uuid.UUID:
    import hashlib  # noqa: PLC0415
    import shutil  # noqa: PLC0415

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


async def _request(database_url: str, dataset_id: uuid.UUID) -> tuple[uuid.UUID, str, float]:
    """(job id, its status, milliseconds) for one discovery request, as the API makes it."""
    from pulse.database import create_engine, create_sessionmaker  # noqa: PLC0415
    from pulse.modules.discovery import service  # noqa: PLC0415
    from pulse.modules.discovery.engine import DiscoveryConfig  # noqa: PLC0415

    settings = _settings(database_url)
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            started = time.perf_counter()
            job, _created = await service.request_discovery(
                session, settings, _NoQueue(), dataset_id, DiscoveryConfig()
            )
            elapsed = (time.perf_counter() - started) * 1000
            return job.id, job.status.value, round(elapsed, 1)
    finally:
        await engine.dispose()


def _run_one(database_url: str, job_id: str) -> dict[str, Any]:
    """Runs inside the subprocess: one discovery attempt, measured."""
    from sqlalchemy import create_engine  # noqa: PLC0415

    from pulse.modules.discovery.models import DiscoveryJob, ProcessModel  # noqa: PLC0415
    from pulse.modules.discovery.pipeline import DiscoveryPipeline  # noqa: PLC0415

    engine = create_engine(database_url)
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    started = time.perf_counter()
    outcome = DiscoveryPipeline(engine, _settings(database_url)).run(uuid.UUID(job_id))
    elapsed = time.perf_counter() - started
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with engine.connect() as connection:
        job = connection.execute(
            DiscoveryJob.__table__.select().where(DiscoveryJob.id == uuid.UUID(job_id))
        ).one()
        model = connection.execute(
            ProcessModel.__table__.select().where(ProcessModel.id == job.model_id)
        ).one()
    engine.dispose()
    scale = 1 if sys.platform == "darwin" else 1024  # ru_maxrss: bytes on macOS, KiB on Linux
    return {
        "outcome": outcome.value,
        "model_id": str(model.id),
        "events": model.events,
        "cases": model.cases,
        "activities": model.activities,
        "transitions": model.transitions,
        "stages_ms": job.timings,
        "end_to_end_ms": round(elapsed * 1000),
        "peak_rss_mib": round(peak * scale / 2**20, 1),
        "rss_before_mib": round(before * scale / 2**20, 1),
    }


async def _provenance(database_url: str, model_id: uuid.UUID) -> dict[str, float]:
    """Milliseconds for the first page of each query, most and least frequent element."""
    from sqlalchemy import select  # noqa: PLC0415

    from pulse.database import create_engine, create_sessionmaker  # noqa: PLC0415
    from pulse.modules.discovery import service  # noqa: PLC0415
    from pulse.modules.discovery.models import ModelActivity, ModelTransition  # noqa: PLC0415

    settings = _settings(database_url)
    engine = create_engine(settings)
    timings: dict[str, float] = {}
    try:
        async with create_sessionmaker(engine)() as session:
            nodes = (
                await session.execute(
                    select(ModelActivity.node_id, ModelActivity.rank)
                    .where(ModelActivity.model_id == model_id)
                    .order_by(ModelActivity.rank)
                )
            ).all()
            edges = (
                await session.execute(
                    select(ModelTransition.edge_id, ModelTransition.rank)
                    .where(ModelTransition.model_id == model_id)
                    .order_by(ModelTransition.rank)
                )
            ).all()
        cases: dict[str, tuple[Any, Any, dict[str, Any]]] = {
            "activity_events": (service.activity_events, nodes, {"after": None}),
            "activity_cases": (service.activity_cases, nodes, {"after": None}),
            "transition_pairs": (service.transition_pairs, edges, {"after": None}),
            "transition_cases": (service.transition_cases, edges, {"after": None}),
        }
        for name, (query, elements, extra) in cases.items():
            for which, element in (
                ("most_frequent", elements[0]),
                ("least_frequent", elements[-1]),
            ):
                async with create_sessionmaker(engine)() as session:
                    started = time.perf_counter()
                    await query(session, settings, model_id, element[0], limit=100, **extra)
                    timings[f"{name}.{which}"] = round((time.perf_counter() - started) * 1000, 1)
    finally:
        await engine.dispose()
    return timings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", nargs=2, metavar=("DATABASE_URL", "JOB_ID"))
    parser.add_argument("--only", help="scenario:events, e.g. itsm:10000")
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
            job_id, _status, request_ms = asyncio.run(_request(url, dataset_id))
            completed = subprocess.run(  # noqa: S603
                [sys.executable, __file__, "--run", url, str(job_id)],
                capture_output=True,
                text=True,
                check=True,
            )
            measured = json.loads(completed.stdout.strip().splitlines()[-1])
            _again, status, hit_ms = asyncio.run(_request(url, dataset_id))
            result = {
                "scenario": scenario,
                "requested_events": size,
                **measured,
                "cold_request_ms": request_ms,
                "cache_hit": {"status": status, "request_ms": hit_ms},
                "provenance_first_page_ms": asyncio.run(
                    _provenance(url, uuid.UUID(measured["model_id"]))
                ),
            }
            results.append(result)
            sys.stderr.write(f"{scenario} {size}: {json.dumps(result)}\n")
        finally:
            _drop_database(name)
    sys.stdout.write(json.dumps({"environment": environment, "results": results}, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
