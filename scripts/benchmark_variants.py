"""Variant grouping benchmark (Phase 05, T7): the grouping of ITSM logs of 10k, 100k and 1M
events, order-to-cash, a high-cardinality log, a log with dates only and a log with long names,
through the production pipeline.

For each log this script:

1. generates it (``pulse.synthetic``, or the generators below) into ``datasets/generated/``,
   records its seed and SHA-256, imports it into a throwaway, migrated database and counts
   nothing of this as measured;
2. requests a grouping through the service, as the API does, and runs one attempt of
   ``VariantPipeline`` in a fresh subprocess, so peak memory belongs to that attempt alone. The
   pipeline records each stage (retrieval, computation, verification, serialization which is
   the checksum, persistence). This is repeated ``--runs`` times (three), the result emptied
   in between, and the median and the range are reported. If the slowest run takes more than
   1.5 times the median, the whole series is repeated once, both series are kept and the
   second counts (plan, section 8);
3. after each attempt: ANALYZE (what autovacuum does within a minute), then the table and
   index sizes from the catalog, and the first and the middle page of the ranking, of the
   cases of the top variant and of the case list, through the HTTP API, five times each;
4. after the last run: a cache hit five times, ``EXPLAIN (ANALYZE, BUFFERS)`` of the two
   indexed reads (the ranking page and a variant's cases; the case list and the 80 percent
   window query as extras), the window query on its own, and the deletion of the dataset with
   its grouping (the cascade), once as ``EXPLAIN ANALYZE`` that is rolled back and once for
   real.

Nothing is optimised: a slow stage goes into the report with its share of the time. A
checksum that differs between runs is recorded as ``checksums_equal: false``, not hidden.

Usage, on the host (from the repository root, with ``make services`` running):

    uv run --project apps/api python scripts/benchmark_variants.py --smoke
    uv run --project apps/api python scripts/benchmark_variants.py --out part1.json \\
        --only itsm:10000 --only itsm:100000

In the project's API container (Linux; no uv, no git; repository mounted at /repo):

    docker compose run --rm --no-deps -v REPOSITORY:/repo -w /repo \\
        -e PULSE_BENCH_DATABASE_URL=postgresql+psycopg://pulse:pulse@postgres:5432/postgres \\
        api python scripts/benchmark_variants.py --out /repo/dist/part1.json --only itsm:10000

Parts are merged into one report with ``--merge part1.json part2.json --out report.json``.
Progress goes to stderr; the JSON report goes to ``--out`` and to stdout.
"""

import argparse
import asyncio
import csv
import hashlib
import io
import json
import os
import platform
import random
import re
import resource
import shutil
import socket
import statistics
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from benchmark_ingestion import (  # same directory: run as a script
    ADMIN_URL,
    GENERATED,
    REPOSITORY,
    _drop_database,
    _fresh_database,
)

DATASETS: list[tuple[str, int]] = [
    ("itsm", 10_000),
    ("itsm", 100_000),
    ("itsm", 1_000_000),
    ("o2c", 1_000_000),
    ("high-cardinality", 1_000_000),
    ("dates-only", 1_000_000),
    ("long-names", 1_000_000),
]
SYNTHETIC = {"itsm", "o2c", "high-cardinality"}  # the scenarios of pulse.synthetic
EVENTS_PER_CASE = {"itsm": 5.7, "o2c": 7.4, "high-cardinality": 10.2}
LOCAL_GENERATOR = "variants-bench/1"  # bump it when a generator below changes
RAISED_LIMIT = 2_000_000  # the high-cardinality log has 1,003,536 events, as in Phase 04
MAPPING = {
    "case_id": "case_id",
    "activity": "activity",
    "timestamp": "timestamp",
    "resource": "resource",
    "lifecycle": "lifecycle",
}
HEADER = "case_id,activity,timestamp,resource,lifecycle"
GROUPING_TABLES = ["variant_grouping", "variant_activity", "variant", "variant_case"]
ALL_TABLES = ["variant_job", *GROUPING_TABLES]
PAGE_SIZE = 100
PAGE_REQUESTS = 5
STABILITY_FACTOR = 1.5
STAGES = [
    "retrieval_ms",
    "computation_ms",
    "verification_ms",
    "serialization_ms",
    "persistence_ms",
    "end_to_end_ms",
]


def _say(message: str) -> None:
    sys.stderr.write(message + "\n")


def _settings(database_url: str, max_events: int | None = None) -> Any:
    from pulse.config import Settings  # noqa: PLC0415  # app imports stay lazy

    values: dict[str, Any] = {
        "database_url": database_url,
        "redis_url": "redis://127.0.0.1:6379/15",
        "upload_dir": GENERATED / "uploads",
        "log_level": "WARNING",
    }
    if max_events is not None:  # otherwise the default of the product: the limit under test
        values["variants_max_events"] = max_events
    return Settings.model_validate(values)


def _limit_for(scenario: str) -> int | None:
    return RAISED_LIMIT if scenario == "high-cardinality" else None


# --- the logs --------------------------------------------------------------------------------


def _truncated(data: bytes, events: int) -> bytes:
    """The header and exactly ``events`` rows. The last case may be cut short, which is a case."""
    lines = data.split(b"\n")
    if len(lines) - 1 < events + 1:
        msg = f"the log has fewer than {events} events"
        raise RuntimeError(msg)
    return b"\n".join(lines[: events + 1]) + b"\n"


def _synthetic(scenario: str, events: int, seed: int) -> bytes:
    """A ``pulse.synthetic`` log. ITSM and order-to-cash have exactly ``events`` rows, so that
    one million is the limit itself; high cardinality is what its generator gives (Phase 04)."""
    from pulse.synthetic.generator import generate, to_csv  # noqa: PLC0415

    cases = int(events / EVENTS_PER_CASE[scenario] * 1.03) + 1  # a little over: then cut
    if scenario == "high-cardinality":
        return to_csv(generate(scenario, int(events / EVENTS_PER_CASE[scenario]) + 1, seed=seed))
    while True:
        data = to_csv(generate(scenario, cases, seed=seed))
        if data.count(b"\n") - 1 >= events:
            return _truncated(data, events)
        cases = int(cases * 1.05) + 1


def _dates_only(events: int, seed: int) -> bytes:
    """Timestamps are dates, so events of a day share an instant. Cases of 6 to 14 steps follow
    one of 300 paths (the first are common) and put two or three steps on each day. In the
    second half of the log the events of one day are written in the opposite order: the same
    instants, another order, which is what a comparison of two halves has to tell apart."""
    rng = random.Random(seed)  # noqa: S311  # test data, not cryptography
    activities = [f"Step {number:02d}" for number in range(12)]
    paths = [["Open", *rng.choices(activities, k=rng.randint(4, 12)), "Close"] for _ in range(300)]
    cumulative = [sum(1 / (rank + 1) for rank in range(n + 1)) for n in range(len(paths))]
    start = date(2020, 1, 6)
    lines = [HEADER]
    index = 0
    while len(lines) - 1 < events:
        index += 1
        path = rng.choices(paths, cum_weights=cumulative)[0]
        day = start + timedelta(days=index // 40)
        position = 0
        while position < len(path):
            size = rng.choice([1, 2, 2, 3, 3])
            group = path[position : position + size]
            position += size
            if len(lines) - 1 >= events // 2:
                group = group[::-1]
            lines.extend(f"DAT-{index:07d},{name},{day.isoformat()},," for name in group)
            day += timedelta(days=1)
    return ("\n".join(lines[: events + 1]) + "\n").encode()


def _long_names(events: int, seed: int) -> bytes:
    """The ITSM log with every case ID and activity name made 64 characters long, so that
    text dominates memory and the file (about 160 MB at a million events) stays under the
    upload limit of 200 MiB. The mapping from short to long is one to one."""
    reader = csv.reader(io.StringIO(_synthetic("itsm", events, seed).decode()))
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(next(reader))
    last_case, last_long = "", ""
    for row in reader:
        if row[0] != last_case:
            last_case = row[0]
            last_long = f"{row[0]}-{hashlib.sha256(row[0].encode()).hexdigest()}"[:64]
        row[0] = last_long
        row[1] = f"{row[1]} ".ljust(64, ".")
        writer.writerow(row)
    return out.getvalue().encode()


def _source(scenario: str, events: int) -> dict[str, Any]:
    """The log's file, with its seed and SHA-256. Generated once, then reused."""
    from pulse.synthetic.generator import GENERATOR_VERSION  # noqa: PLC0415

    seed = events
    version = f"{GENERATOR_VERSION}+{LOCAL_GENERATOR}".replace("/", "-")
    path = GENERATED / f"bench-variants-{scenario}-{events}-{version}" / "events.csv"
    if not path.exists():
        _say(f"generating {scenario} {events} (seed {seed})")
        path.parent.mkdir(parents=True, exist_ok=True)
        if scenario in SYNTHETIC:
            data = _synthetic(scenario, events, seed)
        elif scenario == "dates-only":
            data = _dates_only(events, seed)
        else:
            data = _long_names(events, seed)
        path.write_bytes(data)
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return {
        "path": path,
        "seed": seed,
        "generator": GENERATOR_VERSION if scenario in SYNTHETIC else LOCAL_GENERATOR,
        "file": {"name": path.name, "bytes": path.stat().st_size, "sha256": digest.hexdigest()},
    }


# --- setup, not measured -----------------------------------------------------------------------


def _import(database_url: str, source: Path, scenario: str) -> uuid.UUID:
    from sqlalchemy import create_engine  # noqa: PLC0415

    from pulse.modules.ingestion.models import IngestionJob, JobStatus  # noqa: PLC0415
    from pulse.modules.ingestion.options import IngestionOptions  # noqa: PLC0415
    from pulse.modules.ingestion.pipeline import IngestionPipeline  # noqa: PLC0415
    from pulse.modules.ingestion.uploads import staged_path  # noqa: PLC0415

    settings = _settings(database_url, _limit_for(scenario))
    engine = create_engine(database_url)
    job_id = uuid.uuid4()
    staged = staged_path(settings.upload_dir, job_id)
    staged.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, staged)
    values: dict[str, Any] = {"dataset_name": "bench", "mapping": MAPPING}
    if scenario == "dates-only":
        values["assume_timezone"] = "UTC"  # a date has no offset
    options = IngestionOptions.model_validate(values)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    with engine.begin() as connection:
        connection.execute(
            IngestionJob.__table__.insert().values(  # type: ignore[attr-defined]
                id=job_id,
                status=JobStatus.PENDING,
                dataset_name="bench",
                source_filename=source.name,
                source_format="csv",
                source_sha256=digest,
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
    if dataset_id is None:
        msg = "the import did not publish a dataset"
        raise RuntimeError(msg)
    return uuid.UUID(str(dataset_id))


class _NoQueue:
    def enqueue(self, job_id: uuid.UUID) -> None:
        pass


async def _request(
    database_url: str, dataset_id: uuid.UUID, scenario: str
) -> tuple[uuid.UUID, str, float]:
    """(job id, its status, milliseconds) for one grouping request, as the API makes it."""
    from pulse.database import create_engine, create_sessionmaker  # noqa: PLC0415
    from pulse.modules.variants import service  # noqa: PLC0415

    settings = _settings(database_url, _limit_for(scenario))
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            started = time.perf_counter()
            job, _created = await service.request_grouping(
                session, settings, _NoQueue(), dataset_id
            )
            elapsed = (time.perf_counter() - started) * 1000
            return job.id, job.status.value, round(elapsed, 1)
    finally:
        await engine.dispose()


def _forget(database_url: str) -> None:
    """Empty the job and result tables, so that the next run computes again, in clean files
    (a TRUNCATE gives new ones, so that a later run does not carry the dead rows of an earlier
    one). Throwaway database of this script only."""
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE variant_job, variant_grouping CASCADE"))
    engine.dispose()


def _analyze(database_url: str) -> None:
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.execute(text(f"ANALYZE {', '.join(ALL_TABLES)}"))
    engine.dispose()


# --- one attempt, in a subprocess --------------------------------------------------------------


def _peak_rss_mib() -> float:
    """The most memory this process has held so far.

    On Linux ``ru_maxrss`` starts at the peak of the process that started this one, which here
    is the import of the log, so it cannot be used. ``VmHWM`` belongs to the program that runs
    now: it starts again when the subprocess does.
    """
    if platform.system() == "Darwin":  # asked at run time: mypy would skip the other branch
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20  # bytes on macOS
    status = Path("/proc/self/status").read_text(encoding="ascii")
    found = re.search(r"^VmHWM:\s+(\d+) kB$", status, re.MULTILINE)
    if found is None:
        msg = "this system does not report VmHWM"
        raise RuntimeError(msg)
    return int(found.group(1)) / 1024


def _run_one(database_url: str, job_id: str, max_events: int | None) -> dict[str, Any]:
    """Runs inside the subprocess: one attempt of the production pipeline, measured."""
    from sqlalchemy import create_engine  # noqa: PLC0415

    from pulse.modules.variants.identity import grouping_id_for  # noqa: PLC0415
    from pulse.modules.variants.models import VariantGrouping, VariantJob  # noqa: PLC0415
    from pulse.modules.variants.pipeline import VariantPipeline  # noqa: PLC0415

    engine = create_engine(database_url)
    before = _peak_rss_mib()
    started = time.perf_counter()
    outcome = VariantPipeline(engine, _settings(database_url, max_events)).run(uuid.UUID(job_id))
    elapsed = time.perf_counter() - started
    peak = _peak_rss_mib()
    with engine.connect() as connection:
        job = connection.execute(
            VariantJob.__table__.select().where(VariantJob.id == uuid.UUID(job_id))
        ).one()
        grouping = connection.execute(
            VariantGrouping.__table__.select().where(
                VariantGrouping.id == grouping_id_for(job.cache_key)
            )
        ).one_or_none()
    engine.dispose()
    return {
        "outcome": outcome.value,
        "error": job.error_code,
        "grouping_id": str(grouping.id) if grouping else None,
        "checksum": grouping.checksum if grouping else None,
        "totals": {
            name: getattr(grouping, name)
            for name in (
                "events",
                "steps",
                "cases",
                "cases_with_steps",
                "cases_with_other_events",
                "order_dependent_cases",
                "variants",
                "activities",
            )
        }
        if grouping
        else None,
        "stages_ms": job.timings,
        "attempt_ms": round(elapsed * 1000),
        "peak_rss_mib": round(peak, 1),
        "rss_before_mib": round(before, 1),
    }


def _attempt(database_url: str, job_id: uuid.UUID, scenario: str) -> dict[str, Any]:
    limit = _limit_for(scenario)
    command = [str(Path(__file__).resolve()), "--run", database_url, str(job_id), str(limit or 0)]
    completed = subprocess.run(  # noqa: S603
        [sys.executable, *command], stdout=subprocess.PIPE, text=True, check=True
    )
    measured: dict[str, Any] = json.loads(completed.stdout.strip().splitlines()[-1])
    if measured["outcome"] != "completed":
        msg = f"the attempt ended as {measured['outcome']} ({measured['error']})"
        raise RuntimeError(msg)
    return measured


# --- what is read after an attempt -------------------------------------------------------------


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _sizes(database_url: str) -> dict[str, Any]:
    """Bytes of each table and each index, from the catalog."""
    from sqlalchemy import bindparam, create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url)
    tables: Any = bindparam("tables", expanding=True)
    with engine.connect() as connection:
        found = connection.execute(
            text(
                "SELECT relname, pg_relation_size(oid) AS heap,"
                " pg_table_size(oid) - pg_relation_size(oid) AS toast_and_maps,"
                " pg_indexes_size(oid) AS indexes, pg_total_relation_size(oid) AS total"
                " FROM pg_class WHERE relkind = 'r' AND relnamespace = 'public'::regnamespace"
                " AND relname IN :tables"
            ).bindparams(tables),
            {"tables": ALL_TABLES},
        ).all()
        indexes = connection.execute(
            text(
                "SELECT t.relname AS tbl, i.relname AS idx, pg_relation_size(i.oid) AS bytes"
                " FROM pg_index x JOIN pg_class i ON i.oid = x.indexrelid"
                " JOIN pg_class t ON t.oid = x.indrelid"
                " WHERE t.relnamespace = 'public'::regnamespace AND t.relname IN :tables"
                " ORDER BY t.relname, i.relname"
            ).bindparams(tables),
            {"tables": ALL_TABLES},
        ).all()
        rows = {
            name: connection.scalar(text(f"SELECT count(*) FROM {name}"))  # noqa: S608
            for name in ["variant_activity", "variant", "variant_case"]
        }
    engine.dispose()
    by_table = {
        row.relname: {
            "heap": row.heap,
            "toast_and_maps": row.toast_and_maps,
            "indexes": row.indexes,
            "total": row.total,
            "index_bytes": {i.idx: i.bytes for i in indexes if i.tbl == row.relname},
        }
        for row in found
    }
    grouping_total = sum(by_table[name]["total"] for name in GROUPING_TABLES)
    return {"tables": by_table, "rows": rows, "grouping_total_bytes": grouping_total}


def _plan(database_url: str, grouping_id: uuid.UUID) -> dict[str, Any]:
    """What the page measurements and the EXPLAINs read: the top variant, the middle of the
    ranking, and the case IDs from which the middle pages start."""
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url)
    gid = str(grouping_id)
    with engine.connect() as connection:
        totals = connection.execute(
            text("SELECT variants, cases FROM variant_grouping WHERE id = :g"), {"g": gid}
        ).one()
        top = connection.execute(
            text("SELECT number, cases FROM variant WHERE grouping_id = :g AND position = 1"),
            {"g": gid},
        ).one()
        middle_case = connection.scalar(
            text(
                "SELECT case_id FROM variant_case WHERE grouping_id = :g"
                " ORDER BY case_id OFFSET :o LIMIT 1"
            ),
            {"g": gid, "o": totals.cases // 2},
        )
        middle_variant_case = connection.scalar(
            text(
                "SELECT case_id FROM variant_case WHERE grouping_id = :g AND variant_number = :n"
                " ORDER BY case_id OFFSET :o LIMIT 1"
            ),
            {"g": gid, "n": top.number, "o": top.cases // 2},
        )
    engine.dispose()
    return {
        "grouping_id": gid,
        "variants": totals.variants,
        "cases": totals.cases,
        "top_variant": top.number,
        "top_variant_cases": top.cases,
        "middle_position": totals.variants // 2,
        "middle_case_id": middle_case,
        "middle_variant_case_id": middle_variant_case,
    }


def _stats(values: list[float]) -> dict[str, float]:
    return {
        "median": round(statistics.median(values), 1),
        "min": round(min(values), 1),
        "max": round(max(values), 1),
    }


class _Server:
    """The API of the product in a process of its own, on a free local port, as it is deployed:
    uvicorn and ``pulse.main:create_app``. The production image has no test client, and a real
    server also times what a client sees."""

    def __init__(self, database_url: str, scenario: str) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        environment = {
            **os.environ,
            "PULSE_DATABASE_URL": database_url,
            "PULSE_REDIS_URL": os.environ.get("PULSE_REDIS_URL", "redis://127.0.0.1:6379/15"),
            "PULSE_LOG_LEVEL": "WARNING",
        }
        limit = _limit_for(scenario)
        if limit is not None:
            environment["PULSE_VARIANTS_MAX_EVENTS"] = str(limit)
        command = [
            sys.executable, "-m", "uvicorn", "--factory", "pulse.main:create_app",
            "--host", "127.0.0.1", "--port", str(self.port), "--log-level", "warning",
            "--no-access-log",
        ]  # fmt: skip
        self.process = subprocess.Popen(command, env=environment)  # noqa: S603
        deadline = time.monotonic() + 60
        while True:
            try:
                with urllib.request.urlopen(self.url("/health/live"), timeout=2):  # noqa: S310
                    return
            except OSError:
                if time.monotonic() > deadline or self.process.poll() is not None:
                    self.stop()
                    msg = "the API did not start"
                    raise RuntimeError(msg) from None
                time.sleep(0.2)

    def url(self, path: str, query: dict[str, Any] | None = None) -> str:
        suffix = f"?{urllib.parse.urlencode(query)}" if query else ""
        return f"http://127.0.0.1:{self.port}{path}{suffix}"

    def stop(self) -> None:
        self.process.terminate()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()


def _pages(database_url: str, scenario: str, plan: dict[str, Any]) -> dict[str, Any]:
    """The first and the middle page of three lists through the HTTP API, five times each."""
    from pulse.pagination import cursor_scope, encode_cursor  # noqa: PLC0415

    gid = plan["grouping_id"]
    base = f"/api/v1/variant-groupings/{gid}"
    top = plan["top_variant"]
    ranking_scope = cursor_scope("variant-ranking/1", uuid.UUID(gid))
    case_scope = cursor_scope("variant-cases/1", uuid.UUID(gid), None, None, None, None)
    variant_scope = cursor_scope("variant-cases/1", uuid.UUID(gid), top, None, None, None)
    requests: dict[str, tuple[str, dict[str, Any], str | None]] = {
        "ranking.first": (f"{base}/variants", {}, None),
        "ranking.middle": (
            f"{base}/variants",
            {},
            encode_cursor([plan["middle_position"]], scope=ranking_scope),
        ),
        "variant_cases.first": (f"{base}/cases", {"variant": top}, None),
        "variant_cases.middle": (
            f"{base}/cases",
            {"variant": top},
            encode_cursor([plan["middle_variant_case_id"]], scope=variant_scope),
        ),
        "case_list.first": (f"{base}/cases", {}, None),
        "case_list.middle": (
            f"{base}/cases",
            {},
            encode_cursor([plan["middle_case_id"]], scope=case_scope),
        ),
    }
    pages: dict[str, Any] = {}
    server = _Server(database_url, scenario)
    try:
        for name, (path, params, cursor) in requests.items():
            query: dict[str, Any] = {**params, "limit": PAGE_SIZE}
            if cursor is not None:
                query["cursor"] = cursor
            latencies = []
            content = b""
            for _ in range(PAGE_REQUESTS):
                started = time.perf_counter()
                # An HTTP error raises here, with its status: a page that fails is not timed.
                with urllib.request.urlopen(server.url(path, query), timeout=60) as response:  # noqa: S310
                    content = response.read()
                latencies.append((time.perf_counter() - started) * 1000)
            body = json.loads(content)
            pages[name] = {
                **_stats(latencies),
                "items": len(body["items"]),
                "bytes": len(content),
                "samples_ms": [round(value, 1) for value in latencies],
            }
            if name == "ranking.first":
                pages["variants_for_80_percent"] = body["variants_for_80_percent"]
    finally:
        server.stop()
    return pages


def _load() -> list[float]:
    return [round(value, 2) for value in os.getloadavg()]


# --- after the last run ------------------------------------------------------------------------


async def _cache_hits(database_url: str, dataset_id: uuid.UUID, scenario: str) -> dict[str, Any]:
    hits = [await _request(database_url, dataset_id, scenario) for _ in range(5)]
    return {
        "statuses": sorted({status for _id, status, _ms in hits}),
        "request_ms": _stats([ms for _id, _status, ms in hits]),
    }


async def _cover(database_url: str, plan: dict[str, Any], scenario: str) -> dict[str, Any]:
    """The window query that every page of the ranking runs, on its own, five times."""
    from pulse.database import create_engine, create_sessionmaker  # noqa: PLC0415
    from pulse.modules.variants.service import _COVER  # noqa: PLC0415

    engine = create_engine(_settings(database_url, _limit_for(scenario)))
    latencies = []
    value = None
    try:
        async with create_sessionmaker(engine)() as session:
            selected = await session.scalar(_selected_cases(), {"g": plan["grouping_id"]})
        for _ in range(PAGE_REQUESTS):
            async with create_sessionmaker(engine)() as session:
                started = time.perf_counter()
                value = await session.scalar(
                    _COVER, {"grouping_id": plan["grouping_id"], "selected": selected}
                )
                latencies.append((time.perf_counter() - started) * 1000)
    finally:
        await engine.dispose()
    return {"variants_for_80_percent": value, "ms": _stats(latencies)}


def _selected_cases() -> Any:
    from sqlalchemy import text  # noqa: PLC0415

    return text("SELECT cases_with_steps FROM variant_grouping WHERE id = :g")


def _explain(connection: Any, statement: str) -> dict[str, Any]:
    rows = connection.exec_driver_sql(f"EXPLAIN (ANALYZE, BUFFERS) {statement}")
    lines = [row[0] for row in rows]
    timing: dict[str, float] = {}
    for line in lines:
        if match := re.search(r"(Planning|Execution) Time: ([\d.]+) ms", line):
            timing[f"{match.group(1).lower()}_ms"] = float(match.group(2))
    return {"statement": statement, **timing, "plan": lines}


def _explains(database_url: str, plan: dict[str, Any]) -> dict[str, Any]:
    """EXPLAIN (ANALYZE, BUFFERS) of the two indexed reads, as the service writes them, at the
    middle of their lists; the case list and the window query are extras."""
    from sqlalchemy import create_engine  # noqa: PLC0415

    gid = _quote(plan["grouping_id"])
    top, limit = plan["top_variant"], PAGE_SIZE + 1
    statements = {
        "ranking_page_middle": (
            "SELECT number, position, rank, tied, cases, order_dependent_cases, step_count,"  # noqa: S608  # this script's own values
            " steps[1:30] FROM variant"
            f" WHERE grouping_id = {gid} AND position > {int(plan['middle_position'])}"
            f" ORDER BY position LIMIT {limit}"
        ),
        "variant_cases_middle": (
            "SELECT case_id, variant_number, started_us, ended_us, other_events,"  # noqa: S608  # this script's own values
            " instants IS NOT NULL FROM variant_case"
            f" WHERE grouping_id = {gid} AND variant_number = {int(top)}"
            f" AND case_id > {_quote(plan['middle_variant_case_id'])}"
            f" ORDER BY case_id LIMIT {limit}"
        ),
        "case_list_middle (extra)": (
            "SELECT case_id, variant_number, started_us, ended_us, other_events,"  # noqa: S608  # this script's own values
            " instants IS NOT NULL FROM variant_case"
            f" WHERE grouping_id = {gid} AND case_id > {_quote(plan['middle_case_id'])}"
            f" ORDER BY case_id LIMIT {limit}"
        ),
        "variants_for_80_percent (extra)": (
            "SELECT min(position) FROM (SELECT position, sum(cases) OVER (ORDER BY position)"  # noqa: S608  # this script's own values
            f" AS covered FROM variant WHERE grouping_id = {gid}) AS running"
            " WHERE covered * 100 >="
            f" (SELECT cases_with_steps FROM variant_grouping WHERE id = {gid}) * 80"
        ),
    }
    engine = create_engine(database_url)
    with engine.connect() as connection:
        found = {name: _explain(connection, statement) for name, statement in statements.items()}
    engine.dispose()
    return found


async def _delete_for_real(database_url: str, dataset_id: uuid.UUID, scenario: str) -> float:
    from pulse.database import create_engine, create_sessionmaker  # noqa: PLC0415
    from pulse.modules.event_logs import service as event_logs  # noqa: PLC0415

    engine = create_engine(_settings(database_url, _limit_for(scenario)))
    try:
        async with create_sessionmaker(engine)() as session:
            started = time.perf_counter()
            await event_logs.delete_dataset(session, dataset_id)
            return round((time.perf_counter() - started) * 1000, 1)
    finally:
        await engine.dispose()


def _deletion(database_url: str, dataset_id: uuid.UUID, scenario: str) -> dict[str, Any]:
    """Deleting the dataset with its grouping. First as EXPLAIN ANALYZE in a transaction that
    is rolled back, which times every foreign-key trigger (the cascade over the variant
    tables) apart from the events; then for real, through the service, as the API does."""
    from sqlalchemy import create_engine  # noqa: PLC0415

    engine = create_engine(database_url)
    with engine.connect() as connection:
        statement = f"DELETE FROM dataset WHERE id = {_quote(str(dataset_id))}"  # noqa: S608  # quoted values of this script's own database
        explained = _explain(connection, statement)
        connection.rollback()
    engine.dispose()
    pattern = r"Trigger for constraint (\S+?)(?: on \S+)?: time=([\d.]+) calls=(\d+)"
    triggers: list[tuple[str, float, int]] = []
    for line in explained["plan"]:
        if match := re.search(pattern, line):
            name, spent, calls = match.groups()
            triggers.append((name, float(spent), int(calls)))
    variant_ms = sum(spent for name, spent, _ in triggers if "variant" in name)
    return {
        "explain_rolled_back_ms": explained.get("execution_ms"),
        "triggers": [
            {"constraint": name, "ms": spent, "calls": calls} for name, spent, calls in triggers
        ],
        "variant_triggers_ms": round(variant_ms, 1),
        "explain": explained["plan"],
        "real_delete_ms": asyncio.run(_delete_for_real(database_url, dataset_id, scenario)),
    }


# --- one log -----------------------------------------------------------------------------------


def _summary(values: list[float]) -> dict[str, float]:
    return {"median": statistics.median(values), "min": min(values), "max": max(values)}


def _end_to_end(run: dict[str, Any]) -> float:
    return float((run["stages_ms"] or {}).get("end_to_end_ms", run["attempt_ms"]))


def _unstable(runs: list[dict[str, Any]]) -> bool:
    """The plan's rule: the slowest run took more than 1.5 times the median."""
    times = [_end_to_end(run) for run in runs]
    return max(times) > STABILITY_FACTOR * statistics.median(times)


def _series(
    url: str, dataset_id: uuid.UUID, scenario: str, count: int, label: str
) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for number in range(count):
        job_id, _status, request_ms = asyncio.run(_request(url, dataset_id, scenario))
        load_before = _load()
        run = _attempt(url, job_id, scenario)
        run["cold_request_ms"] = request_ms
        run["load_average_before_after"] = [load_before, _load()]
        _say(
            f"  {label} run {number + 1}: {_end_to_end(run):.0f} ms, "
            f"{run['peak_rss_mib']} MiB, checksum {run['checksum'][:12]}"
        )
        _analyze(url)
        run["storage"] = _sizes(url)
        plan = _plan(url, uuid.UUID(run["grouping_id"]))
        run["pages_ms"] = _pages(url, scenario, plan)
        runs.append(run)
        if number + 1 < count:  # the last result stays: it is read again after the series
            _forget(url)
    return runs


def _stage_shares(runs: list[dict[str, Any]]) -> dict[str, float]:
    """Each stage's share of the attempt, in percent: the median of the runs' shares."""
    parts = STAGES[:-1]
    shares: dict[str, float] = {}
    for stage in parts:
        shares[stage] = round(
            statistics.median(
                100 * run["stages_ms"][stage] / run["stages_ms"]["end_to_end_ms"] for run in runs
            ),
            1,
        )
    shares["other_ms (heartbeats, rounding)"] = round(
        statistics.median(
            100 * (1 - sum(run["stages_ms"][s] for s in parts) / run["stages_ms"]["end_to_end_ms"])
            for run in runs
        ),
        1,
    )
    return shares


def _page_summary(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """The median of each run's median, and the range of them, for every page."""
    names = [name for name in runs[0]["pages_ms"] if name != "variants_for_80_percent"]
    return {
        name: {
            **_summary([run["pages_ms"][name]["median"] for run in runs]),
            "items": runs[-1]["pages_ms"][name]["items"],
            "bytes": runs[-1]["pages_ms"][name]["bytes"],
        }
        for name in names
    }


def _storage_summary(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """The highest of the runs, which is what a budget is held against."""
    worst = max(runs, key=lambda run: run["storage"]["grouping_total_bytes"])["storage"]
    return {
        "grouping_total_bytes_by_run": [run["storage"]["grouping_total_bytes"] for run in runs],
        "grouping_total_bytes_highest": worst["grouping_total_bytes"],
        "highest_run_tables": worst["tables"],
        "highest_run_rows": worst["rows"],
    }


def _result(
    scenario: str,
    size: int,
    source: dict[str, Any],
    series: list[list[dict[str, Any]]],
    extras: dict[str, Any],
) -> dict[str, Any]:
    counting = series[-1]
    everything = [run for runs in series for run in runs]
    checksums = sorted({run["checksum"] for run in everything})
    return {
        "scenario": scenario,
        "requested_events": size,
        "seed": source["seed"],
        "generator": source["generator"],
        "source_file": source["file"],
        "event_limit": _limit_for(scenario) or "default (1,000,000)",
        "totals": counting[-1]["totals"],
        "counts": True,
        "series_count": len(series),
        "repeated_because_unstable": len(series) > 1,
        "series": [{"runs": runs} for runs in series],
        "counting_series": len(series) - 1,
        "checksums": checksums,
        "checksums_equal": len(checksums) == 1,
        "end_to_end_ms": _summary([_end_to_end(run) for run in counting]),
        "stages_ms": {
            stage: _summary([run["stages_ms"][stage] for run in counting]) for stage in STAGES
        },
        "stage_share_percent": _stage_shares(counting),
        "peak_rss_mib": _summary([run["peak_rss_mib"] for run in counting]),
        "peak_rss_mib_highest_of_all_runs": max(run["peak_rss_mib"] for run in everything),
        "cold_request_ms": _summary([run["cold_request_ms"] for run in counting]),
        "storage": _storage_summary(counting),
        "pages_ms": _page_summary(counting),
        "variants_for_80_percent": counting[-1]["pages_ms"]["variants_for_80_percent"],
        **extras,
    }


def _benchmark(scenario: str, size: int, runs: int) -> dict[str, Any]:
    source = _source(scenario, size)
    name, url = _fresh_database()
    try:
        _say(f"{scenario} {size}: database {name}; importing")
        dataset_id = _import(url, source["path"], scenario)
        series = [_series(url, dataset_id, scenario, runs, "series 1")]
        if _unstable(series[0]):
            _say("  the slowest run took more than 1.5 times the median: repeating the series")
            _forget(url)
            series.append(_series(url, dataset_id, scenario, runs, "series 2"))
        last = series[-1][-1]
        plan = _plan(url, uuid.UUID(last["grouping_id"]))
        extras = {
            "cache_hit": asyncio.run(_cache_hits(url, dataset_id, scenario)),
            "variants_for_80_percent_query": asyncio.run(_cover(url, plan, scenario)),
            "explain": _explains(url, plan),
            "page_plan": {key: value for key, value in plan.items() if key != "middle_case_id"},
            "delete_dataset": _deletion(url, dataset_id, scenario),
        }
        result = _result(scenario, size, source, series, extras)
        _say(f"{scenario} {size}: {_end_to_end_summary(result)}")
        return result
    finally:
        _drop_database(name)  # only the database that this script created


def _end_to_end_summary(result: dict[str, Any]) -> str:
    e2e = result["end_to_end_ms"]
    return (
        f"end to end {e2e['median']:.0f} ms ({e2e['min']:.0f}-{e2e['max']:.0f}), peak "
        f"{result['peak_rss_mib']['max']} MiB, checksums equal: {result['checksums_equal']}"
    )


# --- environment, parts and the report ----------------------------------------------------------


def _read(path: str) -> str:
    try:
        return Path(path).read_text()
    except OSError:
        return ""


def _sysctl(key: str) -> str:
    return subprocess.run(  # noqa: S603
        ["/usr/sbin/sysctl", "-n", key], capture_output=True, text=True, check=False
    ).stdout.strip()


def _commit() -> str | None:
    """The commit of the repository, if git is there (it is not in the container), else the
    one that the person running it states in PULSE_BENCH_COMMIT."""
    git = shutil.which("git")
    if git is None:
        return os.environ.get("PULSE_BENCH_COMMIT")
    found = subprocess.run(  # noqa: S603
        [git, "rev-parse", "HEAD"], capture_output=True, text=True, check=False, cwd=REPOSITORY
    )
    return found.stdout.strip() or os.environ.get("PULSE_BENCH_COMMIT")


def _environment() -> dict[str, Any]:
    import polars  # noqa: PLC0415
    from sqlalchemy import create_engine, text  # noqa: PLC0415
    from sqlalchemy.engine import make_url  # noqa: PLC0415

    from pulse import __version__  # noqa: PLC0415
    from pulse.modules.variants.engine import (  # noqa: PLC0415
        ALGORITHM,
        ALGORITHM_VERSION,
        SCHEMA_VERSION,
    )

    admin = make_url(ADMIN_URL)
    engine = create_engine(admin)
    with engine.connect() as connection:
        postgres = connection.scalar(text("SHOW server_version"))
        shared = connection.scalar(text("SHOW shared_buffers"))
        work = connection.scalar(text("SHOW work_mem"))
    engine.dispose()
    container = Path("/.dockerenv").exists() or "docker" in _read("/proc/1/cgroup")
    cpu = platform.processor() or platform.machine()
    if sys.platform == "darwin":
        cpu = _sysctl("machdep.cpu.brand_string") or cpu
        memory = int(_sysctl("hw.memsize") or 0)
    else:
        memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        model = re.search(r"model name\s*:\s*(.+)", _read("/proc/cpuinfo"))
        cpu = model.group(1) if model else cpu
    return {
        "runs_in": "container" if container else "host",
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "cpu": cpu,
        "logical_cpus": os.cpu_count(),
        "memory_gib": round(memory / 2**30, 1),
        "container_memory_limit": _read("/sys/fs/cgroup/memory.max").strip() or None,
        "python": platform.python_version(),
        "polars": polars.__version__,
        "postgresql": postgres,
        "postgresql_host": f"{admin.host}:{admin.port}",
        "postgresql_shared_buffers": shared,
        "postgresql_work_mem": work,
        "pulse": __version__,
        "algorithm": f"{ALGORITHM} {ALGORITHM_VERSION}, schema {SCHEMA_VERSION}",
        "commit": _commit(),
        "arguments": sys.argv[1:],
    }


def _merge(paths: list[Path]) -> dict[str, Any]:
    """One report from several parts. A log that appears twice (a disturbed run, repeated) keeps
    both entries, and only the last one counts."""
    parts = [json.loads(path.read_text()) for path in paths]
    results: list[dict[str, Any]] = []
    for path, part in zip(paths, parts, strict=True):
        for result in part["results"]:
            results.append({**result, "part": path.name})
    for index, result in enumerate(results):
        later = any(
            (other["scenario"], other["requested_events"])
            == (result["scenario"], result["requested_events"])
            for other in results[index + 1 :]
        )
        result["counts"] = not later
    environments = [part["environment"] for part in parts]
    return {
        "environment": environments[0],
        "other_environments": [env for env in environments[1:] if env != environments[0]],
        "parts": [path.name for path in paths],
        "results": results,
    }


def _selection(args: argparse.Namespace) -> list[tuple[str, int]]:
    if args.smoke:
        return [("itsm", 10_000)]
    if not args.only:
        return DATASETS
    known = {scenario for scenario, _ in DATASETS}
    chosen = []
    for item in args.only:
        scenario, events = item.split(":")
        if scenario not in known:
            msg = f"unknown log {item}; choose a scenario from {sorted(known)}"
            raise SystemExit(msg)
        chosen.append((scenario, int(events)))
    return chosen


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", nargs=3, metavar=("DATABASE_URL", "JOB_ID", "MAX_EVENTS"))
    parser.add_argument("--only", action="append", help="scenario:events, e.g. itsm:10000")
    parser.add_argument("--smoke", action="store_true", help="one small log: itsm:10000")
    parser.add_argument(
        "--generate-only",
        action="store_true",
        help="write the log files and print their seed and SHA-256; no database",
    )
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--out", type=Path, help="also write the JSON report here")
    parser.add_argument("--merge", nargs="+", type=Path, help="merge parts into one report")
    args = parser.parse_args()
    if args.run:  # subprocess mode
        url, job_id, limit = args.run
        sys.stdout.write(json.dumps(_run_one(url, job_id, int(limit) or None)) + "\n")
        return 0
    if args.merge:
        report = json.dumps(_merge(args.merge), indent=2) + "\n"
    elif args.generate_only:
        logs = [
            {"scenario": scenario, "requested_events": size, **_source(scenario, size)}
            for scenario, size in _selection(args)
        ]
        report = json.dumps(logs, indent=2, default=str) + "\n"
    else:
        results = [_benchmark(scenario, size, args.runs) for scenario, size in _selection(args)]
        environment = _environment()
        report = json.dumps({"environment": environment, "results": results}, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report)
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
