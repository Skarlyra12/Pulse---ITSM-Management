"""Conformance check benchmark (Phase 06, T11): five logs of the budgets document through the
production pipeline, the import of models at their limits, the size of one built state and one
long alignment. It writes the raw JSON and the report; nothing in the report is typed by hand.

For each log this script generates it (``pulse.synthetic``, noisy where the budgets say so),
imports it and its reference model into a throwaway, migrated database, then three times runs one
cold attempt of ``ConformancePipeline`` in a fresh subprocess, with ANALYZE, table and index
sizes and the first and middle page of every list after each. If the slowest run takes more than
1.5 times the median the series is repeated once; both are kept and the second counts. Each
database is dropped as soon as its log is measured. Nothing is optimised. The development
database is never read or written: every database here is created and removed by this script.

Modes:

    --trial            one small log, one long alignment, a few documents; ends PASS or FAILED
    (none)             everything
    --only NAME        one section (repeatable): log:NAME, import, state-sizes, long-alignment
    --render A.json .. write the report from earlier raw files (a later section replaces an
                       earlier one, which is kept under ``superseded``)
    --documents DIR    write the import documents and their expected outcomes; no database
    --generate-only    write the log files and print their seed and SHA-256; no database

Run it where the earlier reports were run, in the API container (see the handoff of T11):

    docker compose run --rm --no-deps ... api python /repo/scripts/benchmark_conformance.py \\
        --work /out/conformance --trial

or on the host: ``uv run --project apps/api python scripts/benchmark_conformance.py --trial``.
The administration address is PULSE_BENCH_DATABASE_URL, else it is made from PULSE_DATABASE_URL.
The pure parts (``--documents``, ``--generate-only``, ``--render``) need no database and no
installed package.
"""

import argparse
import asyncio
import csv
import hashlib
import importlib
import io
import json
import math
import os
import platform
import random
import re
import resource
import shutil
import statistics
import subprocess
import sys
import threading
import time
import types
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import asdict, astuple, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

REPOSITORY = Path(__file__).resolve().parents[1]
SOURCE_TREE = REPOSITORY / "apps" / "api" / "src"
SCRIPTS = Path(__file__).resolve().parent
for _entry in (str(SCRIPTS), str(SOURCE_TREE)):
    if _entry not in sys.path:
        sys.path.append(_entry)  # appended: an installed package wins

EVENTS = 1_000_000
RUNS = 3
STABILITY_FACTOR = 1.5
GIB = 2**30
MB = 10**6
NEEDED_GIB_FULL = 8.0
NEEDED_GIB_PER_LOG = 5.0
NEEDED_GIB_TRIAL = 2.0
STATE_SIZES = (8, 9, 10, 11)  # never 12 or more: it puts the machine at risk
STATE_SIZE_TIMEOUT_SECONDS = 120
CHILD_TIMEOUT_SECONDS = 3600
MAX_MODEL_BYTES = 262_144
STAGES = (
    "retrieval_ms",
    "model_ms",
    "forms_ms",
    "checks_ms",
    "alignments_ms",
    "verification_ms",
    "serialization_ms",
    "persistence_ms",
    "end_to_end_ms",
)
TABLES = [
    "conformance_job",
    "conformance_result",
    "conformance_activity",
    "conformance_form",
    "conformance_case",
    "conformance_deviation",
]
MAPPING = {
    "case_id": "case_id",
    "activity": "activity",
    "timestamp": "timestamp",
    "resource": "resource",
    "lifecycle": "lifecycle",
}
HEADER = "case_id,activity,timestamp,resource,lifecycle"
PARALLEL_WIDTH = 13
LONG_STEPS = 999  # a sequence of 999 activities: 1,000 blocks, 1,000 states


@dataclass(frozen=True)
class LogSpec:
    scenario: str  # the generator's scenario, or "parallel-instant" / "long-alignment"
    model: str  # a reference model's file name, or "parallel" / "long"
    events: int
    rate: float | None  # the change rate of the noisy generator; None: no change
    dates_only: bool = False


LOGS: dict[str, LogSpec] = {
    "itsm-changes": LogSpec("itsm", "itsm", EVENTS, 0.2),
    "o2c-changes": LogSpec("o2c", "o2c", EVENTS, 0.2),
    "itsm-dates": LogSpec("itsm", "itsm", EVENTS, None, dates_only=True),
    "onboarding-changes": LogSpec("onboarding", "onboarding", EVENTS, 1.0),
    "parallel-instant": LogSpec("parallel-instant", "parallel", 100_000, None),
}
LONG_LOG = LogSpec("long-alignment", "long", 2 * LONG_STEPS + 1, None)
# name: (time target in s, origin of the time, storage target in MB or None, origin of storage)
TARGETS: dict[str, tuple[float, str, float | None, str]] = {
    "itsm-changes": (6, "derived", 60, "derived"),
    "o2c-changes": (6, "derived", 60, "derived"),
    "itsm-dates": (20, "chosen", 60, "derived"),
    "onboarding-changes": (20, "chosen", 100, "chosen"),
    "parallel-instant": (60, "chosen", None, "chosen"),
}


def _say(message: str) -> None:
    sys.stderr.write(f"[{datetime.now(UTC):%H:%M:%S}] {message}\n")


# --- without the installed package ------------------------------------------------------------


def _source_packages() -> None:
    """Where ``pulse`` is not installed (only the standard library), make its packages of the
    source tree importable without running their ``__init__``, which need the dependencies."""
    try:
        importlib.import_module("pulse")
    except ImportError:
        for name in (
            "pulse",
            "pulse.modules",
            "pulse.modules.conformance",
            "pulse.modules.conformance.engine",
        ):
            package = types.ModuleType(name)
            package.__path__ = [str(SOURCE_TREE.joinpath(*name.split(".")))]
            sys.modules[name] = package


def _module(name: str) -> Any:
    _source_packages()
    return importlib.import_module(name)


def _peak_rss_mib() -> float:
    """The most memory this process has held. On Linux ``VmHWM``, which starts again with the
    program, unlike ``ru_maxrss`` (TB-24); on macOS ``ru_maxrss``, in bytes."""
    if platform.system() == "Darwin":
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20
    status = Path("/proc/self/status").read_text(encoding="ascii")
    found = re.search(r"^VmHWM:\s+(\d+) kB$", status, re.MULTILINE)
    if found is None:
        msg = "this system does not report VmHWM"
        raise RuntimeError(msg)
    return int(found.group(1)) / 1024


# --- model documents ----------------------------------------------------------------------------


def _activity(name: str) -> dict[str, Any]:
    return {"activity": name}


def _document(model: dict[str, Any], name: str = "Benchmark") -> bytes:
    content = {"format": "pulse-process-model", "version": 1, "name": name, "model": model}
    return json.dumps(content, separators=(",", ":")).encode()


def _parallel_of(width: int) -> dict[str, Any]:
    return {"parallel": [_activity(f"P{n:02d}") for n in range(width)]}


def _same_first(width: int) -> dict[str, Any]:
    """``width`` parallel branches that each begin with the same activity."""
    return {
        "parallel": [
            {"sequence": [_activity("A"), _activity(f"B{n:02d}")]} for n in range(width)
        ]
    }


def _choices(groups: int, size: int) -> dict[str, Any]:
    return {
        "parallel": [
            {"choice": [_activity(f"c{g}-{n}") for n in range(size)]} for g in range(groups)
        ]
    }


def _both_limits(last_choice: int, tail: int = 0) -> dict[str, Any]:
    """Three parallel sequences of 8, 10 and 100 choices (of 10, 10 and 2 activities), then a
    choice of ``last_choice`` activities. Built states: 9 x 11 x 101 + 1 = 10,000 (plus one per
    ``tail`` activity). Transitions: 8 x 10 x 1111 + 10 x 10 x 909 + 100 x 2 x 99 = 199,580,
    plus ``last_choice`` and ``tail``: 420 gives exactly 200,000."""
    branches = [
        {
            "sequence": [
                {"choice": [_activity(f"b{b}-{i}-{n}") for n in range(width)]}
                for i in range(length)
            ]
        }
        for b, (length, width) in enumerate(((8, 10), (10, 10), (100, 2)))
    ]
    parts: list[dict[str, Any]] = [
        {"parallel": branches},
        {"choice": [_activity(f"last-{n}") for n in range(last_choice)]},
    ]
    parts.extend(_activity(f"tail-{n}") for n in range(tail))
    return {"sequence": parts}


def _nested(kind: str, depth: int) -> dict[str, Any]:
    """``depth`` blocks inside one another, the innermost an activity."""
    block = _activity("a")
    for _ in range(depth - 1):
        block = {"choice": [block]} if kind == "choice" else {"optional": block}
    return block


def _padded(length: int) -> bytes:
    """A choice of 999 activities (1,000 blocks) with long names, of exactly ``length`` bytes."""
    empty = _document({"choice": [_activity(f"{n:04d}") for n in range(999)]})
    longer = (MAX_MODEL_BYTES - len(empty)) // 999
    body = _document(
        {"choice": [_activity(f"{n:04d}" + "n" * longer) for n in range(999)]}
    )
    return body + b" " * (length - len(body))


@dataclass(frozen=True)
class Case:
    name: str
    body: bytes
    expected: str  # "accepted", or the rule that refuses it
    exceeded: str | None = None


def _import_cases(models: Path) -> list[Case]:
    seq = [_activity(f"s{n}") for n in range(980)]
    cases = [
        Case(f"scenario model: {name}", (models / f"{name}.json").read_bytes(), "accepted")
        for name in ("itsm", "o2c", "onboarding")
    ]
    cases += [
        Case(
            "13 parallel then a sequence of 980",
            _document({"sequence": [_parallel_of(13), *seq]}),
            "accepted",
        ),
        Case("choice of 999 activities", _document(_choices(1, 999)["parallel"][0]), "accepted"),
        Case(
            "choice of 1000 activities (1001 blocks)",
            _document(_choices(1, 1000)["parallel"][0]),
            "too_many_blocks",
        ),
        Case("bytes: exactly the limit", _padded(MAX_MODEL_BYTES), "accepted"),
        Case("bytes: one over", _padded(MAX_MODEL_BYTES + 1), "too_large"),
        Case("bytes: brackets only", b"[" * MAX_MODEL_BYTES, "too_deep"),
        Case("depth 32 of optional", _document(_nested("optional", 32)), "accepted"),
        Case("depth 33 of optional", _document(_nested("optional", 33)), "too_deep"),
        Case("depth 32 of choice", _document(_nested("choice", 32)), "accepted"),
        Case("depth 33 of choice", _document(_nested("choice", 33)), "too_deep"),
        Case("activity name of 4096", _document(_activity("n" * 4096)), "accepted"),
        Case("activity name of 4097", _document(_activity("n" * 4097)), "invalid_name"),
        Case("model name of 200", _document(_activity("a"), "n" * 200), "accepted"),
        Case("model name of 201", _document(_activity("a"), "n" * 201), "invalid_name"),
        Case("both limits of rule 11, exactly", _document(_both_limits(420)), "accepted"),
        Case(
            "one transition over",
            _document(_both_limits(421)),
            "too_many_states",
            "transitions",
        ),
        Case(
            "one built state over",
            _document(_both_limits(419, tail=1)),
            "too_many_states",
            "built_states",
        ),
        Case(
            "14 parallel activities",
            _document(_parallel_of(14)),
            "too_many_states",
            "built_states",
        ),
    ]
    cases += [
        Case(f"{n} parallel activities", _document(_parallel_of(n)), "accepted")
        for n in (8, 10, 12, 13)
    ]
    cases += [
        Case(f"{n} parallel, same first activity", _document(_same_first(n)), "accepted")
        for n in (2, 4, 6, 8, 10)
    ]
    cases.append(Case("8 parallel choices of 120", _document(_choices(8, 120)), "accepted"))
    cases += [
        Case(
            f"{groups} parallel choices of {size}",
            _document(_choices(groups, size)),
            "too_many_states",
            "transitions",
        )
        for groups, size in ((10, 98), (12, 80), (13, 75))
    ]
    return cases


TRIAL_DOCUMENTS = (
    "scenario model: itsm",
    "13 parallel then a sequence of 980",
    "both limits of rule 11, exactly",
    "one transition over",
    "one built state over",
    "bytes: exactly the limit",
    "bytes: one over",
)


def _model_body(name: str, models: Path) -> bytes:
    if name == "parallel":
        return _document(_parallel_of(PARALLEL_WIDTH), "Benchmark: 13 parallel")
    if name == "long":
        return _document(
            {"sequence": [_activity(f"S{n:03d}") for n in range(LONG_STEPS)]},
            "Benchmark: long sequence",
        )
    return (models / f"{name}.json").read_bytes()


def _engine_import(body: bytes) -> dict[str, Any]:
    """Runs in a subprocess: one reading of a document by the engine, with the default limits."""
    model = _module("pulse.modules.conformance.engine.model")
    limits = model.ModelLimits(MAX_MODEL_BYTES, 1_000, 32, 10_000, 4_096)
    before = _peak_rss_mib()
    started = time.perf_counter()
    try:
        read = model.read_document(body, limits)
    except model.ModelRefused as refused:
        found: dict[str, Any] = {"outcome": refused.rule, "exceeded": refused.exceeded}
    else:
        found = {
            "outcome": "accepted",
            "exceeded": None,
            "blocks": read.blocks,
            "states": read.states,
            "built_states": read.built_states,
            "transitions": read.transitions,
        }
    found["ms"] = round((time.perf_counter() - started) * 1000, 1)
    found["rss_before_mib"] = round(before, 1)
    found["peak_rss_mib"] = round(_peak_rss_mib(), 1)
    return found


# --- logs -----------------------------------------------------------------------------------------


def _rows_of(events: list[tuple[str, str, datetime]]) -> bytes:
    lines = [HEADER]
    lines.extend(
        f"{case},{name},{at.strftime('%Y-%m-%dT%H:%M:%SZ')},," for case, name, at in events
    )
    return ("\n".join(lines) + "\n").encode()


def _parallel_instant(events: int, seed: int) -> bytes:
    """Cases whose steps all share one instant: all 13 activities, or (one case in five) all but
    one. The budgets document names no mix; this one is the script's, so that the log has
    deviating forms."""
    rng = random.Random(seed)  # noqa: S311  # test data, not cryptography
    start = datetime(2020, 1, 6, tzinfo=UTC)
    rows: list[tuple[str, str, datetime]] = []
    case = 0
    while len(rows) < events:
        names = [f"P{n:02d}" for n in range(PARALLEL_WIDTH)]
        if rng.random() < 0.2:
            del names[rng.randrange(PARALLEL_WIDTH)]
        moment = start + timedelta(minutes=case)
        rows.extend((f"PAR-{case:07d}", name, moment) for name in names)
        case += 1
    return _rows_of(rows[:events])


def _long_alignment_log() -> bytes:
    """Two cases against a sequence of 999 activities, both in reverse order. The first has 999
    steps: size 1,000 points x 1,000 states = 1,000,000, the default budget of one form. The
    second repeats a step: 1,001 x 1,000, one point over."""
    start = datetime(2020, 1, 6, tzinfo=UTC)
    names = [f"S{n:03d}" for n in reversed(range(LONG_STEPS))]
    rows = [("LONG-fits", name, start + timedelta(seconds=i)) for i, name in enumerate(names)]
    over = [*names, names[-1]]
    rows += [("LONG-over", name, start + timedelta(seconds=i)) for i, name in enumerate(over)]
    return _rows_of(rows)


def _synthetic(spec: LogSpec, events: int, seed: int) -> bytes:
    """Exactly ``events`` rows of a scenario; the last case may be cut short."""
    generator = _module("pulse.synthetic.generator")
    noise = _module("pulse.synthetic.noise")

    def log(cases: int) -> Any:
        changer = (
            None if spec.rate is None else noise.Changer(spec.scenario, seed, spec.rate, plants=())
        )
        return generator.generate(spec.scenario, cases, seed=seed, changer=changer)

    per_case = len(log(500).events) / 500
    cases = int(events / per_case * 1.02) + 5
    while True:
        data: bytes = generator.to_csv(log(cases))
        lines = data.split(b"\n")
        if len(lines) - 2 >= events:
            return b"\n".join(lines[: events + 1]) + b"\n"
        cases = int(cases * 1.05) + 1


def _cut_to_dates(data: bytes) -> bytes:
    reader = csv.reader(io.StringIO(data.decode()))
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    header = next(reader)
    writer.writerow(header)
    column = header.index("timestamp")
    for row in reader:
        row[column] = row[column][:10]
        writer.writerow(row)
    return out.getvalue().encode()


def _write_log(spec: LogSpec, events: int, path: Path) -> dict[str, Any]:
    """Runs in a subprocess, so that the parent stays small."""
    seed = events
    if spec.scenario == "parallel-instant":
        data = _parallel_instant(events, seed)
    elif spec.scenario == "long-alignment":
        data = _long_alignment_log()
    else:
        data = _synthetic(spec, events, seed)
        if spec.dates_only:
            data = _cut_to_dates(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return {
        "seed": seed,
        "rate": spec.rate,
        "planted_changes": 0,
        "events": data.count(b"\n") - 1,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


# --- subprocesses ---------------------------------------------------------------------------------


def _child(request: dict[str, Any], timeout: float = CHILD_TIMEOUT_SECONDS) -> dict[str, Any]:
    command = [sys.executable, str(Path(__file__).resolve()), "--child", json.dumps(request)]
    completed = subprocess.run(  # noqa: S603
        command, stdout=subprocess.PIPE, text=True, check=True, timeout=timeout
    )
    *logged, answer = completed.stdout.strip().splitlines()
    for line in logged:  # the product's log lines, a traceback among them
        sys.stderr.write(line + "\n")
    found: dict[str, Any] = json.loads(answer)
    return found


def _run_child(request: dict[str, Any]) -> dict[str, Any]:
    kind = request["kind"]
    if kind == "log":
        return _write_log(LogSpec(**request["spec"]), request["events"], Path(request["path"]))
    if kind == "import":
        return _engine_import(Path(request["path"]).read_bytes())
    if kind == "attempt":
        return _attempt(request)
    return _engine_alone(request)


# --- database -------------------------------------------------------------------------------------


def _admin_environment() -> None:
    """The administration address, before ``benchmark_ingestion`` reads it at import."""
    if os.environ.get("PULSE_BENCH_DATABASE_URL"):
        return
    address = os.environ.get("PULSE_DATABASE_URL")
    if address:
        parts = urllib.parse.urlsplit(address)
        os.environ["PULSE_BENCH_DATABASE_URL"] = urllib.parse.urlunsplit(
            ("postgresql+psycopg", parts.netloc, "/postgres", "", "")
        )


def _shared(name: str) -> Any:
    """A sibling benchmark script, for the parts that are the same here."""
    _admin_environment()
    return importlib.import_module(name)


def _settings(database_url: str, work: Path, **values: Any) -> Any:
    from pulse.config import Settings  # noqa: PLC0415  # app imports stay lazy

    return Settings.model_validate(
        {
            "database_url": database_url,
            "redis_url": "redis://127.0.0.1:6379/15",
            "upload_dir": work / "uploads",
            "log_level": "WARNING",
            **values,
        }
    )


def _import_log(url: str, work: Path, source: Path, dates_only: bool) -> uuid.UUID:
    from sqlalchemy import create_engine, select  # noqa: PLC0415

    from pulse.modules.ingestion.models import IngestionJob, JobStatus  # noqa: PLC0415
    from pulse.modules.ingestion.options import IngestionOptions  # noqa: PLC0415
    from pulse.modules.ingestion.pipeline import IngestionPipeline  # noqa: PLC0415
    from pulse.modules.ingestion.uploads import staged_path  # noqa: PLC0415

    settings = _settings(url, work)
    engine = create_engine(url)
    job_id = uuid.uuid4()
    staged = staged_path(settings.upload_dir, job_id)
    staged.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, staged)
    values: dict[str, Any] = {"dataset_name": "bench", "mapping": MAPPING}
    if dates_only:
        values["assume_timezone"] = "UTC"  # a date has no offset
    options = IngestionOptions.model_validate(values)
    table: Any = IngestionJob.__table__
    with engine.begin() as connection:
        connection.execute(
            table.insert().values(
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
        dataset_id = connection.scalar(select(table.c.dataset_id).where(table.c.id == job_id))
    engine.dispose()
    staged.unlink(missing_ok=True)
    if dataset_id is None:
        msg = "the import did not publish a dataset"
        raise RuntimeError(msg)
    return uuid.UUID(str(dataset_id))


class _NoQueue:
    def enqueue(self, job_id: uuid.UUID) -> None:
        pass


async def _in_session(url: str, work: Path, use: Callable[[Any, Any], Any]) -> Any:
    from pulse.database import create_engine, create_sessionmaker  # noqa: PLC0415

    settings = _settings(url, work)
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            return await use(session, settings)
    finally:
        await engine.dispose()


def _import_model(url: str, work: Path, body: bytes) -> uuid.UUID:
    from pulse.modules.conformance import service  # noqa: PLC0415

    async def use(session: Any, settings: Any) -> uuid.UUID:
        detail, _created = await service.import_model(session, settings, body)
        return detail.model.id

    found: uuid.UUID = asyncio.run(_in_session(url, work, use))
    return found


def _request_check(
    url: str, work: Path, dataset_id: uuid.UUID, model_id: uuid.UUID
) -> tuple[uuid.UUID, float]:
    from pulse.modules.conformance import service  # noqa: PLC0415

    async def use(session: Any, settings: Any) -> tuple[uuid.UUID, float]:
        started = time.perf_counter()
        job, _created = await service.request_check(
            session, settings, _NoQueue(), dataset_id, model_id
        )
        return job.id, round((time.perf_counter() - started) * 1000, 1)

    found: tuple[uuid.UUID, float] = asyncio.run(_in_session(url, work, use))
    return found


def _sql(url: str, statement: str, autocommit: bool = False, **values: Any) -> list[Any]:
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(url, isolation_level="AUTOCOMMIT" if autocommit else "READ COMMITTED")
    with engine.begin() as connection:
        result = connection.execute(text(statement), values)
        rows = list(result.all()) if result.returns_rows else []
    engine.dispose()
    return rows


# --- one attempt, and the engine alone, in subprocesses -------------------------------------------


def _timed(
    module: Any, name: str, record: dict[str, Any], key: Callable[..., str] | None = None
) -> None:
    """Measure a function from outside: its time, and the process's peak before and after it.
    The peak only grows, so a stage that does not raise it stayed below what was held before."""
    original = getattr(module, name)

    def measured(*arguments: Any, **keywords: Any) -> Any:
        before = _peak_rss_mib()
        started = time.perf_counter()
        found = original(*arguments, **keywords)
        record[key(*arguments) if key else name] = {
            "ms": round((time.perf_counter() - started) * 1000, 1),
            "peak_before_mib": round(before, 1),
            "peak_after_mib": round(_peak_rss_mib(), 1),
        }
        return found

    setattr(module, name, measured)


def _attempt(request: dict[str, Any]) -> dict[str, Any]:
    """Runs in a subprocess: one attempt of the production pipeline, measured."""
    from sqlalchemy import create_engine  # noqa: PLC0415

    from pulse.modules.conformance import pipeline  # noqa: PLC0415
    from pulse.modules.conformance.engine import alignment, result  # noqa: PLC0415
    from pulse.modules.conformance.models import ConformanceJob  # noqa: PLC0415

    url, work = request["url"], Path(request["work"])
    job_id = uuid.UUID(request["job_id"])
    values = {"conformance_lease_seconds": request.get("lease_seconds", 600)}
    functions: dict[str, Any] = {}
    for name in ("read_canonical", "forms", "check_forms", "align_forms", "assemble", "violations"):
        _timed(pipeline, name, functions)
    _timed(pipeline, "_copy_frame", functions, lambda _c, table, _f: f"copy {table}")
    _timed(result, "_deviation_rows", functions)
    if request.get("renew_always"):
        pipeline._RENEWAL_SECONDS = 0  # every progress report renews
    engine = create_engine(url)
    runner = pipeline.ConformancePipeline(engine, _settings(url, work, **values))
    renewals = [0]
    beat = runner._heartbeat

    def counted(job: Any) -> None:
        beat(job)
        renewals[0] += 1

    runner._heartbeat = counted  # type: ignore[method-assign]
    longest = {"ms": 0.0, "renewals_inside": 0}
    align = alignment.Aligner.align

    def aligned(self: Any, form: Any) -> Any:
        before, started = renewals[0], time.perf_counter()
        found = align(self, form)
        spent = (time.perf_counter() - started) * 1000
        if spent > longest["ms"]:
            longest.update(ms=round(spent, 1), renewals_inside=renewals[0] - before)
        return found

    alignment.Aligner.align = aligned  # type: ignore[method-assign]
    before = _peak_rss_mib()
    started = time.perf_counter()
    outcome = runner.run(job_id)
    elapsed = time.perf_counter() - started
    peak = _peak_rss_mib()
    table: Any = ConformanceJob.__table__
    with engine.connect() as connection:
        job = connection.execute(table.select().where(table.c.id == job_id)).one()
    engine.dispose()
    return {
        "outcome": outcome.value,
        "error": job.error_code,
        "stages_ms": job.timings,
        "functions": functions,
        "longest_alignment": longest,
        "lease_renewals": renewals[0],
        "attempt_ms": round(elapsed * 1000),
        "peak_rss_mib": round(peak, 1),
        "rss_before_mib": round(before, 1),
    }


def _engine_alone(request: dict[str, Any]) -> dict[str, Any]:
    """Runs in a subprocess: the engine's stages on what an attempt reads, with every alignment
    timed and its nodes counted. Not the attempt that is held against the targets."""
    from sqlalchemy import create_engine, select  # noqa: PLC0415

    from pulse.modules.conformance import engine as core  # noqa: PLC0415
    from pulse.modules.conformance.engine import alignment  # noqa: PLC0415
    from pulse.modules.conformance.engine.forms import forms  # noqa: PLC0415
    from pulse.modules.conformance.identity import budgets_of_settings  # noqa: PLC0415
    from pulse.modules.conformance.models import ReferenceModel  # noqa: PLC0415
    from pulse.modules.event_logs.service import read_trace_events  # noqa: PLC0415

    url = request["url"]
    database = create_engine(url)
    snapshot = database.connect().execution_options(isolation_level="REPEATABLE READ")
    with snapshot as reader, reader.begin():
        stored = reader.execute(
            select(ReferenceModel.name, ReferenceModel.document).where(
                ReferenceModel.id == uuid.UUID(request["model_id"])
            )
        ).one()
        events = read_trace_events(reader, uuid.UUID(request["dataset_id"]))
    database.dispose()
    model = core.read_canonical(stored.document.encode(), stored.name)
    found = forms(events, model.machine().activities)
    del events
    budgets = budgets_of_settings(_settings(url, Path(request["work"])))
    checks = core.check_forms(found, model, budgets, lambda: None)
    measured: list[tuple[float, int, int, int, int]] = []  # ms, size, reached, visits, cost
    reached = [0]
    first, align = alignment.Aligner._first, alignment.Aligner.align

    def walked(self: Any, in_form: Any, distance: Any) -> Any:
        reached[0] = len(distance) - distance.count(-1)  # nodes that got a distance
        return first(self, in_form, distance)

    def timed(self: Any, form: Any) -> Any:
        visits, started = self._visited, time.perf_counter()
        aligned = align(self, form)
        spent = (time.perf_counter() - started) * 1000
        size = model.states * alignment.points(form)
        measured.append((spent, size, reached[0], self._visited - visits, aligned.cost))
        return aligned

    alignment.Aligner._first = walked  # type: ignore[method-assign]
    alignment.Aligner.align = timed  # type: ignore[method-assign]
    alignments = core.align_forms(found, checks, model, budgets, lambda: None)
    pairs = checks.outcomes.get_column("pairs").drop_nulls()

    def one(row: tuple[float, int, int, int, int]) -> dict[str, Any]:
        names = ("ms", "size", "nodes_reached", "node_visits", "cost")
        return {**dict(zip(names, row, strict=True)), "ms": round(row[0], 1)}

    ratios = [row[2] / row[1] for row in measured]
    return {
        "forms": found.forms.height,
        "order_dependent_forms": int(found.forms.get_column("order_dependent").sum()),
        "pairs_used": checks.pairs_used,
        "largest_pairs_of_a_form": int(pairs.max()) if len(pairs) else 0,
        "alignments": len(measured),
        "alignment_size_used": alignments.size_used,
        "largest_size_aligned": max((row[1] for row in measured), default=0),
        "most_expensive": one(max(measured)) if measured else None,
        "most_nodes": one(max(measured, key=lambda row: row[2])) if measured else None,
        "nodes_over_size": (
            {"median": round(statistics.median(ratios), 3), "max": round(max(ratios), 3)}
            if ratios
            else None
        ),
        "alignments_ms_total": round(sum(row[0] for row in measured), 1),
    }


# --- pages and plans ------------------------------------------------------------------------------

type Requests = dict[str, tuple[str, dict[str, Any], str | None]]

CASE_LISTS: tuple[tuple[str, dict[str, Any]], ...] = (
    ("cases", {}),
    ("cases.conforming", {"verdict": "conforming"}),
    ("cases.deviating", {"verdict": "deviating"}),
    ("cases.undetermined", {"verdict": "undetermined"}),
    ("cases.without_steps", {"verdict": "without_steps"}),
    ("cases.reason_order", {"reason": "order"}),
    ("cases.reason_limit", {"reason": "limit"}),
    ("cases.limit_scope_form", {"limit_scope": "form"}),
    ("cases.limit_scope_result", {"limit_scope": "result"}),
    ("cases.may_be_incomplete", {"may_be_incomplete": True}),
    ("cases.not_listed_form", {"not_listed": "form"}),
    ("cases.not_listed_result", {"not_listed": "result"}),
    ("cases.with_other_events", {"with_other_events": True}),
)
FORM_LISTS: tuple[tuple[str, dict[str, Any]], ...] = (
    ("forms", {}),
    ("forms.conforming", {"verdict": "conforming"}),
    ("forms.deviating", {"verdict": "deviating"}),
    ("forms.undetermined", {"verdict": "undetermined"}),
    ("forms.reason_order", {"reason": "order"}),
    ("forms.reason_limit", {"reason": "limit"}),
    ("forms.limit_scope_form", {"limit_scope": "form"}),
    ("forms.limit_scope_result", {"limit_scope": "result"}),
    ("forms.may_be_incomplete", {"may_be_incomplete": True}),
    ("forms.not_listed_form", {"not_listed": "form"}),
    ("forms.not_listed_result", {"not_listed": "result"}),
    ("forms.order_dependent", {"order_dependent": True}),
)


class _Lists:
    """Every list of one stored result: its first page and, when it has two rows, the page from
    the middle, with the cursor that the API itself would have issued there."""

    def __init__(self, connection: Any, result_id: uuid.UUID) -> None:
        self.connection = connection
        self.result_id = result_id
        self.base = f"/api/v1/conformance-results/{result_id}"
        self.requests: Requests = {}

    def add(
        self,
        name: str,
        path: str,
        query: dict[str, Any],
        kind: str,
        parts: tuple[Any, ...],
        keys: Any,
        width: int = 1,
    ) -> None:
        """``keys`` selects the list's cursor columns, in the list's order."""
        from sqlalchemy import func, select  # noqa: PLC0415

        from pulse.pagination import cursor_scope, encode_cursor  # noqa: PLC0415

        self.requests[f"{name}.first"] = (f"{self.base}{path}", query, None)
        count = self.connection.scalar(select(func.count()).select_from(keys.subquery())) or 0
        if count < 2:
            return
        row = self.connection.execute(keys.offset(count // 2 - 1).limit(1)).one()
        scope = cursor_scope(kind, self.result_id, *parts)
        cursor = encode_cursor(list(row[:width]), scope=scope)
        self.requests[f"{name}.middle"] = (f"{self.base}{path}", query, cursor)


def _case_statement(connection: Any, result_id: uuid.UUID, selection: dict[str, Any]) -> Any:
    """The service's own statement of the cases that a selection keeps. As the service does, the
    number of an activity is read first and bound."""
    from sqlalchemy import exists, select  # noqa: PLC0415

    from pulse.modules.conformance import service  # noqa: PLC0415
    from pulse.modules.conformance.models import (  # noqa: PLC0415
        ConformanceActivity,
        ConformanceCase,
        ConformanceDeviation,
    )

    plain = {k: v for k, v in selection.items() if k not in ("activity", "kind")}
    query = service._cases_query(result_id, service.CaseSelection(**plain))
    if "activity" in selection:
        number = connection.scalar(
            select(ConformanceActivity.number).where(
                ConformanceActivity.result_id == result_id,
                ConformanceActivity.activity == selection["activity"],
            )
        )
        query = query.where(
            exists().where(
                ConformanceDeviation.result_id == result_id,
                ConformanceDeviation.activity_number == number,
                ConformanceDeviation.kind == selection["kind"],
                ConformanceDeviation.case_id == ConformanceCase.case_id,
            )
        )
    return query.order_by(ConformanceCase.case_id)


def _form_statement(
    result_id: uuid.UUID, selection: dict[str, Any], columns: tuple[Any, ...] = ()
) -> Any:
    """The forms that a selection keeps, in the list's order: their cursor columns, or
    ``columns``, the service's own."""
    from sqlalchemy import select  # noqa: PLC0415

    from pulse.modules.conformance.models import ConformanceForm  # noqa: PLC0415

    query: Any = select(*(columns or (ConformanceForm.cases, ConformanceForm.number)))
    query = query.where(ConformanceForm.result_id == result_id)
    for name, wanted in selection.items():
        query = query.where(getattr(ConformanceForm, name) == wanted)
    return query.order_by(ConformanceForm.cases.desc(), ConformanceForm.number)


def _deviating_activity(url: str, result_id: uuid.UUID, kind: str) -> str | None:
    column = "extra_cases" if kind == "extra" else "missing_cases"
    rows = _sql(
        url,
        f"SELECT activity FROM conformance_activity WHERE result_id = :r AND {column} > 0"  # noqa: S608  # one of two column names
        f" ORDER BY {column} DESC, number LIMIT 1",
        r=result_id,
    )
    return str(rows[0][0]) if rows else None


def _narrowed_lists(url: str, result_id: uuid.UUID) -> list[tuple[str, dict[str, Any]]]:
    lists = list(CASE_LISTS)
    for kind in ("extra", "missing"):
        activity = _deviating_activity(url, result_id, kind)
        if activity is not None:
            lists.append((f"cases.activity_{kind}", {"activity": activity, "kind": kind}))
    one = _sql(
        url,
        "SELECT case_id, form_number FROM conformance_case WHERE result_id = :r"
        " AND form_number IS NOT NULL ORDER BY case_id LIMIT 1",
        r=result_id,
    )
    if one:
        lists.append(("cases.by_id", {"case_id": one[0][0]}))
        lists.append(("cases.one_form", {"form": 1}))
    return lists


def _page_requests(url: str, result_id: uuid.UUID) -> Requests:
    from sqlalchemy import create_engine, select  # noqa: PLC0415

    from pulse.modules.conformance.api import CaseParameters, FormParameters  # noqa: PLC0415
    from pulse.modules.conformance.models import (  # noqa: PLC0415
        ConformanceActivity,
        ConformanceDeviation,
    )

    narrowed = _narrowed_lists(url, result_id)
    engine = create_engine(url)
    with engine.connect() as connection:
        lists = _Lists(connection, result_id)
        activities = (
            select(ConformanceActivity.number)
            .where(ConformanceActivity.result_id == result_id)
            .order_by(ConformanceActivity.number)
        )
        lists.add(
            "activities",
            "/activities",
            {},
            "conformance-activities/1",
            (None, None, None),
            activities,
        )
        for name, selection in FORM_LISTS:
            lists.add(
                name,
                "/forms",
                selection,
                "conformance-forms/1",
                astuple(FormParameters(**selection)),
                _form_statement(result_id, selection),
                width=2,
            )
        for name, selection in narrowed:
            lists.add(
                name,
                "/cases",
                selection,
                "conformance-cases/1",
                astuple(CaseParameters(**selection)),
                _case_statement(connection, result_id, selection),
            )
        _form_pages(lists, url, result_id)
        busiest = _sql(
            url,
            "SELECT case_id FROM conformance_deviation WHERE result_id = :r"
            " GROUP BY case_id ORDER BY count(*) DESC, case_id LIMIT 1",
            r=result_id,
        )
        if busiest:
            case_id = busiest[0][0]
            places = (
                select(ConformanceDeviation.place)
                .where(
                    ConformanceDeviation.result_id == result_id,
                    ConformanceDeviation.case_id == case_id,
                )
                .order_by(ConformanceDeviation.place)
            )
            lists.add(
                "deviations",
                "/deviations",
                {"case_id": case_id},
                "conformance-deviations/1",
                (case_id,),
                places,
            )
    engine.dispose()
    return lists.requests


def _form_pages(lists: _Lists, url: str, result_id: uuid.UUID) -> None:
    """One form, its steps and its alignment: of the longest form and the longest alignment."""
    from sqlalchemy import func, select  # noqa: PLC0415

    longest = _sql(
        url,
        "SELECT number, step_count FROM conformance_form WHERE result_id = :r"
        " ORDER BY step_count DESC, number LIMIT 1",
        r=result_id,
    )
    if longest:
        number, steps = longest[0]
        lists.requests["form.first"] = (f"{lists.base}/forms/{number}", {}, None)
        places = func.generate_series(1, steps).table_valued("place")
        lists.add(
            "form_steps",
            f"/forms/{number}/steps",
            {},
            "conformance-form-steps/1",
            (number,),
            select(places.c.place).order_by(places.c.place),
        )
    aligned = _sql(
        url,
        "SELECT number, cardinality(move_kinds) FROM conformance_form WHERE result_id = :r"
        " AND move_kinds IS NOT NULL ORDER BY 2 DESC, number LIMIT 1",
        r=result_id,
    )
    if aligned:
        number, moves = aligned[0]
        places = func.generate_series(1, moves).table_valued("place")
        lists.add(
            "alignment",
            f"/forms/{number}/alignment",
            {},
            "conformance-alignment/1",
            (number,),
            select(places.c.place).order_by(places.c.place),
        )


def _explains(url: str, result_id: uuid.UUID) -> dict[str, Any]:
    """EXPLAIN (ANALYZE, BUFFERS) of the first page's statement of the lists that the spec and
    the task name."""
    from sqlalchemy import create_engine  # noqa: PLC0415

    from pulse.modules.conformance import service  # noqa: PLC0415

    variants = _shared("benchmark_variants")
    wanted = {
        "cases.deviating",
        "cases.activity_missing",
        "cases.activity_extra",
        "cases.by_id",
        "cases.with_other_events",
        "cases.reason_order",
        "cases.reason_limit",
        "cases.limit_scope_form",
        "cases.limit_scope_result",
        "cases.may_be_incomplete",
        "cases.not_listed_form",
        "cases.not_listed_result",
    }
    narrowed = _narrowed_lists(url, result_id)
    engine = create_engine(url)
    found: dict[str, Any] = {}
    with engine.connect() as connection:
        statements = {
            name: _case_statement(connection, result_id, selection).limit(101)
            for name, selection in narrowed
            if name in wanted
        }
        for name, selection in FORM_LISTS:
            if name == "forms" or name.removeprefix("forms.").startswith(
                ("reason", "limit_scope", "may_be_incomplete", "not_listed")
            ):
                statements[name] = _form_statement(
                    result_id, selection, service._FORM_COLUMNS
                ).limit(101)
        for name, statement in statements.items():
            compiled = statement.compile(engine, compile_kwargs={"render_postcompile": True})
            rows = connection.exec_driver_sql(
                f"EXPLAIN (ANALYZE, BUFFERS) {compiled}", compiled.params
            )
            found[name] = variants._explained(str(compiled), [row[0] for row in rows])
    engine.dispose()
    return found


def _time_pages(url: str, requests: Requests) -> dict[str, Any]:
    """Each request five times through a server of its own. A page that does not answer 200,
    one stopped by the statement timeout among them, is recorded with its status and the time it
    took, and the run goes on."""
    variants = _shared("benchmark_variants")
    pages: dict[str, Any] = {}
    server = variants._Server(url, "itsm")
    try:
        for name, (path, params, cursor) in requests.items():
            query = {**params, "limit": variants.PAGE_SIZE}
            if cursor is not None:
                query["cursor"] = cursor
            answers = [_http(server.url(path, query)) for _ in range(variants.PAGE_REQUESTS)]
            status, content, _spent = answers[-1]
            latencies = [spent for _status, _content, spent in answers]
            pages[name] = {
                "median": round(statistics.median(latencies), 1),
                "samples_ms": [round(value, 1) for value in latencies],
                "status": max(answer[0] for answer in answers),
                "items": len(json.loads(content).get("items", [])) if status == 200 else None,
                "bytes": len(content),
            }
    finally:
        server.stop()
    return pages


# --- one log --------------------------------------------------------------------------------------


def _summary(values: list[float]) -> dict[str, float]:
    return {"median": statistics.median(values), "min": min(values), "max": max(values)}


def _end_to_end(run: dict[str, Any]) -> float:
    return float(run["stages_ms"]["end_to_end_ms"])


def _result_row(url: str) -> dict[str, Any]:
    rows = _sql(url, "SELECT * FROM conformance_result")
    if len(rows) != 1:
        msg = f"expected one stored result, found {len(rows)}"
        raise RuntimeError(msg)
    row = rows[0]._asdict()
    skipped = {"id", "dataset_id", "model_id", "created_at", "config", "library_versions"}
    return {k: v for k, v in row.items() if k not in skipped} | {
        "config": row["config"],
        "result_id": str(row["id"]),
    }


def _one_run(
    url: str, work: Path, dataset_id: uuid.UUID, model_id: uuid.UUID, pages: bool
) -> dict[str, Any]:
    variants = _shared("benchmark_variants")
    job_id, request_ms = _request_check(url, work, dataset_id, model_id)
    load_before = variants._load()
    run = _child({"kind": "attempt", "url": url, "work": str(work), "job_id": str(job_id)})
    if run["outcome"] != "completed":
        msg = f"the attempt ended as {run['outcome']} ({run['error']})"
        raise RuntimeError(msg)
    run["cold_request_ms"] = request_ms
    run["load_average_before_after"] = [load_before, variants._load()]
    run["result"] = _result_row(url)
    _sql(url, f"ANALYZE {', '.join(TABLES)}", autocommit=True)
    run["storage"] = variants._sizes(
        url, tables=TABLES, counted=TABLES[2:], stored=TABLES[1:]
    )
    if pages:
        requests = _page_requests(url, uuid.UUID(run["result"]["result_id"]))
        run["pages_ms"] = _time_pages(url, requests)
    return run


def _series(
    url: str, work: Path, ids: tuple[uuid.UUID, uuid.UUID], count: int, label: str
) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for number in range(count):
        if runs:
            _sql(url, "TRUNCATE conformance_job, conformance_result CASCADE")
        run = _one_run(url, work, ids[0], ids[1], pages=True)
        _say(
            f"  {label} run {number + 1}: {_end_to_end(run):.0f} ms, {run['peak_rss_mib']} MiB,"
            f" checksum {run['result']['checksum'][:12]}"
        )
        runs.append(run)
    return runs


def _unstable(runs: list[dict[str, Any]]) -> bool:
    times = [_end_to_end(run) for run in runs]
    return max(times) > STABILITY_FACTOR * statistics.median(times)


def _log_result(series: list[list[dict[str, Any]]]) -> dict[str, Any]:
    counting = series[-1]
    everything = [run for runs in series for run in runs]
    checksums = sorted({run["result"]["checksum"] for run in everything})
    shares = {
        stage: round(
            statistics.median(100 * r["stages_ms"][stage] / _end_to_end(r) for r in counting), 1
        )
        for stage in STAGES[:-1]
    }
    pages = {
        name: {
            **_summary([run["pages_ms"][name]["median"] for run in counting]),
            "by_run": [run["pages_ms"][name]["median"] for run in counting],
            "items": counting[-1]["pages_ms"][name]["items"],
            "bytes": counting[-1]["pages_ms"][name]["bytes"],
            "status": max(run["pages_ms"][name]["status"] for run in counting),
        }
        for name in counting[0]["pages_ms"]
    }
    return {
        "series_count": len(series),
        "series": [{"runs": runs} for runs in series],
        "checksums": checksums,
        "checksums_equal": len(checksums) == 1,
        "stages_ms": {
            stage: _summary([run["stages_ms"][stage] for run in counting]) for stage in STAGES
        },
        "stage_share_percent": shares,
        "peak_rss_mib": _summary([run["peak_rss_mib"] for run in counting]),
        "peak_rss_mib_highest": max(run["peak_rss_mib"] for run in everything),
        "stored_bytes_highest": max(run["storage"]["grouping_total_bytes"] for run in counting),
        "storage": counting[-1]["storage"],
        "result": counting[-1]["result"],
        "pages_ms": pages,
    }


def _free_gib(work: Path) -> float:
    """The smaller of the free space at the work folder and at ``/``. In a container, ``/`` is on
    the disk of the Docker machine, where PostgreSQL's volume is too."""
    work.mkdir(parents=True, exist_ok=True)
    return min(shutil.disk_usage(work).free, shutil.disk_usage("/").free) / GIB


def _require_space(work: Path, needed: float) -> None:
    free = _free_gib(work)
    if free < needed:
        msg = f"{free:.1f} GiB free; this needs {needed} GiB. Nothing was started for it"
        raise RuntimeError(msg)


def _measure_log(
    name: str, spec: LogSpec, events: int, work: Path, models: Path, runs: int
) -> dict[str, Any]:
    ingestion = _shared("benchmark_ingestion")
    source = work / f"log-{name}-{events}.csv"
    _say(f"{name}: generating {events} events")
    log = _child({"kind": "log", "spec": asdict(spec), "events": events, "path": str(source)})
    database, url = ingestion._fresh_database()
    try:
        _say(f"{name}: database {database}; importing")
        dataset_id = _import_log(url, work, source, spec.dates_only)
        model_id = _import_model(url, work, _model_body(spec.model, models))
        ids = (dataset_id, model_id)
        series = [_series(url, work, ids, runs, "series 1")]
        if _unstable(series[0]):
            _say("  the slowest run took more than 1.5 times the median: repeating the series")
            _sql(url, "TRUNCATE conformance_job, conformance_result CASCADE")
            series.append(_series(url, work, ids, runs, "series 2"))
        found = _log_result(series)
        found["log"] = log
        found["explain"] = _explains(url, uuid.UUID(found["result"]["result_id"]))
        found["engine_alone"] = _child(
            {
                "kind": "engine",
                "url": url,
                "work": str(work),
                "dataset_id": str(dataset_id),
                "model_id": str(model_id),
            }
        )
        return found
    finally:
        ingestion._drop_database(database)  # only the database that this script created
        source.unlink(missing_ok=True)


# --- one long alignment ---------------------------------------------------------------------------


def _measure_long(work: Path, models: Path) -> dict[str, Any]:
    ingestion = _shared("benchmark_ingestion")
    source = work / "log-long-alignment.csv"
    log = _child(
        {
            "kind": "log",
            "spec": asdict(LONG_LOG),
            "events": LONG_LOG.events,
            "path": str(source),
        }
    )
    database, url = ingestion._fresh_database()
    try:
        _say(f"long alignment: database {database}")
        dataset_id = _import_log(url, work, source, dates_only=False)
        model_id = _import_model(url, work, _model_body("long", models))
        as_built = _one_run(url, work, dataset_id, model_id, pages=False)
        forms = _sql(
            url,
            "SELECT step_count, cost, not_listed FROM conformance_form ORDER BY step_count",
        )
        _sql(url, "TRUNCATE conformance_job, conformance_result CASCADE")
        job_id, _ms = _request_check(url, work, dataset_id, model_id)
        renewing = _child(
            {
                "kind": "attempt",
                "url": url,
                "work": str(work),
                "job_id": str(job_id),
                "lease_seconds": 5,
                "renew_always": True,
            }
        )
        alone = _child(
            {
                "kind": "engine",
                "url": url,
                "work": str(work),
                "dataset_id": str(dataset_id),
                "model_id": str(model_id),
            }
        )
        return {
            "log": log,
            "forms": [list(row) for row in forms],
            "as_built": as_built,
            "renewing_at_every_report": renewing,
            "engine_alone": alone,
        }
    finally:
        ingestion._drop_database(database)
        source.unlink(missing_ok=True)


# --- the import of models -------------------------------------------------------------------------


def _http(url: str, method: str = "GET", body: bytes | None = None) -> tuple[int, bytes, float]:
    request = urllib.request.Request(url, data=body, method=method)  # noqa: S310  # local server
    if body is not None:
        request.add_header("Content-Type", "application/json")
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=300) as response:  # noqa: S310
            status, content = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, content = error.code, error.read()
    return status, content, (time.perf_counter() - started) * 1000


def _import_through_api(server: Any, body: bytes) -> dict[str, Any]:
    """One import, with a list of models asked for again and again while it runs."""
    answer: list[tuple[int, bytes, float]] = []
    thread = threading.Thread(
        target=lambda: answer.append(_http(server.url("/api/v1/reference-models"), "POST", body))
    )
    during: list[float] = []
    other = server.url("/api/v1/reference-models", {"limit": 1})
    thread.start()
    while thread.is_alive():
        status, _content, spent = _http(other)
        if status != 200:
            msg = f"the other request answered {status}"
            raise RuntimeError(msg)
        during.append(spent)
    thread.join()
    if not answer:
        msg = "the import did not answer"
        raise RuntimeError(msg)
    status, content, spent = answer[0]
    found = json.loads(content)
    if status == 201:  # make the next run cold: the same content would be answered as stored
        _http(server.url(f"/api/v1/reference-models/{found['id']}"), "DELETE")
    return {
        "status": status,
        "rule": found.get("rule") or found.get("code"),
        "ms": round(spent, 1),
        "other_requests": len(during),
        "other_max_ms": round(max(during), 1) if during else None,
        "other_median_ms": round(statistics.median(during), 1) if during else None,
    }


def _measure_import(work: Path, models: Path, only: tuple[str, ...] | None, runs: int) -> Any:
    ingestion = _shared("benchmark_ingestion")
    variants = _shared("benchmark_variants")
    cases = [c for c in _import_cases(models) if only is None or c.name in only]
    database, url = ingestion._fresh_database()
    path = work / "document.json"
    try:
        server = variants._Server(url, "itsm")
        try:
            other = server.url("/api/v1/reference-models", {"limit": 1})
            idle = [_http(other)[2] for _ in range(20)]
            documents = []
            for case in cases:
                _say(f"import: {case.name}")
                path.write_bytes(case.body)
                engine = [_child({"kind": "import", "path": str(path)}) for _ in range(runs)]
                api = [_import_through_api(server, case.body) for _ in range(runs)]
                documents.append(
                    {
                        "name": case.name,
                        "bytes": len(case.body),
                        "expected": case.expected,
                        "expected_exceeded": case.exceeded,
                        "engine": engine,
                        "api": api,
                    }
                )
        finally:
            server.stop()
    finally:
        ingestion._drop_database(database)
        path.unlink(missing_ok=True)
    return {"other_request_idle_ms": _summary(idle), "documents": documents}


def _measure_state_sizes(work: Path, sizes: tuple[int, ...], runs: int) -> Any:
    path = work / "document.json"
    found = []
    for width in sizes:
        path.write_bytes(_document(_same_first(width)))
        measured: list[dict[str, Any]] = []
        for _ in range(runs):
            _say(f"state sizes: n = {width}")
            try:
                measured.append(
                    _child(
                        {"kind": "import", "path": str(path)}, timeout=STATE_SIZE_TIMEOUT_SECONDS
                    )
                )
            except subprocess.TimeoutExpired:
                measured.append({"outcome": f"no answer in {STATE_SIZE_TIMEOUT_SECONDS} s"})
                break
        found.append({"n": width, "runs": measured})
    path.unlink(missing_ok=True)
    return found


# --- checks of what was measured ------------------------------------------------------------------


def _problems(sections: dict[str, Any]) -> list[str]:
    """What is not as it has to be for a measurement to mean anything."""
    problems = [f"{key}: {value['error']}" for key, value in sections.items() if _failed(value)]
    for key, value in sections.items():
        if _failed(value):
            continue
        if key.startswith("log:") and not value["checksums_equal"]:
            problems.append(f"{key}: the checksums differ between runs")
        if key.startswith("log:"):
            problems += [
                f"{key}: the page {name} answered {page['status']}"
                for name, page in value["pages_ms"].items()
                if page["status"] != 200
            ]
        if key == "import":
            problems += _import_problems(value)
        if key == "long-alignment":
            forms = value["forms"]
            if len(forms) != 2 or forms[0][1] is None or forms[1][2] != "form":
                problems.append(
                    f"{key}: the form that just fits should be aligned and the other not: {forms}"
                )
    return problems


def _failed(value: Any) -> bool:
    return isinstance(value, dict) and "error" in value


def _import_problems(found: dict[str, Any]) -> list[str]:
    problems = []
    for document in found["documents"]:
        engine = document["engine"][0]
        got = (engine["outcome"], engine["exceeded"])
        wanted = (document["expected"], document["expected_exceeded"])
        if got != wanted:
            problems.append(f"import {document['name']}: expected {wanted}, got {got}")
        statuses = {run["status"] for run in document["api"]}
        allowed = {201} if document["expected"] == "accepted" else {413, 422}
        if not statuses <= allowed:
            problems.append(f"import {document['name']}: the API answered {sorted(statuses)}")
    return problems


# --- the report -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Target:
    measure: str
    what: str
    target: str
    measured: str
    status: str
    proposed: str = ""


def _judge(
    measure: str, what: str, value: float, limit: float, unit: str, origin: str, kind: str
) -> Target:
    """The rules of the plan, section 9. ``kind`` is "time", "memory" or "storage"."""
    status, proposed = "met", ""
    if value > limit:
        if kind == "memory":
            status = "material"
        elif origin == "chosen" or (kind == "time" and value <= 1.1 * limit):
            status = "recorded"
        elif kind == "time":
            status = "material"
        else:
            status = "recorded (no rule of section 9 names it: for the owner)"
        if status != "material":
            proposed = f"{math.ceil(value * 1.25 * 10) / 10:g} {unit} (measured plus a quarter)"
    return Target(
        measure, what, f"≤ {limit:g} {unit} ({origin})", f"{value:g} {unit}", status, proposed
    )


def _log_targets(name: str, found: dict[str, Any]) -> list[Target]:
    seconds, origin, stored, stored_origin = TARGETS[name]
    memory_origin = "chosen" if name == "parallel-instant" else "derived"
    end = found["stages_ms"]["end_to_end_ms"]["median"] / 1000
    peak = found["peak_rss_mib_highest"] / 1024
    firsts = {k: v["median"] for k, v in found["pages_ms"].items() if k.endswith(".first")}
    slowest = max(firsts, key=lambda k: firsts[k])
    targets = [
        _judge("Check, end to end", name, round(end, 2), seconds, "s", origin, "time"),
        _judge("Peak memory", name, round(peak, 3), 1.0, "GiB", memory_origin, "memory"),
        _judge(
            f"First page of each list, slowest: {slowest}",
            name,
            firsts[slowest],
            100,
            "ms",
            memory_origin,
            "time",
        ),
    ]
    if stored is not None:
        size = round(found["stored_bytes_highest"] / MB, 1)
        targets.append(
            _judge("Stored result", name, size, stored, "MB", stored_origin, "storage")
        )
    result = found["result"]
    undetermined = result["undetermined_limit_form"] + result["undetermined_limit_result"]
    if name == "parallel-instant":
        counted = (
            "undetermined_limit_form",
            "undetermined_limit_result",
            "forms_not_listed_form",
            "forms_not_listed_result",
        )
        reached = ", ".join(f"{key} {result[key]}" for key in counted if result[key])
        targets.append(
            Target("Budgets reached", name, "every one is stated", reached or "none", "met")
        )
    else:
        targets.append(
            Target(
                "Cases undetermined for limit",
                name,
                "0",
                str(undetermined),
                "met" if not undetermined else "material",
            )
        )
    targets.append(
        Target(
            "One checksum in every run",
            name,
            "1",
            str(len(found["checksums"])),
            "met" if found["checksums_equal"] else "material",
        )
    )
    return targets


def _import_targets(found: dict[str, Any]) -> list[Target]:
    targets = []
    for accepted in (True, False):
        chosen = [d for d in found["documents"] if (d["expected"] == "accepted") is accepted]
        if not chosen:
            continue
        slowest = max(chosen, key=lambda d: statistics.median(r["ms"] for r in d["api"]))
        value = round(statistics.median(r["ms"] for r in slowest["api"]) / 1000, 3)
        label = "accepted" if accepted else "refused"
        targets.append(
            _judge(
                f"Import, slowest {label}", slowest["name"], value, 2, "s", "derived", "time"
            )
        )
    probed = [
        (run["other_max_ms"], d["name"])
        for d in found["documents"]
        for run in d["api"]
        if run["other_max_ms"] is not None
    ]
    if probed:
        value, name = max(probed)
        targets.append(
            _judge("Another request during an import", name, value, 100, "ms", "derived", "time")
        )
    return targets


def _table(header: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return [*lines, ""]


def _log_report(name: str, found: dict[str, Any]) -> list[str]:
    spec = LOGS[name]
    log, result, alone = found["log"], found["result"], found["engine_alone"]
    lines = [f"## Log: {name}", ""]
    lines.append(
        f"{log['events']:,} events, seed {log['seed']}, change rate {log['rate']}, no planted"
        f" change, dates only: {spec.dates_only}. SHA-256 `{log['sha256']}`. Model:"
        f" {spec.model}. Checksums: {', '.join(c[:12] for c in found['checksums'])}; equal:"
        f" {found['checksums_equal']}. Series: {found['series_count']}."
    )
    lines.append("")
    runs = found["series"][-1]["runs"]
    lines += _table(
        ["Stage", *(f"Run {n + 1}" for n in range(len(runs))), "Median", "Share %"],
        [
            [
                stage,
                *(run["stages_ms"][stage] for run in runs),
                found["stages_ms"][stage]["median"],
                found["stage_share_percent"].get(stage, 100),
            ]
            for stage in STAGES
        ],
    )
    lines += _table(
        ["Run", "Peak MiB", "Before MiB", "Load before", "Load after"],
        [
            [n + 1, run["peak_rss_mib"], run["rss_before_mib"], *run["load_average_before_after"]]
            for n, run in enumerate(runs)
        ],
    )
    lines.append(
        f"Cases {result['cases']:,}; forms {result['forms']:,} (with several orders"
        f" {alone['order_dependent_forms']:,}); pairs {result['check_pairs_used']:,} (largest form"
        f" {alone['largest_pairs_of_a_form']:,}); conforming {result['conforming']:,}, deviating"
        f" {result['deviating']:,}, undetermined for order {result['undetermined_order']:,}, for"
        f" limit {result['undetermined_limit_form'] + result['undetermined_limit_result']:,}."
    )
    listed = result["forms_not_listed_form"] + result["forms_not_listed_result"]
    lines.append(
        f"Deviating forms {result['forms_deviating']:,}; not listed {listed:,}"
        f" (form {result['forms_not_listed_form']:,}, result"
        f" {result['forms_not_listed_result']:,}). Alignment size used"
        f" {result['alignment_size_used']:,}; largest aligned {alone['largest_size_aligned']:,}."
    )
    lines.append("")
    lines += _deviation_report(found, runs)
    lines += _alignment_report(alone)
    lines += _storage_report(found)
    lines += _page_report(found)
    lines += _plan_report(found)
    return lines


def _deviation_report(found: dict[str, Any], runs: list[dict[str, Any]]) -> list[str]:
    storage = found["storage"]
    table = storage["tables"]["conformance_deviation"]
    build = [r["functions"]["assemble"] for r in runs]
    rows_built = [r["functions"]["_deviation_rows"] for r in runs]
    written = [r["functions"].get("copy conformance_deviation", {}).get("ms", 0) for r in runs]
    return [
        f"**Deviation rows:** {storage['rows']['conformance_deviation']:,}. Building the tables"
        f" (`assemble`): peak at its end {max(b['peak_after_mib'] for b in build)} MiB, at its"
        f" start {max(b['peak_before_mib'] for b in build)} MiB; of it the deviation rows"
        f" {statistics.median(r['ms'] for r in rows_built)} ms, peak"
        f" {max(r['peak_after_mib'] for r in rows_built)} MiB. Writing them:"
        f" {statistics.median(written)} ms. Table {table['total'] / MB:.1f} MB, of it indexes"
        f" {table['indexes'] / MB:.1f} MB.",
        "",
    ]


def _alignment_report(alone: dict[str, Any]) -> list[str]:
    if not alone["most_expensive"]:
        return ["No alignment was computed.", ""]
    keys = ["ms", "size", "nodes_reached", "node_visits", "cost"]
    rows = [
        [label, *(alone[key][k] for k in keys)]
        for label, key in (("most time", "most_expensive"), ("most nodes", "most_nodes"))
    ]
    over = alone["nodes_over_size"]
    return [
        *_table(["Alignment", *keys], rows),
        f"Nodes reached against size: median {over['median']}, largest {over['max']}.",
        "",
    ]


def _storage_report(found: dict[str, Any]) -> list[str]:
    storage = found["storage"]
    rows = [
        [name, storage["rows"].get(name, ""), t["heap"], t["toast_and_maps"], t["indexes"],
         t["total"]]
        for name, t in sorted(storage["tables"].items())
    ]  # fmt: skip
    indexes = [
        [name, index, size]
        for name, t in sorted(storage["tables"].items())
        for index, size in t["index_bytes"].items()
    ]
    return [
        f"Stored result, highest of the runs: {found['stored_bytes_highest'] / MB:.1f} MB"
        " (1 MB = 1,000,000 bytes; without the job table).",
        "",
        *_table(["Table", "Rows", "Heap", "Toast and maps", "Indexes", "Total bytes"], rows),
        *_table(["Table", "Index", "Bytes"], indexes),
    ]


def _page_report(found: dict[str, Any]) -> list[str]:
    rows = [
        [name, *page["by_run"], page["median"], page["items"], page["bytes"], page["status"]]
        for name, page in found["pages_ms"].items()
    ]
    runs = len(found["series"][-1]["runs"])
    header = ["Page", *(f"Run {n + 1} ms" for n in range(runs))]
    header += ["Median ms", "Items", "Bytes", "Status"]
    return ["Pages through the HTTP API, limit 100, five requests each:", "", *_table(header, rows)]


def _plan_report(found: dict[str, Any]) -> list[str]:
    rows = []
    for name, plan in found["explain"].items():
        nodes = [
            line.strip().removeprefix("->").strip().split("  (")[0]
            for line in plan["plan"]
            if "Scan" in line
        ]
        rows.append([name, plan.get("execution_ms", ""), "; ".join(nodes)])
    return [
        "Plans, first page (the full text is in the raw report):",
        "",
        *_table(["List", "Execution ms", "Scans"], rows),
    ]


def _import_report(found: dict[str, Any]) -> list[str]:
    rows = []
    for d in found["documents"]:
        first = d["engine"][0]
        others = [r["other_max_ms"] for r in d["api"] if r["other_max_ms"] is not None]
        rows.append(
            [
                d["name"],
                d["bytes"],
                first["outcome"] + (f" ({first['exceeded']})" if first["exceeded"] else ""),
                first.get("built_states", ""),
                first.get("transitions", ""),
                first.get("states", ""),
                statistics.median(r["ms"] for r in d["engine"]),
                max(r["peak_rss_mib"] for r in d["engine"]),
                statistics.median(r["ms"] for r in d["api"]),
                max(others, default=""),
                sum(r["other_requests"] for r in d["api"]),
            ]
        )
    ratios = [
        (first["built_states"] / first["states"], d["name"])
        for d in found["documents"]
        if "states" in (first := d["engine"][0])
    ]
    header = [
        "Document", "Bytes", "Outcome", "Built states", "Transitions", "States",
        "Engine ms", "Engine peak MiB", "API ms", "Other request max ms", "Other requests",
    ]  # fmt: skip
    lines = ["## Import of models", ""]
    lines.append(
        f"The other request (a list of one model) alone: median"
        f" {found['other_request_idle_ms']['median']:.1f} ms, at most"
        f" {found['other_request_idle_ms']['max']:.1f} ms."
    )
    lines += ["", *_table(header, rows)]
    for document in found["documents"]:
        if document["name"] == "13 parallel then a sequence of 980":
            spent = statistics.median(r["ms"] for r in document["api"])
            lines += [
                f"13 single activities in parallel followed by 980 others: {spent:g} ms through"
                f" the API, {'within' if spent <= 2000 else 'NOT within'} the 2 s.",
                "",
            ]
    if ratios:
        ratio, name = max(ratios)
        lines += [f"Largest ratio of built states to states: {ratio:.1f} ({name}).", ""]
    return lines


def _state_report(found: list[dict[str, Any]]) -> list[str]:
    rows = []
    for entry in found:
        runs = entry["runs"]
        timed = [r["ms"] for r in runs if "ms" in r]
        rows.append(
            [
                entry["n"],
                runs[0]["outcome"],
                runs[0].get("built_states", ""),
                statistics.median(timed) if timed else "",
                max((r["peak_rss_mib"] for r in runs if "peak_rss_mib" in r), default=""),
            ]
        )
    return [
        "## Size of one built state",
        "",
        "n parallel branches that each begin with the same activity, default limits, each run in"
        " its own process. n of 12 or more was not run.",
        "",
        *_table(["n", "Outcome", "Built states", "Median ms", "Highest peak MiB"], rows),
    ]


def _long_report(found: dict[str, Any]) -> list[str]:
    built, renewing = found["as_built"], found["renewing_at_every_report"]
    alone = found["engine_alone"]
    return [
        "## One long alignment",
        "",
        "A sequence of 999 activities (1,000 states) and two cases in reverse order: 999 steps"
        " (size 1,000,000, the default budget of one form) and 1,000 steps (size 1,001,000).",
        "",
        *_table(["Steps", "Cost", "Not listed"], found["forms"]),
        *_alignment_report(alone),
        f"As built (lease 600 s, renewal at most every 5 s): attempt {built['attempt_ms']} ms,"
        f" peak {built['peak_rss_mib']} MiB, renewals {built['lease_renewals']}, of them inside the"
        f" long alignment {built['longest_alignment']['renewals_inside']}.",
        "",
        "With the renewal interval set to 0 by the benchmark and a lease of 5 s, so that every"
        f" progress report renews: the long alignment took {renewing['longest_alignment']['ms']}"
        f" ms and the lease was renewed {renewing['longest_alignment']['renewals_inside']} times"
        f" inside it; the attempt ended {renewing['outcome']}.",
        "",
    ]


def _statements(sections: dict[str, Any]) -> list[list[str]]:
    """Each limit and budget of the budgets document, with what was measured about it."""
    logs = {
        k[4:]: v for k, v in sections.items() if k.startswith("log:") and not _failed(v)
    }
    scenario = {k: v for k, v in logs.items() if k != "parallel-instant"}
    imports = sections.get("import")
    rows: list[list[str]] = []
    if imports and not _failed(imports):
        slowest = max(
            statistics.median(r["ms"] for r in d["api"]) for d in imports["documents"]
        )
        verdict = "confirmed" if slowest <= 2000 else "not confirmed: the owner reads the table"
        for name in ("MAX_BYTES", "MAX_BLOCKS", "MAX_DEPTH", "MAX_STATES", "transitions (20 x)"):
            rows.append(
                [name, f"slowest import of all documents {slowest:g} ms of 2,000", verdict]
            )
        rows.append(["Name lengths 4,096 and 200", "accepted at, refused over", verdict])
    if scenario:
        worst = max(v["peak_rss_mib_highest"] for v in scenario.values())
        rows.append(
            [
                "CONFORMANCE_MAX_EVENTS 1,000,000",
                f"highest peak {worst} MiB at the limit",
                "confirmed" if worst <= 1024 else "not confirmed: peak above 1.0 GiB",
            ]
        )
        used = (
            ("CHECK_PAIRS_PER_FORM 100,000", "largest_pairs_of_a_form", 100_000),
            ("CHECK_PAIRS_PER_RESULT 10,000,000", "pairs_used", 10_000_000),
            ("ALIGNMENT_SIZE_PER_FORM 1,000,000", "largest_size_aligned", 1_000_000),
            ("ALIGNMENT_SIZE_PER_RESULT 20,000,000", "alignment_size_used", 20_000_000),
        )
        stopped = {
            "CHECK_PAIRS_PER_FORM 100,000": "undetermined_limit_form",
            "CHECK_PAIRS_PER_RESULT 10,000,000": "undetermined_limit_result",
            "ALIGNMENT_SIZE_PER_FORM 1,000,000": "forms_not_listed_form",
            "ALIGNMENT_SIZE_PER_RESULT 20,000,000": "forms_not_listed_result",
        }
        for name, member, budget in used:
            highest = max(v["engine_alone"][member] for v in scenario.values())
            left_out = {k: v["result"][stopped[name]] for k, v in scenario.items()}
            reached = {k: n for k, n in left_out.items() if n}
            rows.append(
                [
                    name,
                    f"largest used {highest:,} of {budget:,}; left out: {reached or 'none'}",
                    "confirmed for these logs"
                    if not reached
                    else "reached: no value is derived here, the owner reads the counts",
                ]
            )
    long = sections.get("long-alignment")
    if long and not _failed(long):
        inside = long["renewing_at_every_report"]["longest_alignment"]["renewals_inside"]
        rows.append(
            [
                "CONFORMANCE_LEASE_SECONDS 600",
                f"renewals inside one long alignment: {inside}",
                "confirmed" if inside else "not confirmed: no renewal inside a form",
            ]
        )
    rows.append(["CONFORMANCE_MAX_ATTEMPTS 3", "not a matter of a benchmark", "not measured"])
    rows.append(["Every ceiling", "no run at a ceiling", "not measured"])
    return rows


def _report(raw: dict[str, Any]) -> str:
    sections = raw["sections"]
    lines = ["# Conformance benchmarks (Phase 06, T11)", ""]
    lines.append(
        "Written by `scripts/benchmark_conformance.py` from its own run; the numbers are in"
        " [`phase-06-conformance.json`](phase-06-conformance.json)."
    )
    lines += ["", "## Environment", ""]
    lines += _table(["", ""], [[k, v] for k, v in raw["environment"].items()])
    lines += [
        "## Method",
        "",
        "Throwaway, migrated databases; the production pipeline; one cold attempt per fresh"
        " process; three runs, median and range (a series is repeated once if its slowest run takes"
        " over 1.5 times the median; both are in the raw report). Peak memory is the process's"
        " `VmHWM` on Linux and `ru_maxrss` on macOS. Pages: the median of five requests in each"
        " run. Nothing was optimised.",
        "",
        "Two things differ from what the budgets document says, or are not said by it: its figures"
        " for the origin of the dates-only target come from the Phase 05 log of 12 synthetic"
        " steps, while this log is the ITSM generator's with each timestamp cut to its date; and"
        " the mix of the parallel log (one case in five lacks one step) is the script's.",
        "",
    ]
    problems = _problems(sections)
    if problems:
        lines += ["## Problems of this run", "", *(f"- {p}" for p in problems), ""]
    targets: list[Target] = []
    for name in LOGS:
        found = sections.get(f"log:{name}")
        if found and not _failed(found):
            targets += _log_targets(name, found)
    imports = sections.get("import")
    if imports and not _failed(imports):
        targets += _import_targets(imports)
    lines += ["## Targets", ""]
    lines += _table(
        ["Measure", "Log or document", "Target", "Measured", "Status", "Proposed"],
        [list(astuple(t)) for t in targets],
    )
    lines += ["## Limits and budgets", ""]
    lines += _table(["Setting", "Measured", "Statement"], _statements(sections))
    for name in LOGS:
        found = sections.get(f"log:{name}")
        if found and not _failed(found):
            lines += _log_report(name, found)
    if imports and not _failed(imports):
        lines += _import_report(imports)
    states = sections.get("state-sizes")
    if states and not _failed(states):
        lines += _state_report(states)
    long = sections.get("long-alignment")
    if long and not _failed(long):
        lines += _long_report(long)
    missing = [k for k in _section_names() if k not in sections]
    if missing:
        lines += ["## Not measured", "", *(f"- {k}" for k in missing), ""]
    return "\n".join(lines)


# --- running --------------------------------------------------------------------------------------


def _section_names() -> list[str]:
    return [*(f"log:{name}" for name in LOGS), "import", "state-sizes", "long-alignment"]


def _environment(work: Path) -> dict[str, Any]:
    variants = _shared("benchmark_variants")
    ingestion = _shared("benchmark_ingestion")
    import polars  # noqa: PLC0415

    from pulse import __version__  # noqa: PLC0415
    from pulse.modules.conformance.engine import ALGORITHM, ALGORITHM_VERSION  # noqa: PLC0415

    settings = _settings(ingestion.ADMIN_URL, work)
    version = _sql(ingestion.ADMIN_URL, "SHOW server_version")[0][0]
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    model = re.search(r"model name\s*:\s*(.+)", variants._read("/proc/cpuinfo"))
    cpu = variants._sysctl("machdep.cpu.brand_string") if sys.platform == "darwin" else ""
    return {
        "runs_in": "container" if Path("/.dockerenv").exists() else "host",
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "cpu": cpu or (model.group(1) if model else platform.machine()),
        "logical_cpus": os.cpu_count(),
        "memory_gib": round(memory / GIB, 1),
        "python": platform.python_version(),
        "polars": polars.__version__,
        "postgresql": version,
        "pulse": __version__,
        "algorithm": f"{ALGORITHM} {ALGORITHM_VERSION}",
        "budgets": (
            f"pairs {settings.conformance_check_pairs_per_form} per form,"
            f" {settings.conformance_check_pairs_per_result} per result; size"
            f" {settings.conformance_alignment_size_per_form} per form,"
            f" {settings.conformance_alignment_size_per_result} per result"
        ),
        "commit": variants._commit(),
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
        "free_gib_at_start": round(_free_gib(work), 1),
        "arguments": " ".join(sys.argv[1:]),
    }


def _write(raw: dict[str, Any], work: Path, stem: str) -> None:
    work.mkdir(parents=True, exist_ok=True)
    (work / f"{stem}.json").write_text(json.dumps(raw, indent=1, default=str) + "\n")
    (work / f"{stem}.md").write_text(_report(json.loads(json.dumps(raw, default=str))))


def _guarded(sections: dict[str, Any], key: str, measure: Callable[[], Any]) -> None:
    """A section that fails is recorded and the next one still runs."""
    try:
        sections[key] = measure()
    except Exception as error:  # noqa: BLE001  # recorded, reported, and the exit code says so
        _say(f"{key}: FAILED, {type(error).__name__}: {error}")
        sections[key] = {"error": f"{type(error).__name__}: {str(error)[:600]}"}


def _run(args: argparse.Namespace) -> int:
    work, models = args.work.resolve(), args.models.resolve()
    _require_space(work, NEEDED_GIB_TRIAL if args.trial else NEEDED_GIB_FULL)
    stem = "trial" if args.trial else "phase-06-conformance"
    if args.only:  # a rerun of some sections never overwrites the full run
        stem = f"rerun-{datetime.now(UTC):%Y%m%dT%H%M%S}"
    raw: dict[str, Any] = {"environment": _environment(work), "sections": {}}
    sections = raw["sections"]
    if args.trial:
        chosen = ["log:itsm-changes", "import", "state-sizes", "long-alignment"]
    else:
        chosen = args.only or _section_names()
    unknown = sorted(set(chosen) - set(_section_names()))
    if unknown:
        msg = f"unknown section(s) {unknown}; choose from {_section_names()}"
        raise SystemExit(msg)
    runs = 1 if args.trial else RUNS

    def log(name: str) -> Any:
        if not args.trial:
            _require_space(work, NEEDED_GIB_PER_LOG)
        events = 10_000 if args.trial else LOGS[name].events
        return _measure_log(name, LOGS[name], events, work, models, runs)

    for key in chosen:
        if key.startswith("log:"):
            _guarded(sections, key, lambda: log(key[4:]))  # noqa: B023  # called at once
        elif key == "import":
            only = TRIAL_DOCUMENTS if args.trial else None
            _guarded(sections, key, lambda: _measure_import(work, models, only, runs))  # noqa: B023
        elif key == "state-sizes":
            sizes = STATE_SIZES[:1] if args.trial else STATE_SIZES
            _guarded(sections, key, lambda: _measure_state_sizes(work, sizes, runs))  # noqa: B023
        else:
            _guarded(sections, key, lambda: _measure_long(work, models))
        _write(raw, work, stem)  # after every section, so that a stopped run keeps what it has
    problems = _problems(sections)
    sys.stdout.write(f"report: {work / stem}.md\nraw: {work / stem}.json\n")
    if problems:
        sys.stdout.write("FAILED\n" + "".join(f"  {p}\n" for p in problems))
        return 1
    sys.stdout.write("PASS\n")
    return 0


def _render(paths: list[Path], work: Path) -> int:
    merged: dict[str, Any] = {"environment": {}, "sections": {}, "superseded": []}
    for path in paths:
        raw = json.loads(path.read_text())
        merged["environment"] = merged["environment"] or raw["environment"]
        merged["superseded"] += raw.get("superseded", [])
        for key, value in raw["sections"].items():
            if key in merged["sections"]:
                merged["superseded"].append({key: merged["sections"][key]})
            merged["sections"][key] = value
    _write(merged, work, "phase-06-conformance")
    sys.stdout.write(f"report: {work / 'phase-06-conformance.md'}\n")
    return 0


def _write_documents(directory: Path, models: Path) -> int:
    directory.mkdir(parents=True, exist_ok=True)
    listed = []
    for number, case in enumerate(_import_cases(models)):
        (directory / f"{number:02d}.json").write_bytes(case.body)
        found = _engine_import(case.body)
        listed.append({"file": f"{number:02d}.json", "name": case.name, **found})
        matches = (found["outcome"], found["exceeded"]) == (case.expected, case.exceeded)
        sys.stdout.write(
            f"{'ok ' if matches else 'BAD'} {case.name}: {found['outcome']}"
            f" {found['exceeded'] or ''} {len(case.body)} bytes,"
            f" built {found.get('built_states', '-')}, transitions"
            f" {found.get('transitions', '-')}, {found['ms']} ms\n"
        )
    (directory / "documents.json").write_text(json.dumps(listed, indent=1) + "\n")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--trial", action="store_true", help="one small log; PASS or FAILED")
    parser.add_argument("--only", action="append", help="a section, e.g. log:o2c-changes")
    parser.add_argument("--work", type=Path, default=REPOSITORY / "dist" / "bench-conformance")
    parser.add_argument(
        "--models", type=Path, default=REPOSITORY / "datasets" / "synthetic" / "reference-models"
    )
    parser.add_argument("--render", nargs="+", type=Path, help="report from raw files")
    parser.add_argument("--documents", type=Path, help="write the import documents; no database")
    parser.add_argument("--generate-only", action="store_true", help="write the logs; no database")
    parser.add_argument("--events", type=int, help="with --generate-only: fewer events")
    parser.add_argument("--child", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        sys.stdout.write(json.dumps(_run_child(json.loads(args.child)), default=str) + "\n")
        return 0
    if args.render:
        return _render(args.render, args.work)
    if args.documents:
        return _write_documents(args.documents, args.models)
    if args.generate_only:
        for name, spec in {**LOGS, "long-alignment": LONG_LOG}.items():
            events = spec.events if args.events is None else min(args.events, spec.events)
            if spec is LONG_LOG:
                events = spec.events
            path = args.work / f"log-{name}-{events}.csv"
            found = _write_log(spec, events, path)
            sys.stdout.write(f"{name}: {json.dumps(found)}\n")
        return 0
    return _run(args)


if __name__ == "__main__":
    raise SystemExit(main())
