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

Comparisons, clusterings, filtered rankings and differences (T12) are chosen with
``--only t12:NAME[:EVENTS]``; see ``T12_LOGS``. Their parts, and a rerun of ``itsm:1000000``,
are added beside the grouping report, which stays as it is, with
``--merge part1.json part2.json --append REPORT --out REPORT``.
"""

import argparse
import asyncio
import csv
import hashlib
import io
import itertools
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
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, get_args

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
        elif scenario.startswith(("steps-limit", "budget-")):
            data = _t12_data(scenario, events, seed)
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


def _sizes(
    database_url: str,
    tables: list[str] = ALL_TABLES,
    counted: list[str] = ["variant_activity", "variant", "variant_case"],  # noqa: B006  # read only
    stored: list[str] = GROUPING_TABLES,
) -> dict[str, Any]:
    """Bytes of each table and each index, from the catalog."""
    from sqlalchemy import bindparam, create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url)
    listed: Any = bindparam("tables", expanding=True)
    with engine.connect() as connection:
        found = connection.execute(
            text(
                "SELECT relname, pg_relation_size(oid) AS heap,"
                " pg_table_size(oid) - pg_relation_size(oid) AS toast_and_maps,"
                " pg_indexes_size(oid) AS indexes, pg_total_relation_size(oid) AS total"
                " FROM pg_class WHERE relkind = 'r' AND relnamespace = 'public'::regnamespace"
                " AND relname IN :tables"
            ).bindparams(listed),
            {"tables": tables},
        ).all()
        indexes = connection.execute(
            text(
                "SELECT t.relname AS tbl, i.relname AS idx, pg_relation_size(i.oid) AS bytes"
                " FROM pg_index x JOIN pg_class i ON i.oid = x.indexrelid"
                " JOIN pg_class t ON t.oid = x.indrelid"
                " WHERE t.relnamespace = 'public'::regnamespace AND t.relname IN :tables"
                " ORDER BY t.relname, i.relname"
            ).bindparams(listed),
            {"tables": tables},
        ).all()
        rows = {
            name: connection.scalar(text(f"SELECT count(*) FROM {name}"))  # noqa: S608
            for name in counted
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
    grouping_total = sum(by_table[name]["total"] for name in stored)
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
    return _timed_pages(database_url, scenario, requests)


def _timed_pages(
    database_url: str, scenario: str, requests: dict[str, tuple[str, dict[str, Any], str | None]]
) -> dict[str, Any]:
    """Each request five times through a server of its own."""
    pages: dict[str, Any] = {}
    server = _Server(database_url, scenario)
    try:
        for name, (path, params, cursor) in requests.items():
            query: dict[str, Any] = dict(params)
            if not path.endswith("/difference"):  # a difference is one answer, not a page
                query["limit"] = PAGE_SIZE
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
                "items": len(body.get("items", body.get("changes", []))),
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
    return _explained(statement, [row[0] for row in rows])


def _explained(statement: str, lines: list[str]) -> dict[str, Any]:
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


# --- comparisons and clusters (T12) --------------------------------------------------------------
#
# ``--only t12:NAME[:EVENTS]``. One log is imported and grouped once (the grouping is not
# measured here), then each comparison or clustering is one cold attempt in its own subprocess,
# ``--runs`` times, under the same repeat rule as the grouping. EVENTS below the default is for a
# smoke test; the logs of the clustering budgets ignore it.


@dataclass(frozen=True)
class T12Log:
    source: str  # the scenario that ``_source`` generates
    compare: bool = False
    cluster: bool = False
    difference: bool = False  # two variants of 200 steps
    events: int = 1_000_000


T12_LOGS = {
    "itsm": T12Log("itsm", compare=True, cluster=True),
    "high-cardinality": T12Log("high-cardinality", compare=True, cluster=True),
    "dates-only": T12Log("dates-only", compare=True),
    "steps-limit": T12Log("steps-limit", compare=True),
    "steps-limit-late": T12Log("steps-limit-late", compare=True),
    "budget-unlike": T12Log("budget-unlike", cluster=True, difference=True, events=200_000),
    "budget-common": T12Log("budget-common", cluster=True, difference=True, events=200_000),
    "budget-scattered": T12Log("budget-scattered", cluster=True, difference=True, events=200_000),
    "budget-onestep": T12Log("budget-onestep", cluster=True, difference=True, events=200_000),
}
KIND_TABLES = {
    "comparison": ["variant_comparison", "variant_comparison_item"],
    "clustering": ["variant_clustering", "variant_cluster_member"],
}
BUDGET_VARIANTS, BUDGET_STEPS, BUDGET_ACTIVITIES = 1_000, 200, 50
ITSM_1M_T7_CHECKSUM = "a1f9ab2b4b75"


def _rows(cases: list[list[str]]) -> bytes:
    """One case a minute, its steps one second apart, so every instant is recorded."""
    start = datetime(2020, 1, 6, tzinfo=UTC)
    lines = [HEADER]
    for index, steps in enumerate(cases):
        moment = start + timedelta(minutes=index)
        lines.extend(
            f"T12-{index:07d},{name},"
            f"{(moment + timedelta(seconds=place)).strftime('%Y-%m-%dT%H:%M:%SZ')},,"
            for place, name in enumerate(steps)
        )
    return ("\n".join(lines) + "\n").encode()


def _steps_limit(events: int, seed: int, shared: int, permuted: int) -> bytes:
    """Cases that all have the same steps: ``shared`` steps in one order, then ``permuted``
    steps in every possible order. Half of the orders occur only in the first half of the cases
    and half only in the second, so a comparison of two halves has to try every one of the other
    side's orders for every variant, and finds none that fits. With nothing shared, two orders
    differ at once; with many shared steps a check walks almost the whole sequence."""
    rng = random.Random(seed)  # noqa: S311  # test data, not cryptography
    head = [f"Shared {number:02d}" for number in range(shared)]
    orders = list(itertools.permutations(f"Act {number}" for number in range(permuted)))
    rng.shuffle(orders)
    halves = (orders[: len(orders) // 2], orders[len(orders) // 2 :])
    count = events // (shared + permuted)
    cases = []
    for index in range(count):
        half = halves[index >= count // 2]
        cases.append([*head, *half[index % len(half)]])
    return _rows(cases)


def _budget(shape: str, seed: int) -> bytes:
    """As many variants as a clustering takes, each as long as it takes, one case each."""
    rng = random.Random(seed)  # noqa: S311  # test data, not cryptography
    activities = [f"Act {number:02d}" for number in range(BUDGET_ACTIVITIES)]
    base = rng.choices(activities, k=BUDGET_STEPS)
    seen: set[tuple[str, ...]] = set()
    cases: list[list[str]] = []
    while len(cases) < BUDGET_VARIANTS:
        if shape == "unlike":
            steps = rng.choices(activities, k=BUDGET_STEPS)
        elif shape == "common":
            steps = base[:180] + rng.choices(activities, k=BUDGET_STEPS - 180)
        else:
            steps = list(base)
            for place in rng.sample(range(BUDGET_STEPS), 8 if shape == "scattered" else 1):
                steps[place] = rng.choice([name for name in activities if name != steps[place]])
        if tuple(steps) not in seen:
            seen.add(tuple(steps))
            cases.append(steps)
    return _rows(cases)


def _t12_data(scenario: str, events: int, seed: int) -> bytes:
    if scenario == "steps-limit":
        return _steps_limit(events, seed, shared=0, permuted=7)
    if scenario == "steps-limit-late":
        return _steps_limit(events, seed, shared=44, permuted=6)
    return _budget(scenario.removeprefix("budget-"), seed)


def _child(arguments: list[str]) -> dict[str, Any]:
    """Run this script again in a fresh process and read the JSON on its last line."""
    command = [sys.executable, str(Path(__file__).resolve()), *arguments]
    completed = subprocess.run(command, stdout=subprocess.PIPE, text=True, check=True)  # noqa: S603
    measured: dict[str, Any] = json.loads(completed.stdout.strip().splitlines()[-1])
    return measured


def _run_result(database_url: str, job_id: str, max_events: int | None) -> dict[str, Any]:
    """Runs inside the subprocess: one attempt of a comparison or a clustering, measured."""
    from sqlalchemy import create_engine  # noqa: PLC0415

    from pulse.modules.variants.identity import (  # noqa: PLC0415
        clustering_id_for,
        comparison_id_for,
    )
    from pulse.modules.variants.models import (  # noqa: PLC0415
        VariantClustering,
        VariantComparison,
        VariantJob,
        VariantKind,
    )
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
        model: Any
        identify: Any
        if job.kind is VariantKind.COMPARISON:
            model, identify = VariantComparison, comparison_id_for
            columns = ["compared_steps", "limit_reached", "max_steps", "totals"]
        else:
            model, identify = VariantClustering, clustering_id_for
            columns = ["min_cases", "unavailable", "scope", "max_variants", "max_steps"]
        found = connection.execute(
            model.__table__.select().where(model.id == identify(job.cache_key))
        ).one_or_none()
    engine.dispose()
    return {
        "outcome": outcome.value,
        "error": job.error_code,
        "result_id": str(found.id) if found else None,
        "checksum": found.checksum if found else None,
        "result": {name: getattr(found, name) for name in columns} if found else None,
        "stages_ms": job.timings,
        "attempt_ms": round(elapsed * 1000),
        "peak_rss_mib": round(peak, 1),
        "rss_before_mib": round(before, 1),
    }


def _checks_alone(database_url: str, job_id: str) -> dict[str, Any]:
    """Runs inside a subprocess: the comparison engine on what the attempt reads, with the time
    spent deciding one-sided variants (the compared steps) taken apart from the rest. Not the
    attempt that is held against the budgets."""
    from sqlalchemy import create_engine  # noqa: PLC0415

    from pulse.modules.variants.engine import comparison  # noqa: PLC0415
    from pulse.modules.variants.models import VariantJob  # noqa: PLC0415
    from pulse.modules.variants.pipeline import ComparisonComputation  # noqa: PLC0415

    engine = create_engine(database_url)
    snapshot = engine.connect().execution_options(isolation_level="REPEATABLE READ")
    with snapshot as reader, reader.begin():
        job = reader.execute(
            VariantJob.__table__.select().where(VariantJob.id == uuid.UUID(job_id))
        ).one()
        source = ComparisonComputation().read(reader, job, _settings(database_url))
    engine.dispose()
    spent = [0.0, 0]
    decide = comparison._decide  # measured from outside, not changed

    def timed(*arguments: Any) -> Any:
        started = time.perf_counter()
        try:
            return decide(*arguments)
        finally:
            spent[0] += time.perf_counter() - started
            spent[1] += 1

    comparison._decide = timed  # type: ignore[assignment]
    started = time.perf_counter()
    compared = comparison.compare(source.variants, source.cases, source.max_steps)
    total = time.perf_counter() - started
    steps = compared.compared_steps
    return {
        "compare_ms": round(total * 1000, 1),
        "checks_ms": round(spent[0] * 1000, 1),
        "variants_checked": int(spent[1]),
        "compared_steps": steps,
        "limit_reached": compared.limit_reached,
        "us_per_compared_step": round(spent[0] * 1e6 / steps, 3) if steps else None,
        "compared_steps_per_second": round(steps / spent[0]) if steps and spent[0] else None,
    }


def _distances_alone(database_url: str, grouping_id: str) -> dict[str, Any]:
    """Runs inside a subprocess: which distances the clustering asks for, and then the time of
    those distances alone, three times."""
    import polars as pl  # noqa: PLC0415
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    from pulse.modules.variants.engine import clustering  # noqa: PLC0415

    settings = _settings(database_url)
    engine = create_engine(database_url)
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT number, position, cases, steps FROM variant WHERE grouping_id = :g"),
            {"g": grouping_id},
        ).all()
    engine.dispose()
    schema = {
        "number": pl.Int32(),
        "position": pl.Int32(),
        "cases": pl.Int32(),
        "steps": pl.List(pl.Int32()),
    }
    variants = pl.DataFrame([tuple(row) for row in rows], schema=schema, orient="row")
    distance = clustering.bounded_distance  # type: ignore[attr-defined]
    asked: list[tuple[str, str, int]] = []

    def recorded(a: str, b: str, limit: int) -> int:
        asked.append((a, b, limit))
        return distance(a, b, limit)

    clustering.bounded_distance = recorded  # type: ignore[attr-defined]
    clustering.cluster(
        variants,
        settings.variants_cluster_max_variants,
        settings.variants_cluster_max_steps,
        lambda: None,
    )
    times = []
    for _ in range(3):
        started = time.perf_counter()
        for a, b, limit in asked:
            distance(a, b, limit)
        times.append((time.perf_counter() - started) * 1000)
    return {"distances": len(asked), "ms": _stats(times)}


def _middle_of_halves(database_url: str, grouping_id: str) -> str:
    """The median case start, as an RFC 3339 time: where the two halves of a comparison meet."""
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url)
    with engine.connect() as connection:
        middle = connection.scalar(
            text(
                "SELECT started_us FROM variant_case WHERE grouping_id = :g ORDER BY started_us"
                " OFFSET (SELECT cases / 2 FROM variant_grouping WHERE id = :g) LIMIT 1"
            ),
            {"g": grouping_id},
        )
    engine.dispose()
    return (datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=middle)).isoformat()


async def _request_result(
    database_url: str, scenario: str, kind: str, grouping_id: str, middle: str | None
) -> tuple[uuid.UUID, float]:
    """(job id, milliseconds) for one comparison or clustering request, as the API makes it."""
    from pulse.database import create_engine, create_sessionmaker  # noqa: PLC0415
    from pulse.modules.variants import service  # noqa: PLC0415

    settings = _settings(database_url, _limit_for(scenario))
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            started = time.perf_counter()
            if kind == "comparison":
                job, _created = await service.request_comparison(
                    session,
                    settings,
                    _NoQueue(),
                    uuid.UUID(grouping_id),
                    service.parse_filter({"period": {"to": middle}}),
                    service.parse_filter({"period": {"from": middle}}),
                )
            else:
                job, _created = await service.request_clustering(
                    session, settings, _NoQueue(), uuid.UUID(grouping_id)
                )
            return job.id, round((time.perf_counter() - started) * 1000, 1)
    finally:
        await engine.dispose()


def _forget_results(database_url: str, kind: str) -> None:
    """Empty the jobs and the results of one kind; the grouping stays."""
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE variant_job, {KIND_TABLES[kind][0]} CASCADE"))
    engine.dispose()


def _result_sizes(database_url: str, kind: str) -> dict[str, Any]:
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.execute(text(f"ANALYZE {', '.join(KIND_TABLES[kind])}"))
    engine.dispose()
    tables = KIND_TABLES[kind]
    found = _sizes(database_url, tables=tables, counted=tables, stored=tables)
    return {
        "tables": found["tables"],
        "rows": found["rows"],
        "total_bytes": found["grouping_total_bytes"],
    }


def _resolved_halves(database_url: str, comparison_id: str) -> tuple[Any, Any, str]:
    """The two outcome expressions of a stored comparison, and its grouping's ID."""
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    from pulse.modules.variants import filters  # noqa: PLC0415
    from pulse.modules.variants.engine.filters import CaseFilter  # noqa: PLC0415

    engine = create_engine(database_url)
    with engine.connect() as connection:
        found = connection.execute(
            text(
                "SELECT grouping_id, filter_a, filter_b FROM variant_comparison WHERE id = :c"
            ),
            {"c": comparison_id},
        ).one()
    engine.dispose()
    a, b = (
        filters.outcome_expression(filters.resolve(CaseFilter.from_canonical(given), {}))
        for given in (found.filter_a, found.filter_b)
    )
    return a, b, str(found.grouping_id)


def _side_cases(grouping_id: str, side: str, a: Any, b: Any, variant: int | None) -> Any:
    """The case IDs of one side of a comparison, as the service selects them."""
    from sqlalchemy import select  # noqa: PLC0415

    from pulse.modules.variants import filters, service  # noqa: PLC0415
    from pulse.modules.variants.models import VariantCase  # noqa: PLC0415

    query = filters.with_variant(select(VariantCase.case_id)).where(
        VariantCase.grouping_id == uuid.UUID(grouping_id),
        service._side_condition(side, a, b),
    )
    if variant is not None:
        query = query.where(VariantCase.variant_number == variant)
    return query


def _comparison_requests(database_url: str, comparison_id: str, middle: str) -> dict[str, Any]:
    """Every page of a comparison and of the filtered ranking: name to (path, query, cursor)."""
    from sqlalchemy import create_engine, func, select, text  # noqa: PLC0415

    from pulse.modules.variants.api import _filter_key  # noqa: PLC0415
    from pulse.modules.variants.engine.filters import CaseFilter  # noqa: PLC0415
    from pulse.modules.variants.models import VariantCase  # noqa: PLC0415
    from pulse.modules.variants.schemas import Side  # noqa: PLC0415
    from pulse.pagination import cursor_scope, encode_cursor  # noqa: PLC0415

    a, b, gid = _resolved_halves(database_url, comparison_id)
    cid = uuid.UUID(comparison_id)
    base = f"/api/v1/variant-comparisons/{comparison_id}"
    requests: dict[str, tuple[str, dict[str, Any], str | None]] = {}

    def both(name: str, path: str, query: dict[str, Any], cursor: str | None) -> None:
        requests[f"{name}.first"] = (path, query, None)
        if cursor is not None:
            requests[f"{name}.middle"] = (path, query, cursor)

    engine = create_engine(database_url)
    with engine.connect() as connection:
        items = connection.scalar(
            text("SELECT count(*) FROM variant_comparison_item WHERE comparison_id = :c"),
            {"c": comparison_id},
        )
        top = connection.scalar(
            text(
                "SELECT variant_number FROM variant_comparison_item"
                " WHERE comparison_id = :c AND a_cases > 0 ORDER BY place LIMIT 1"
            ),
            {"c": comparison_id},
        )
        first_step = connection.scalar(
            text(
                "SELECT n.activity FROM variant v JOIN variant_activity n"
                " ON n.grouping_id = v.grouping_id AND n.number = v.first_activity"
                " WHERE v.grouping_id = :g GROUP BY n.activity"
                " ORDER BY sum(v.cases) DESC, n.activity LIMIT 1"
            ),
            {"g": gid},
        )
        scope = cursor_scope("variant-comparison-items/1", cid, None, None)
        both(
            "comparison_items",
            f"{base}/variants",
            {},
            encode_cursor([items // 2], scope=scope) if items > 1 else None,
        )
        selections: list[tuple[str, int | None]] = [(side, None) for side in get_args(Side)]
        if top is not None:
            selections.append(("a", top))
        for side, variant in selections:
            cases = _side_cases(gid, side, a, b, variant)
            count = connection.scalar(select(func.count()).select_from(cases.subquery()))
            cursor: str | None = None
            if count > 1:
                middle_case = connection.scalar(
                    cases.order_by(VariantCase.case_id).offset(count // 2).limit(1)
                )
                scope = cursor_scope("variant-comparison-cases/1", cid, side, variant, None)
                cursor = encode_cursor([middle_case], scope=scope)
            query: dict[str, Any] = {"side": side}
            if variant is not None:
                query["variant"] = variant
            name = f"cases.{side}" + ("" if variant is None else ".one_variant")
            both(name, f"{base}/cases", query, cursor)
        ranking = f"/api/v1/variant-groupings/{gid}/variants"
        for name, parameters, given in (
            ("filtered_ranking.period", {"from": middle}, {"period": {"from": middle}}),
            ("filtered_ranking.first_step", {"starts_with": first_step}, None),
        ):
            parsed = CaseFilter.parse(given or {"starts_with": [first_step]})
            scope = cursor_scope("variant-ranking/1", uuid.UUID(gid), _filter_key(parsed))
            variants = _filtered_variants(connection, gid, parsed)
            both(
                name,
                ranking,
                parameters,
                encode_cursor([variants // 2], scope=scope) if variants > 1 else None,
            )
    engine.dispose()
    return requests


def _filtered_statement_for(connection: Any, grouping_id: str, case_filter: Any) -> Any:
    """The service's own statement of a filtered page, for the first page."""
    from pulse.modules.variants import filters, service  # noqa: PLC0415

    found = connection.execute(filters.activity_query(uuid.UUID(grouping_id), case_filter))
    resolved = filters.resolve(case_filter, {row.activity: row.number for row in found})
    return service._filtered_statement(
        uuid.UUID(grouping_id), resolved, after=0, limit=PAGE_SIZE
    )


def _filtered_variants(connection: Any, grouping_id: str, case_filter: Any) -> int:
    statement = _filtered_statement_for(connection, grouping_id, case_filter)
    return int(connection.execute(statement).first().variants)


def _clustering_requests(database_url: str, clustering_id: str) -> dict[str, Any]:
    """Every page of a clustering at one operation: name to (path, query, cursor)."""
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    from pulse.pagination import cursor_scope, encode_cursor  # noqa: PLC0415

    lid = uuid.UUID(clustering_id)
    base = f"/api/v1/variant-clusterings/{clustering_id}"
    requests: dict[str, tuple[str, dict[str, Any], str | None]] = {}

    def both(name: str, path: str, query: dict[str, Any], cursor: str | None) -> None:
        requests[f"{name}.first"] = (path, query, None)
        if cursor is not None:
            requests[f"{name}.middle"] = (path, query, cursor)

    engine = create_engine(database_url)
    parameters = {"c": clustering_id}
    with engine.connect() as connection:
        found = connection.execute(
            text(
                "SELECT grouping_id, min_cases, max_steps, unavailable"
                " FROM variant_clustering WHERE id = :c"
            ),
            parameters,
        ).one()
        heads = connection.scalars(
            text(
                "SELECT v.position FROM variant_cluster_member m JOIN variant v"
                " ON v.grouping_id = :g AND v.number = m.representative"
                " WHERE m.clustering_id = :c AND m.max_edits = 1"
                " AND m.variant_number = m.representative ORDER BY v.position"
            ),
            {**parameters, "g": found.grouping_id},
        ).all()
        scope = cursor_scope("variant-clusters/1", lid, 1)
        both(
            "clusters",
            f"{base}/clusters",
            {"max_edits": 1},
            encode_cursor([heads[len(heads) // 2 - 1]], scope=scope) if len(heads) > 1 else None,
        )
        largest = connection.scalar(
            text(
                "SELECT representative FROM variant_cluster_member"
                " WHERE clustering_id = :c AND max_edits = 1"
                " GROUP BY representative ORDER BY count(*) DESC, representative LIMIT 1"
            ),
            parameters,
        )
        if largest is not None:
            members = connection.execute(
                text(
                    "SELECT m.distance, v.position FROM variant_cluster_member m JOIN variant v"
                    " ON v.grouping_id = :g AND v.number = m.variant_number"
                    " WHERE m.clustering_id = :c AND m.max_edits = 1 AND m.representative = :r"
                    " ORDER BY m.distance, v.position"
                ),
                {**parameters, "g": found.grouping_id, "r": largest},
            ).all()
            scope = cursor_scope("variant-cluster-members/1", lid, 1, largest)
            cursor: str | None = None
            if len(members) > 1:
                middle = members[len(members) // 2 - 1]
                cursor = encode_cursor([middle.distance, middle.position], scope=scope)
            query = {"max_edits": 1, "representative": largest}
            both("members", f"{base}/members", query, cursor)
        conditions = {
            "too_long": "step_count > :s",
            "too_rare": "step_count <= :s AND cases < :m",
            "alone": "step_count <= :s AND cases >= :m AND :u",
        }
        for reason, condition in conditions.items():
            positions = connection.scalars(
                text(
                    "SELECT position FROM variant WHERE grouping_id = :g AND "  # noqa: S608
                    f"{condition} ORDER BY position"
                ),
                {
                    "g": found.grouping_id,
                    "s": found.max_steps,
                    "m": found.min_cases,
                    "u": found.unavailable is not None,
                },
            ).all()
            scope = cursor_scope("variant-cluster-excluded/1", lid, reason)
            cursor = None
            if len(positions) > 1:
                cursor = encode_cursor([positions[len(positions) // 2 - 1]], scope=scope)
            both(f"excluded.{reason}", f"{base}/excluded", {"reason": reason}, cursor)
    engine.dispose()
    return requests


def _difference_requests(database_url: str, grouping_id: str) -> dict[str, Any]:
    """The difference of the two first variants, both of 200 steps in the logs that ask."""
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url)
    with engine.connect() as connection:
        steps = connection.scalars(
            text(
                "SELECT step_count FROM variant WHERE grouping_id = :g AND number IN (1, 2)"
            ),
            {"g": grouping_id},
        ).all()
    engine.dispose()
    if list(steps) != [BUDGET_STEPS, BUDGET_STEPS]:
        msg = f"the difference needs two variants of {BUDGET_STEPS} steps"
        raise RuntimeError(msg)
    path = f"/api/v1/variant-groupings/{grouping_id}/variants/2/difference"
    return {"difference": (path, {"from": 1}, None)}


def _t12_series(
    url: str,
    log: T12Log,
    kind: str,
    grouping_id: str,
    middle: str | None,
    count: int,
    label: str,
) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    limit = _limit_for(log.source)
    for number in range(count):
        job_id, request_ms = asyncio.run(
            _request_result(url, log.source, kind, grouping_id, middle)
        )
        load_before = _load()
        run = _child(["--run-result", url, str(job_id), str(limit or 0)])
        if run["outcome"] != "completed":
            msg = f"the attempt ended as {run['outcome']} ({run['error']})"
            raise RuntimeError(msg)
        run["cold_request_ms"] = request_ms
        run["load_average_before_after"] = [load_before, _load()]
        _say(
            f"  {label} run {number + 1}: {_end_to_end(run):.0f} ms, "
            f"{run['peak_rss_mib']} MiB, checksum {run['checksum'][:12]}"
        )
        run["storage"] = _result_sizes(url, kind)
        if kind == "comparison":
            requests = _comparison_requests(url, run["result_id"], middle or "")
        else:
            requests = _clustering_requests(url, run["result_id"])
        run["pages_ms"] = _timed_pages(url, log.source, requests)
        if number + 1 < count:
            runs.append(run)
            _forget_results(url, kind)
            continue
        if kind == "comparison":
            run["checks_alone"] = _child(["--checks", url, str(job_id)])
        runs.append(run)
    return runs


def _t12_measure(
    url: str, log: T12Log, kind: str, grouping_id: str, middle: str | None, runs: int
) -> dict[str, Any]:
    series = [_t12_series(url, log, kind, grouping_id, middle, runs, f"{kind} series 1")]
    if _unstable(series[0]):
        _say("  the slowest run took more than 1.5 times the median: repeating the series")
        _forget_results(url, kind)
        series.append(
            _t12_series(url, log, kind, grouping_id, middle, runs, f"{kind} series 2")
        )
    counting = series[-1]
    everything = [run for found in series for run in found]
    checksums = sorted({run["checksum"] for run in everything})
    worst = max(counting, key=lambda run: run["storage"]["total_bytes"])["storage"]
    summary = {
        "result": counting[-1]["result"],
        "series_count": len(series),
        "series": [{"runs": found} for found in series],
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
        "storage_total_bytes_highest": worst["total_bytes"],
        "storage_highest_run": worst,
        "pages_ms": _page_summary(counting),
    }
    if kind == "comparison":
        summary["checks_alone"] = counting[-1]["checks_alone"]
    return summary


def _t12_explains(url: str, comparison_id: str, middle: str) -> dict[str, Any]:
    """EXPLAIN (ANALYZE, BUFFERS) of the filtered ranking, with a period and with a first step,
    and of one side's cases, first and middle."""
    from sqlalchemy import create_engine, func, select, text  # noqa: PLC0415

    from pulse.modules.variants.engine.filters import CaseFilter  # noqa: PLC0415
    from pulse.modules.variants.models import VariantCase  # noqa: PLC0415

    a, b, gid = _resolved_halves(url, comparison_id)
    engine = create_engine(url)
    found: dict[str, Any] = {}

    def explain(connection: Any, statement: Any) -> dict[str, Any]:
        compiled = statement.compile(engine, compile_kwargs={"render_postcompile": True})
        rows = connection.exec_driver_sql(
            f"EXPLAIN (ANALYZE, BUFFERS) {compiled}", compiled.params
        )
        return _explained(str(compiled), [row[0] for row in rows])

    with engine.connect() as connection:
        first_step = connection.scalar(
            text(
                "SELECT n.activity FROM variant v JOIN variant_activity n"
                " ON n.grouping_id = v.grouping_id AND n.number = v.first_activity"
                " WHERE v.grouping_id = :g GROUP BY n.activity"
                " ORDER BY sum(v.cases) DESC, n.activity LIMIT 1"
            ),
            {"g": gid},
        )
        for name, given in (
            ("filtered_ranking_period", {"period": {"from": middle}}),
            ("filtered_ranking_first_step", {"starts_with": [first_step]}),
        ):
            statement = _filtered_statement_for(connection, gid, CaseFilter.parse(given))
            found[name] = explain(connection, statement)
        cases = _side_cases(gid, "a", a, b, None)
        count = connection.scalar(select(func.count()).select_from(cases.subquery()))
        middle_case = connection.scalar(
            cases.order_by(VariantCase.case_id).offset(count // 2).limit(1)
        )
        page = cases.order_by(VariantCase.case_id).limit(PAGE_SIZE + 1)
        found["side_a_cases_first"] = explain(connection, page)
        found["side_a_cases_middle"] = explain(
            connection, page.where(VariantCase.case_id > middle_case)
        )
    engine.dispose()
    return found


def _benchmark_t12(name: str, events: int, runs: int) -> dict[str, Any]:
    log = T12_LOGS[name]
    source = _source(log.source, events)
    database, url = _fresh_database()
    try:
        _say(f"t12 {name} {events}: database {database}; importing")
        dataset_id = _import(url, source["path"], log.source)
        job_id, _status, _ms = asyncio.run(_request(url, dataset_id, log.source))
        grouping = _attempt(url, job_id, log.source)
        _analyze(url)
        gid = grouping["grouping_id"]
        result: dict[str, Any] = {
            "scenario": name,
            "requested_events": events,
            "seed": source["seed"],
            "generator": source["generator"],
            "source_file": source["file"],
            "event_limit": _limit_for(log.source) or "default (1,000,000)",
            "grouping": {
                "checksum": grouping["checksum"],
                "totals": grouping["totals"],
                "stages_ms": grouping["stages_ms"],
                "peak_rss_mib": grouping["peak_rss_mib"],
            },
        }
        if log.compare:
            middle = _middle_of_halves(url, gid)
            found = _t12_measure(url, log, "comparison", gid, middle, runs)
            comparison_id = found["series"][-1]["runs"][-1]["result_id"]
            found["split_at"] = middle
            found["explain"] = _t12_explains(url, comparison_id, middle)
            result["comparison"] = found
        if log.cluster:
            result["clustering"] = _t12_measure(url, log, "clustering", gid, None, runs)
            result["clustering"]["distances_alone"] = _child(["--distances", url, gid])
        if log.difference:
            pages = [
                _timed_pages(url, log.source, _difference_requests(url, gid)) for _ in range(runs)
            ]
            result["difference_pages_ms"] = _page_summary([{"pages_ms": p} for p in pages])
        return result
    finally:
        _drop_database(database)  # only the database that this script created


def _t12_selection(args: argparse.Namespace) -> list[tuple[str, int]]:
    chosen = []
    for item in args.only or []:
        if not item.startswith("t12:"):
            continue
        _, name, *events = item.split(":")
        if name not in T12_LOGS:
            msg = f"unknown log {item}; choose a name from {sorted(T12_LOGS)}"
            raise SystemExit(msg)
        chosen.append((name, int(events[0]) if events else T12_LOGS[name].events))
    return chosen


def _append(existing: Path, merged: dict[str, Any]) -> dict[str, Any]:
    """The earlier report, untouched, with the parts of T12 beside it under ``t12``."""
    report: dict[str, Any] = json.loads(existing.read_text())
    reruns = [
        {**result, "equals_t7": result["checksums"][0].startswith(ITSM_1M_T7_CHECKSUM)}
        if (result["scenario"], result["requested_events"]) == ("itsm", 1_000_000)
        else result
        for result in merged["results"]
    ]
    report["t12"] = {
        "environment": merged["environment"],
        "other_environments": merged["other_environments"],
        "parts": merged["parts"],
        "grouping_reruns": reruns,
        "results": merged["t12_results"],
    }
    return report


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


def _later_algorithms() -> list[str]:
    from pulse.modules.variants.engine import clustering, comparison  # noqa: PLC0415

    return [
        f"{engine.ALGORITHM} {engine.ALGORITHM_VERSION}, schema {engine.SCHEMA_VERSION}"
        for engine in (comparison, clustering)
    ]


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
        "later_algorithms": _later_algorithms(),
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
    merged: dict[str, Any] = {
        "environment": environments[0],
        "other_environments": [env for env in environments[1:] if env != environments[0]],
        "parts": [path.name for path in paths],
        "results": results,
    }
    later_parts = [
        {**result, "part": path.name}
        for path, part in zip(paths, parts, strict=True)
        for result in part.get("t12_results", [])
    ]
    for index, result in enumerate(later_parts):
        result["counts"] = not any(
            other["scenario"] == result["scenario"] for other in later_parts[index + 1 :]
        )
    merged["t12_results"] = later_parts
    return merged


def _selection(args: argparse.Namespace) -> list[tuple[str, int]]:
    if args.smoke:
        return [("itsm", 10_000)]
    if not args.only:
        return DATASETS
    known = {scenario for scenario, _ in DATASETS}
    chosen = []
    for item in (item for item in args.only if not item.startswith("t12:")):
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
    parser.add_argument("--run-result", nargs=3, metavar=("DATABASE_URL", "JOB_ID", "MAX_EVENTS"))
    parser.add_argument("--checks", nargs=2, metavar=("DATABASE_URL", "JOB_ID"))
    parser.add_argument("--distances", nargs=2, metavar=("DATABASE_URL", "GROUPING_ID"))
    parser.add_argument(
        "--append",
        type=Path,
        help="with --merge: keep this earlier report and add the parts under its 't12' member",
    )
    args = parser.parse_args()
    if args.run:  # subprocess mode
        url, job_id, limit = args.run
        sys.stdout.write(json.dumps(_run_one(url, job_id, int(limit) or None)) + "\n")
        return 0
    if args.run_result:
        url, job_id, limit = args.run_result
        sys.stdout.write(json.dumps(_run_result(url, job_id, int(limit) or None)) + "\n")
        return 0
    if args.checks:
        sys.stdout.write(json.dumps(_checks_alone(*args.checks)) + "\n")
        return 0
    if args.distances:
        sys.stdout.write(json.dumps(_distances_alone(*args.distances)) + "\n")
        return 0
    if args.merge:
        merged = _merge(args.merge)
        if args.append:
            merged = _append(args.append, merged)
        report = json.dumps(merged, indent=2) + "\n"
    elif args.generate_only:
        logs = [
            {"scenario": scenario, "requested_events": size, **_source(scenario, size)}
            for scenario, size in _selection(args)
        ]
        report = json.dumps(logs, indent=2, default=str) + "\n"
    else:
        later = _t12_selection(args)
        results = [_benchmark(scenario, size, args.runs) for scenario, size in _selection(args)]
        t12_results = [_benchmark_t12(name, events, args.runs) for name, events in later]
        content: dict[str, Any] = {"environment": _environment(), "results": results}
        if t12_results:
            content["t12_results"] = t12_results
        report = json.dumps(content, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report)
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
