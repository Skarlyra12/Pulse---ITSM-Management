"""Organisational and SLA benchmark (Phase 07, budgets sections 3 to 5): the two computations on
logs of a million events, the refusals at the limits, names of the greatest length, the import of
SLA rules and the lists behind a result, with resource names recorded and pseudonymised. It writes
the raw JSON and the report; nothing in the report is typed by hand.

For each log the script generates it (``pulse.synthetic``; the logs of the limits and of the long
names are built here), imports it into a throwaway, migrated database and then, three times, runs
one cold attempt of the production pipeline in a fresh process for the analysis and for the
evaluation of one rule, measures the tables, and times the first and the middle page of the lists
through the API of a server of its own, once with the names recorded and once pseudonymised. A
series whose slowest analysis takes over 1.5 times the median is repeated once; both are kept and
the second counts. Every database is created and dropped by this script, its name begins with
``pulse_bench_p07_`` and is written to a ledger in the work folder before it is created. No file
of an earlier run is overwritten: every name carries the time.

The key of the pseudonymised server is built when a server starts, is held in memory and in the
environment of that one process, and is printed and written nowhere.

The counts of a resource are recorded steps and cases: no measure of productivity, utilisation
or individual performance, and a return is by itself neither rework nor inefficiency.

Modes:

    --trial            every section at small size; measures no target; ends PASS or FAILED
    (none)             the full run, which alone judges the targets
    --only NAME        one section (repeatable): log:itsm, log:o2c, log:onboarding,
                       log:itsm-dates, limits, long-names, import
    --events N         with --trial: the events of each log
    --leftovers        list the databases of the ledger that still exist (after an interruption)
    --drop-leftovers   drop exactly those
    --self-test        check that secrets are removed from texts; no database

Exit status: PASS 0. FAILED 1 (something was not as it has to be), MATERIAL 2 (a result that
stops the work, budgets section 4) and INCOMPLETE 3 (a section did not run).

Run it in the API container, from the root of the repository, with PostgreSQL running:

    mkdir -p dist/bench/organization && docker compose -p pulse -f compose.yaml run --rm \\
        --no-deps -T \\
        -v "$PWD/scripts/benchmark_organization.py":/repo/scripts/benchmark_organization.py:ro \\
        -v "$PWD/dist/bench/organization":/out \\
        -e PULSE_BENCH_COMMIT="$(git rev-parse HEAD)" \\
        api python /repo/scripts/benchmark_organization.py --work /out --trial </dev/null

and without ``--trial`` for the full run. The administration address is PULSE_BENCH_DATABASE_URL,
else it is made from PULSE_DATABASE_URL.
"""

import argparse
import asyncio
import csv
import fcntl
import hashlib
import importlib
import io
import json
import os
import platform
import re
import resource
import secrets
import shutil
import socket
import statistics
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Awaitable, Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import astuple, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

REPOSITORY = Path(__file__).resolve().parents[1]
SOURCE_TREE = REPOSITORY / "apps" / "api" / "src"
if str(SOURCE_TREE) not in sys.path:
    sys.path.append(str(SOURCE_TREE))  # appended: an installed package wins

RUNS = 3
TRIAL_RUNS = 2
TRIAL_EVENTS = 10_000
EVENTS = 1_000_000
STABILITY_FACTOR = 1.5
PAGE_SIZE = 100
LARGEST_PAGE = 500
PAGE_REQUESTS = 5
MAX_PAGE_BYTES = 1_048_576
GIB = 2**30
MB = 10**6
NEEDED_GIB_FULL = 8.0
NEEDED_GIB_PER_SECTION = 4.0
NEEDED_GIB_TRIAL = 1.0
CHILD_TIMEOUT_SECONDS = 3600
DATABASE_PREFIX = "pulse_bench_p07_"
DATABASE_NAME = re.compile(rf"^{DATABASE_PREFIX}[0-9a-f]{{12}}$")
LEDGER = "databases.ledger"
CHILD_URL = "PULSE_BENCH_CHILD_DATABASE_URL"  # how a child gets an address: never an argument
KEY_MARKER = "bench-built-"  # begins every key that this script builds, so that it can be sought
START = datetime(2020, 1, 6, tzinfo=UTC)

# budgets, section 3
EVALUATION_SECONDS = 6.0
LIMIT_ANALYSIS_SECONDS = 11.0
FIRST_PAGE_MS = 100.0
IMPORT_MS = 100.0
OTHER_REQUEST_MS = 100.0
IDLE_REQUESTS = 200

MAX_RESOURCES = 5_000
MAX_PAIRS = 100_000
PAIRS_OVER_CASES = 100
TRIAL_MAX_RESOURCES = 50
TRIAL_MAX_PAIRS = 500
STEPS_OF_A_LIMIT_CASE = 10

LONG_LENGTH = 4096
LONG_RESOURCES = 500
LONG_EVENTS = 10_000
TRIAL_LONG_EVENTS = 2_200

ANALYSIS_TABLES = (
    "organization_result",
    "organization_resource",
    "organization_pair",
    "organization_case",
    "organization_handover",
)
EVALUATION_TABLES = ("sla_result", "sla_case")


def _rule(
    name: str, conditions: list[tuple[str, list[str]]], start: str, end: str, within: int
) -> dict[str, Any]:
    return {
        "format": "pulse-sla-rule",
        "version": 1,
        "name": name,
        "applies_to": [{"attribute": a, "values": values} for a, values in conditions],
        "start": {"activity": start},
        "end": {"activity": end},
        "within_seconds": within,
    }


def _rule_bytes(document: Mapping[str, Any]) -> bytes:
    return json.dumps(document, separators=(",", ":")).encode()


# The example rules of the budgets' section 1.
RULES: dict[str, dict[str, Any]] = {
    "itsm": _rule(
        "P1 resolved within 4 hours",
        [("priority", ["P1"])],
        "Register incident",
        "Resolve",
        14_400,
    ),
    "o2c": _rule("Every order paid within 30 days", [], "Create order", "Receive payment", 2592000),
    "onboarding": _rule(
        "Engineering hires start within 7 days",
        [("department", ["Engineering"])],
        "Sign contract",
        "First working day",
        604_800,
    ),
    "long-names": _rule("Every case within a day", [], "Start", "Finish", 86_400),
}
ATTRIBUTES: dict[str, list[str]] = {
    "itsm": ["priority", "category"],
    "o2c": ["amount", "region"],
    "onboarding": ["department", "location"],
}


@dataclass(frozen=True)
class LogSpec:
    scenario: str  # the generator's scenario, which also names the rule
    dates_only: bool
    existing: bool  # also the four older operations that show a resource
    analysis_seconds: float
    analysis_mb: float | None  # None: the budgets say "reported"
    evaluation_mb: float | None


LOGS: dict[str, LogSpec] = {
    "itsm": LogSpec("itsm", False, False, 7.0, 90.0, 50.0),
    "o2c": LogSpec("o2c", False, True, 9.0, 140.0, 40.0),
    "onboarding": LogSpec("onboarding", False, False, 11.0, 190.0, 40.0),
    "itsm-dates": LogSpec("itsm", True, False, 7.0, None, None),
}
SECTIONS = (*(f"log:{name}" for name in LOGS), "limits", "long-names", "import")


def _say(message: str) -> None:
    sys.stderr.write(f"[{datetime.now(UTC):%H:%M:%S}] {message}\n")


# --- nothing secret is printed or kept ----------------------------------------------------------

_BUILT: set[str] = set()  # the keys that this run built


def _redact(text: str, environment: Mapping[str, str] | None = None) -> str:
    """``text`` without what is secret: the keys built here, addresses with credentials, the
    passwords in them, the values of variables whose names say password, secret, token or key,
    and the identity of a computation. Every error text and everything printed passes here."""
    environment = os.environ if environment is None else environment
    hidden: set[str] = set(_BUILT)
    for name, value in environment.items():
        if found := re.match(r"[\w+.-]+://[^:@/]*:(.*)@", value):
            hidden |= {found.group(1), urllib.parse.unquote(found.group(1))}
        if re.search("PASSWORD|SECRET|TOKEN|KEY", name, re.IGNORECASE) and len(value) >= 3:
            hidden.add(value)
    text = re.sub(r"""\b[A-Za-z][\w+.-]*://\S*@[^\s"']*""", "***", text)
    text = re.sub(r"""(?i)\b(password['"]?\s*[=:]\s*)('[^']*'|"[^"]*"|[^\s,;]+)""", r"\1***", text)
    text = re.sub(r"(?i)\bcache_key\b[^\n,;)]*", "***", text)
    for value in sorted(hidden - {""}, key=len, reverse=True):
        if len(value) >= 8:
            text = text.replace(value, "***")
        else:  # a short one only where it stands alone: "pulse" is also in names and paths
            text = re.sub(rf"(?<![\w./-]){re.escape(value)}(?![\w./-])", "***", text)
    return text


def _safe(error: BaseException) -> str:
    """The text of an error as it may be printed, stored and reported."""
    return _redact(f"{type(error).__name__}: {error}")[:600]


class _Redacting(io.TextIOBase):
    """Standard output or error of the parent: the product's log lines pass through it too."""

    def __init__(self, stream: Any) -> None:
        self.stream = stream

    def write(self, text: str) -> int:
        self.stream.write(_redact(text))
        return len(text)

    def flush(self) -> None:
        self.stream.flush()


def _self_test() -> int:
    """The redaction, fed with invented values built at run time; no database."""
    join = "".join
    long, short = join(("s3", "cr3t/", "p@", "ss-", "word")), join(("p", "w", "9"))
    opaque = join(("t", "ok-", "abc", "def", "123", "456"))
    built = KEY_MARKER + join(("made", "-up-", "value"))
    scheme, host = join(("postgre", "sql", "://")), join(("db.", "internal"))
    identity = join(("cache", "_key")) + ": " + join(("0af3", "9c1e", "77b2", "4d10"))
    environment = {
        "PULSE_DATABASE_URL": join((scheme, "bench:", long, "@", host, ":5432/pulse")),
        "OTHER_DATABASE_URL": join((scheme, "bench:", short, "@", host, "/pulse")),
        "SOME_API_TOKEN": opaque,
        "PULSE_UPLOAD_DIR": "/out/uploads",
    }
    _BUILT.add(built)
    readable = "1000000 events, report: /out/uploads"
    text = _redact(
        f"Failed: {environment['PULSE_DATABASE_URL']}; password={long}; the password {short}"
        f" was refused; {opaque}; {built}; {identity}; {readable}",
        environment,
    )
    hidden = (long, short, opaque, built, join((host, ":5432")), identity.split()[-1])
    left = [value for value in hidden if value in text]
    if left or readable not in text:
        sys.stdout.write(f"self-test FAILED: {len(left)} secrets left\n")
        return 1
    sys.stdout.write("self-test ok\n")
    return 0


# --- the logs -------------------------------------------------------------------------------------


def _generated(scenario: str, events: int) -> bytes:
    """Exactly ``events`` rows of a scenario of the committed generator, seeded by ``events``;
    the last case may be cut short."""
    generator = importlib.import_module("pulse.synthetic.generator")
    per_case = len(generator.generate(scenario, 500, seed=events).events) / 500
    cases = int(events / per_case * 1.02) + 5
    while True:
        data: bytes = generator.to_csv(generator.generate(scenario, cases, seed=events))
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


type Row = tuple[str, str, str, int]  # case, activity, resource, second


def _resource(number: int) -> str:
    return f"R{number:05d}"


def _ring(resources: int, pairs: int) -> list[list[str]]:
    """``pairs`` cases, one for each pair of a resource with the next ones around a ring, so
    that the log has exactly ``resources`` resources and ``pairs`` pairs. A case holds half of
    its steps by one resource and then half by the other: one handover."""
    partners = pairs // resources
    if partners * resources != pairs or partners * 2 >= resources:
        msg = f"no ring of {resources} resources has exactly {pairs} pairs"
        raise ValueError(msg)
    half = STEPS_OF_A_LIMIT_CASE // 2
    return [
        [_resource(first)] * half + [_resource((first + step) % resources)] * half
        for first in range(resources)
        for step in range(1, partners + 1)
    ]


def _over_cases(total: int, largest: int) -> list[list[str]]:
    """Cases whose pairs of resources, summed over the cases, are exactly ``total``."""
    cases: list[list[str]] = []
    left = total
    while left:
        size = largest
        while size * (size - 1) // 2 > left:
            size -= 1
        cases.append([_resource(number) for number in range(size)])
        left -= size * (size - 1) // 2
    return cases


def _limit_cases(variant: str, resources: int, pairs: int) -> list[list[str]]:
    """``exact``: at both limits. ``resource``: one resource more, in the same number of events.
    ``pair``: one pair more, likewise. ``summed``: one pair over the bound of the cases."""
    if variant == "summed":
        return _over_cases(PAIRS_OVER_CASES * pairs + 1, min(100, resources))
    cases = _ring(resources, pairs)
    if variant == "resource":
        cases[0] = cases[0][:-1]
        cases.append([_resource(resources)])
    elif variant == "pair":
        cases[0] = cases[0][1:-1]
        cases.append([_resource(0), _resource(resources // 2)])
    return cases


def _limit_rows(cases: list[list[str]]) -> Iterator[Row]:
    second = 0
    for number, names in enumerate(cases):
        for name in names:
            yield f"C{number:07d}", "Work", name, second
            second += 1


def _long_rows(events: int) -> Iterator[Row]:
    """Cases of 22 resources whose names and IDs are of the greatest length. The first eleven
    each work twice at instants of their own, so the case returns to them; the other eleven each
    work twice at one instant, so it may return to them."""
    names = [f"R{n:05d}-".ljust(LONG_LENGTH, "x") for n in range(LONG_RESOURCES)]
    written, case = 0, 0
    while written < events:
        case_id = f"C{case:06d}-".ljust(LONG_LENGTH, "y")
        ids = [names[(case * 22 + place) % LONG_RESOURCES] for place in range(22)]
        steps = [("Start" if i == 0 else "Work", ids[i], i) for i in range(11)]
        steps += [("Work", ids[i], 11 + i) for i in range(11)]
        steps += [("Finish", ids[i], 22) for i in (*range(11, 22), *range(11, 22))]
        for activity, name, second in steps[: events - written]:
            yield case_id, activity, name, case * 100 + second
        written += min(len(steps), events - written)
        case += 1


def _write_rows(path: Path, rows: Iterator[Row]) -> None:
    with path.open("w", encoding="utf-8", newline="") as out:
        out.write("case_id,activity,timestamp,resource,lifecycle\n")
        for case_id, activity, name, second in rows:
            at = (START + timedelta(seconds=second)).strftime("%Y-%m-%dT%H:%M:%SZ")
            out.write(f"{case_id},{activity},{at},{name},complete\n")


def _write_log(request: Mapping[str, Any]) -> dict[str, Any]:
    """Runs in a subprocess, so that the parent stays small."""
    path = Path(request["path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    shape = request["shape"]
    if shape == "long-names":
        _write_rows(path, _long_rows(request["events"]))
    elif shape == "limit":
        cases = _limit_cases(request["variant"], request["resources"], request["pairs"])
        _write_rows(path, _limit_rows(cases))
    else:
        data = _generated(shape, request["events"])
        path.write_bytes(_cut_to_dates(data) if request["dates_only"] else data)
    with path.open("rb") as written:
        digest = hashlib.file_digest(written, "sha256").hexdigest()
    with path.open("rb") as written:
        lines = sum(1 for _ in written)
    return {"events": lines - 1, "bytes": path.stat().st_size, "sha256": digest}


# --- subprocesses ---------------------------------------------------------------------------------


def _child(request: dict[str, Any], url: str | None = None) -> dict[str, Any]:
    """One subprocess. The database address goes in its environment: an argument would show in
    the process list and in the text of the error when the child fails or is stopped."""
    command = [sys.executable, str(Path(__file__).resolve()), "--child", json.dumps(request)]
    environment = dict(os.environ)
    if url is not None:
        environment[CHILD_URL] = url
    completed = subprocess.run(  # noqa: S603
        command,
        capture_output=True,
        text=True,
        check=False,
        timeout=CHILD_TIMEOUT_SECONDS,
        env=environment,
    )
    said = _redact(completed.stderr)
    sys.stderr.write(said)
    lines = completed.stdout.strip().splitlines()
    if completed.returncode or not lines:
        msg = f"the {request['kind']} child ended with status {completed.returncode}: {said[-400:]}"
        raise RuntimeError(msg)
    for line in lines[:-1]:  # the product's log lines
        sys.stderr.write(_redact(line) + "\n")
    found: dict[str, Any] = json.loads(lines[-1])
    return found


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


def _run_child(request: dict[str, Any]) -> dict[str, Any]:
    observability = importlib.import_module("pulse.observability")
    config = importlib.import_module("pulse.config")
    observability.configure_logging(level="WARNING", log_format=config.LogFormat.JSON)
    if request["kind"] == "log":
        return _write_log(request)
    return _attempt(request)


def _attempt(request: Mapping[str, Any]) -> dict[str, Any]:
    """Runs in a subprocess: one attempt of a production pipeline, measured."""
    from sqlalchemy import create_engine, select  # noqa: PLC0415

    url, work = os.environ[CHILD_URL], Path(request["work"])
    job_id = uuid.UUID(request["job_id"])
    # The job's table and the pipeline of each kind of attempt.
    module, job_name, pipeline_name = {
        "attempt": ("organization", "OrganizationJob", "OrganizationPipeline"),
        "discovery": ("discovery", "DiscoveryJob", "DiscoveryPipeline"),
        "analytics": ("analytics", "AnalyticsJob", "AnalyticsPipeline"),
    }[request["kind"]]
    table: Any = getattr(
        importlib.import_module(f"pulse.modules.{module}.models"), job_name
    ).__table__
    pipeline = getattr(importlib.import_module(f"pulse.modules.{module}.pipeline"), pipeline_name)
    engine = create_engine(url, hide_parameters=True)
    runner = pipeline(engine, _settings(url, work, **request.get("settings", {})))
    before = _peak_rss_mib()
    started = time.perf_counter()
    outcome = runner.run(job_id)
    elapsed = time.perf_counter() - started
    peak = _peak_rss_mib()
    columns = table.c
    with engine.connect() as connection:
        job = connection.execute(
            select(
                columns.error_code, columns.error_detail, columns.attempts, columns.timings
            ).where(columns.id == job_id)
        ).one()
    engine.dispose()
    return {
        "outcome": outcome.value,
        "error": job.error_code,
        "detail": job.error_detail,
        "attempts": job.attempts,
        "stages_ms": job.timings,
        "attempt_ms": round(elapsed * 1000, 1),
        "peak_rss_mib": round(peak, 1),
        "rss_before_mib": round(before, 1),
    }


# --- database -------------------------------------------------------------------------------------


def _admin_address() -> str:
    """The administration address. One whose query names a database is refused: it would win
    over the throwaway name in the migration and in every other connection."""
    address = os.environ.get("PULSE_BENCH_DATABASE_URL")
    if not address:
        own = os.environ.get("PULSE_DATABASE_URL")
        parts = urllib.parse.urlsplit(own or "postgresql://pulse:pulse@127.0.0.1:5432/postgres")
        address = urllib.parse.urlunsplit(("postgresql+psycopg", parts.netloc, "/postgres", "", ""))
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(address).query, keep_blank_values=True)
    if named := sorted({"dbname", "database", "dsn", "conninfo", "service"} & set(query)):
        msg = f"the administration address names a database in its query ({', '.join(named)})"
        raise RuntimeError(msg)
    return address


def _sql(url: str, statement: str, autocommit: bool = False, **values: Any) -> list[Any]:
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(
        url,
        isolation_level="AUTOCOMMIT" if autocommit else "READ COMMITTED",
        hide_parameters=True,
    )
    with engine.begin() as connection:
        result = connection.execute(text(statement), values)
        rows = list(result.all()) if result.returns_rows else []
    engine.dispose()
    return rows


def _admin(statement: str, **values: Any) -> list[Any]:
    return _sql(_admin_address(), statement, autocommit=True, **values)


_WRITTEN: set[str] = set()  # the databases that this run wrote to the ledger


def _require_throwaway(url: str) -> None:
    """Before a migration or an emptying: the connection is in the very database that the address
    names, and that one is a throwaway of this run."""
    named = urllib.parse.urlsplit(url).path.lstrip("/")
    current = _sql(url, "SELECT current_database()")[0][0]
    if current != named or current not in _WRITTEN:
        msg = f"connected to {current}, not to a database of this run; nothing was changed"
        raise RuntimeError(msg)


def _empty(url: str) -> None:
    """Removes the jobs and results of a throwaway database, between two runs."""
    _require_throwaway(url)
    _sql(url, "TRUNCATE organization_job, organization_result, sla_result CASCADE")


def _drop(name: str) -> None:
    if not DATABASE_NAME.match(name):
        msg = f"not a database of this script: {name}"
        raise RuntimeError(msg)
    _admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _record(work: Path, name: str) -> None:
    """The name is on disk before the database exists, so that an interrupted run can be told
    what it left."""
    work.mkdir(parents=True, exist_ok=True)
    with (work / LEDGER).open("a", encoding="ascii") as ledger:
        ledger.write(name + "\n")
        ledger.flush()
        os.fsync(ledger.fileno())
    _WRITTEN.add(name)


@contextmanager
def _run_lock(work: Path) -> Iterator[None]:
    """One run at a time in a work folder, and no dropping of leftovers beside a run."""
    work.mkdir(parents=True, exist_ok=True)
    with (work / "run.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            msg = f"a run is active in {work}; nothing was done"
            raise SystemExit(msg) from None
        yield


@contextmanager
def _throwaway(work: Path) -> Iterator[tuple[str, str]]:
    """A new, migrated database: its name and address. It is dropped on the way out."""
    from alembic import command  # noqa: PLC0415
    from alembic.config import Config  # noqa: PLC0415
    from sqlalchemy.engine import make_url  # noqa: PLC0415

    ini = REPOSITORY / "apps" / "api" / "alembic.ini"
    if not ini.exists():
        ini = Path("/app/alembic.ini")  # in the image; the migrations are in the package
    address = _admin_address()
    name = f"{DATABASE_PREFIX}{uuid.uuid4().hex[:12]}"
    _record(work, name)
    try:
        _admin(f'CREATE DATABASE "{name}"')
        url = make_url(address).set(database=name).render_as_string(hide_password=False)
        config = Config(str(ini))
        config.attributes["database_url"] = url
        _require_throwaway(url)
        command.upgrade(config, "head")
        yield name, url
    finally:
        _drop(name)


def _leftovers(work: Path) -> list[str]:
    """The databases that the ledger names, that match the prefix and that exist."""
    ledger = work / LEDGER
    if not ledger.exists():
        return []
    named = [n for n in ledger.read_text(encoding="ascii").split() if DATABASE_NAME.match(n)]
    existing = {row[0] for row in _admin("SELECT datname FROM pg_database")}
    return [name for name in dict.fromkeys(named) if name in existing]


def _handle_leftovers(work: Path, drop: bool) -> int:
    found = _leftovers(work)
    sys.stdout.write(f"{len(found)} database(s) of the ledger {work / LEDGER} exist\n")
    for name in found:
        if drop:
            _drop(name)
        sys.stdout.write(f"  {'dropped' if drop else 'left'}: {name}\n")
    return 0


# --- requests and the import of a log -------------------------------------------------------------


def _settings(database_url: str, work: Path, **values: Any) -> Any:
    """The settings of the code's defaults; the variables of this environment are not read."""
    from pulse.config import Settings  # noqa: PLC0415

    return Settings.model_validate(
        {
            "database_url": database_url,
            "redis_url": "redis://127.0.0.1:6379/15",
            "upload_dir": work / "uploads",
            "log_level": "WARNING",
            **values,
        }
    )


def _import_log(
    url: str, work: Path, source: Path, attributes: list[str], dates_only: bool
) -> uuid.UUID:
    from sqlalchemy import create_engine, select  # noqa: PLC0415

    from pulse.modules.ingestion.models import IngestionJob, JobStatus  # noqa: PLC0415
    from pulse.modules.ingestion.options import IngestionOptions  # noqa: PLC0415
    from pulse.modules.ingestion.pipeline import IngestionPipeline  # noqa: PLC0415
    from pulse.modules.ingestion.uploads import staged_path  # noqa: PLC0415

    settings = _settings(url, work)
    engine = create_engine(url, hide_parameters=True)
    job_id = uuid.uuid4()
    staged = staged_path(settings.upload_dir, job_id)
    staged.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, staged)
    mapping = {name: name for name in ("case_id", "activity", "timestamp", "resource")}
    values: dict[str, Any] = {
        "dataset_name": "bench",
        "mapping": {**mapping, "lifecycle": "lifecycle", "attributes": attributes},
    }
    if dates_only:
        values["assume_timezone"] = "UTC"  # a date has no offset
    options = IngestionOptions.model_validate(values)
    with source.open("rb") as read:
        digest = hashlib.file_digest(read, "sha256").hexdigest()
    table: Any = IngestionJob.__table__
    with engine.begin() as connection:
        connection.execute(
            table.insert().values(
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


async def _in_session(
    url: str,
    work: Path,
    use: Callable[[Any, Any], Awaitable[Any]],
    heard: Callable[..., None] | None = None,
) -> Any:
    """``heard`` is told of every statement that the engine sends."""
    from sqlalchemy import event  # noqa: PLC0415

    from pulse.database import create_engine, create_sessionmaker  # noqa: PLC0415

    settings = _settings(url, work)
    engine = create_engine(settings)
    if heard is not None:
        event.listen(engine.sync_engine, "before_cursor_execute", heard)
    try:
        async with create_sessionmaker(engine)() as session:
            return await use(session, settings)
    finally:
        await engine.dispose()


def _import_rule(url: str, work: Path, document: Mapping[str, Any]) -> uuid.UUID:
    from pulse.modules.organization import service  # noqa: PLC0415

    async def use(session: Any, settings: Any) -> uuid.UUID:
        detail, _created = await service.import_rule(session, settings, _rule_bytes(document))
        return detail.rule.id

    found: uuid.UUID = asyncio.run(_in_session(url, work, use))
    return found


@dataclass(frozen=True)
class Requested:
    job_id: uuid.UUID
    result_id: uuid.UUID  # that the job will have when it completes
    request_ms: float


def _request_analysis(url: str, work: Path, dataset_id: uuid.UUID) -> Requested:
    from pulse.modules.organization import identity, service  # noqa: PLC0415

    async def use(session: Any, settings: Any) -> Requested:
        started = time.perf_counter()
        job, _created = await service.request_analysis(session, settings, _NoQueue(), dataset_id)
        spent = round((time.perf_counter() - started) * 1000, 1)
        return Requested(job.id, identity.analysis_id_for(job.cache_key), spent)

    found: Requested = asyncio.run(_in_session(url, work, use))
    return found


def _request_evaluation(
    url: str, work: Path, dataset_id: uuid.UUID, rule_id: uuid.UUID
) -> Requested:
    from pulse.modules.organization import identity, service  # noqa: PLC0415

    async def use(session: Any, settings: Any) -> Requested:
        started = time.perf_counter()
        job, _created = await service.request_evaluation(
            session, settings, _NoQueue(), dataset_id, rule_id
        )
        spent = round((time.perf_counter() - started) * 1000, 1)
        return Requested(job.id, identity.evaluation_id_for(job.cache_key), spent)

    found: Requested = asyncio.run(_in_session(url, work, use))
    return found


def _request_older(url: str, work: Path, dataset_id: uuid.UUID) -> tuple[str, str]:
    """A discovery and an analytics result of the dataset, for the four older operations that
    show a resource: the model's ID and the result's ID."""
    from pulse.modules.analytics import identity as measured  # noqa: PLC0415
    from pulse.modules.analytics import service as analytics  # noqa: PLC0415
    from pulse.modules.analytics.engine.config import AnalyticsConfig  # noqa: PLC0415
    from pulse.modules.discovery import identity as discovered  # noqa: PLC0415
    from pulse.modules.discovery import service as discovery  # noqa: PLC0415
    from pulse.modules.discovery.engine.model import DiscoveryConfig  # noqa: PLC0415

    def run(kind: str, job_id: uuid.UUID) -> None:
        found = _child({"kind": kind, "work": str(work), "job_id": str(job_id)}, url=url)
        if found["outcome"] != "completed":
            msg = f"the {kind} attempt ended as {found['outcome']} ({found['error']})"
            raise RuntimeError(msg)

    async def discover(session: Any, settings: Any) -> tuple[uuid.UUID, str]:
        job, _created = await discovery.request_discovery(
            session, settings, _NoQueue(), dataset_id, DiscoveryConfig()
        )
        return job.id, str(discovered.model_id_for(job.cache_key))

    job_id, model_id = asyncio.run(_in_session(url, work, discover))
    run("discovery", job_id)

    async def analyse(session: Any, settings: Any) -> tuple[uuid.UUID, str]:
        job, _created = await analytics.request_analytics(
            session, settings, _NoQueue(), uuid.UUID(model_id), AnalyticsConfig()
        )
        return job.id, str(measured.result_id_for(job.cache_key))

    job_id, result_id = asyncio.run(_in_session(url, work, analyse))
    run("analytics", job_id)
    return model_id, result_id


# --- a server of the product ----------------------------------------------------------------------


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


class _Server:
    """The API of the product in a process of its own on a free local port, with what it prints
    passed through ``_redact``. With ``pseudonymised``, a key is built for it and passed to it
    alone, in its environment."""

    def __init__(self, database_url: str, work: Path, pseudonymised: bool) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        environment = {k: v for k, v in os.environ.items() if not k.startswith("PULSE_")}
        environment |= {
            "PULSE_DATABASE_URL": database_url,
            "PULSE_REDIS_URL": os.environ.get("PULSE_REDIS_URL", "redis://127.0.0.1:6379/15"),
            "PULSE_LOG_LEVEL": "WARNING",
            "PULSE_UPLOAD_DIR": str(work / "uploads"),
            "PULSE_RESOURCE_NAMES": "pseudonymised" if pseudonymised else "recorded",
        }
        if pseudonymised:
            built = KEY_MARKER + secrets.token_hex(32)
            _BUILT.add(built)
            environment["PULSE_RESOURCE_PSEUDONYM_KEY"] = built
        command = [
            sys.executable, "-m", "uvicorn", "--factory", "pulse.main:create_app",
            "--host", "127.0.0.1", "--port", str(self.port), "--log-level", "warning",
            "--no-access-log",
        ]  # fmt: skip
        self.process = subprocess.Popen(  # noqa: S603
            command,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        )
        threading.Thread(target=self._forward, daemon=True).start()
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

    def _forward(self) -> None:
        for line in self.process.stdout or ():
            sys.stderr.write(_redact(line))

    def url(self, path: str, query: Mapping[str, Any] | None = None) -> str:
        suffix = f"?{urllib.parse.urlencode(query)}" if query else ""
        return f"http://127.0.0.1:{self.port}{path}{suffix}"

    def stop(self) -> None:
        self.process.terminate()
        try:
            self.process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.process.kill()


# --- the lists ------------------------------------------------------------------------------------

type Selections = dict[str, dict[str, Any]]


@dataclass(frozen=True)
class Page:
    """One request that is timed."""

    path: str
    query: dict[str, Any]
    named: bool  # the answer shows resources: it is also timed with pseudonyms


def _query(selection: Mapping[str, Any], limit: int, cursor: str | None = None) -> dict[str, Any]:
    """A selection by the field names of the API's parameters, as the query string writes it."""
    aliases = {"with_resource": "with", "from_number": "from"}
    found: dict[str, Any] = {
        aliases.get(name, name): str(value).lower() if isinstance(value, bool) else value
        for name, value in selection.items()
    }
    found["limit"] = limit
    if cursor is not None:
        found["cursor"] = cursor
    return found


def _one(url: str, statement: str, **values: Any) -> Any:
    rows = _sql(url, statement, **values)
    return rows[0] if rows else None


def _case_selections(url: str, result_id: uuid.UUID) -> Selections:
    """Every narrowing of the cases of an analysis, with the values that say the most: the most
    and the least frequent resource, and those most often returned to."""
    by_number = "SELECT number FROM organization_resource WHERE result_id = :r ORDER BY "
    top = _one(url, by_number + "steps DESC, number LIMIT 1", r=result_id)[0]
    least = _one(url, by_number + "steps, number LIMIT 1", r=result_id)[0]
    returned = _one(url, by_number + "cases_returned_to DESC, number LIMIT 1", r=result_id)[0]
    may = _one(url, by_number + "cases_may_return_to DESC, number LIMIT 1", r=result_id)[0]
    case_id = _one(
        url,
        "SELECT case_id FROM organization_case WHERE result_id = :r"
        " ORDER BY handovers DESC, case_id LIMIT 1",
        r=result_id,
    )[0]
    found: Selections = {"cases": {}, "cases.by_id": {"case_id": case_id}}
    for value in ("returns", "order_not_recorded", "none", "no_resource", "without_steps"):
        found[f"cases.returns_{value}"] = {"returns": value}
    found["cases.resource_most"] = {"resource": top}
    found["cases.resource_least"] = {"resource": least}
    partner = _one(
        url,
        "SELECT CASE WHEN a = :top THEN b ELSE a END FROM organization_pair"
        " WHERE result_id = :r AND (a = :top OR b = :top) ORDER BY cases DESC, a, b LIMIT 1",
        r=result_id,
        top=top,
    )
    if partner is not None:
        found["cases.resource_with"] = {"resource": top, "with_resource": partner[0]}
    found["cases.returned_to"] = {"returned_to": returned}
    found["cases.may_return_to"] = {"may_return_to": may}
    for value in ("handover", "same_resource", "resource_not_recorded", "order_not_recorded"):
        found[f"cases.pair_class_{value}"] = {"pair_class": value}
    for flag in (True, False):
        found[f"cases.unattributed_step_{flag}"] = {"unattributed_step": flag}
        found[f"cases.other_events_{flag}"] = {"other_events": flag}
    return found


def _handover_selections(url: str, result_id: uuid.UUID) -> Selections:
    """The handovers of a case, of a pair, and those that the most and the least frequent
    resource gives and receives."""
    by_number = "SELECT number FROM organization_resource WHERE result_id = :r ORDER BY "
    top = _one(url, by_number + "steps DESC, number LIMIT 1", r=result_id)[0]
    least = _one(url, by_number + "steps, number LIMIT 1", r=result_id)[0]
    case_id = _one(
        url,
        "SELECT case_id FROM organization_case WHERE result_id = :r"
        " ORDER BY handovers DESC, case_id LIMIT 1",
        r=result_id,
    )[0]
    found: Selections = {
        "handovers.of_case": {"case_id": case_id},
        "handovers.from_most": {"from_number": top},
        "handovers.to_most": {"to": top},
        "handovers.from_least": {"from_number": least},
        "handovers.to_least": {"to": least},
    }
    pair = _one(
        url,
        "SELECT a, b, handovers_ab, handovers_ba FROM organization_pair WHERE result_id = :r"
        " ORDER BY handovers DESC, a, b LIMIT 1",
        r=result_id,
    )
    if pair is not None:
        a, b, forward, backward = pair
        ends = (a, b) if forward >= backward else (b, a)
        found["handovers.of_pair"] = {"from_number": ends[0], "to": ends[1]}
    return found


def _sla_selections(url: str, result_id: uuid.UUID) -> Selections:
    case_id = _one(
        url,
        "SELECT case_id FROM sla_case WHERE result_id = :r ORDER BY case_id LIMIT 1",
        r=result_id,
    )[0]
    found: Selections = {"sla_cases": {}, "sla_cases.by_id": {"case_id": case_id}}
    for value in ("met", "breached", "open", "undetermined", "not_applicable", "no_start"):
        found[f"sla_cases.verdict_{value}"] = {"verdict": value}
    for value in (
        "end_recorded",
        "end_not_recorded",
        "order",
        "attribute",
        "other_value",
        "attribute_not_recorded",
    ):
        found[f"sla_cases.detail_{value}"] = {"detail": value}
    for value in ("yes", "no", "not_recorded"):
        found[f"sla_cases.applies_{value}"] = {"applies": value}
    for flag in (True, False):
        found[f"sla_cases.attribute_changed_{flag}"] = {"attribute_changed": flag}
    return found


def _handover_fields(selection: Mapping[str, Any]) -> dict[str, Any]:
    """The service's names of the members of a selection of handovers."""
    names = {"to": "to_number"}
    return {names.get(name, name): value for name, value in selection.items()}


class _Middles:
    """The cursor at the middle of a list, as the API itself would have issued it there."""

    def __init__(self, url: str, analysis: uuid.UUID, evaluation: uuid.UUID) -> None:
        from sqlalchemy import create_engine  # noqa: PLC0415

        self.engine = create_engine(url, hide_parameters=True)
        self.analysis, self.evaluation = analysis, evaluation

    def cursor(self, scope: str, keys: Any) -> str | None:
        """``keys`` selects the cursor's columns in the list's order; None for a short list."""
        from sqlalchemy import func, select  # noqa: PLC0415

        from pulse.pagination import encode_cursor  # noqa: PLC0415

        with self.engine.connect() as connection:
            count = connection.scalar(select(func.count()).select_from(keys.subquery())) or 0
            if count < 2:
                return None
            row = connection.execute(keys.offset(count // 2 - 1).limit(1)).one()
        return encode_cursor(list(row), scope=scope)

    def cases(self, selection: Mapping[str, Any]) -> str | None:
        from sqlalchemy import select  # noqa: PLC0415

        from pulse.modules.organization import api, service  # noqa: PLC0415
        from pulse.modules.organization.models import OrganizationCase  # noqa: PLC0415
        from pulse.pagination import cursor_scope  # noqa: PLC0415

        scope = cursor_scope(
            "organization-cases/1", self.analysis, *astuple(api.CaseParameters(**selection))
        )
        keys = (
            select(OrganizationCase.case_id)
            .where(
                OrganizationCase.result_id == self.analysis,
                *service._case_conditions(service.CaseSelection(**selection)),
            )
            .order_by(OrganizationCase.case_id)
        )
        return self.cursor(scope, keys)

    def handovers(self, selection: Mapping[str, Any]) -> str | None:
        from sqlalchemy import select  # noqa: PLC0415

        from pulse.modules.organization import api, service  # noqa: PLC0415
        from pulse.modules.organization.models import OrganizationHandover  # noqa: PLC0415
        from pulse.pagination import cursor_scope  # noqa: PLC0415

        parameters = api.HandoverParameters(**selection)
        scope = cursor_scope("organization-handovers/1", self.analysis, *astuple(parameters))
        fields = _handover_fields(selection)
        order = service._handover_order(service.HandoverSelection(**fields))
        columns = [getattr(OrganizationHandover, name) for name in order]
        wanted = [getattr(OrganizationHandover, name) == value for name, value in fields.items()]
        keys = (
            select(*columns)
            .where(OrganizationHandover.result_id == self.analysis, *wanted)
            .order_by(*columns)
        )
        return self.cursor(scope, keys)

    def sla_cases(self, selection: Mapping[str, Any]) -> str | None:
        from sqlalchemy import select  # noqa: PLC0415

        from pulse.modules.organization import api, service  # noqa: PLC0415
        from pulse.modules.organization.models import SlaCase  # noqa: PLC0415
        from pulse.pagination import cursor_scope  # noqa: PLC0415

        scope = cursor_scope(
            "sla-cases/1", self.evaluation, *astuple(api.SlaCaseParameters(**selection))
        )
        wanted = [
            getattr(SlaCase, name) == value
            for name, value in selection.items()
            if name != "applies"
        ]
        if "applies" in selection:
            wanted.append(service._applies(selection["applies"]))
        keys = (
            select(SlaCase.case_id)
            .where(SlaCase.result_id == self.evaluation, *wanted)
            .order_by(SlaCase.case_id)
        )
        return self.cursor(scope, keys)

    def pairs(self, selection: Mapping[str, Any]) -> str | None:
        from sqlalchemy import or_, select  # noqa: PLC0415

        from pulse.modules.organization import api  # noqa: PLC0415
        from pulse.modules.organization.models import OrganizationPair as Pair  # noqa: PLC0415
        from pulse.pagination import cursor_scope  # noqa: PLC0415

        parameters = api.PairParameters(**selection)
        scope = cursor_scope("organization-pairs/1", self.analysis, *astuple(parameters))
        wanted = [Pair.result_id == self.analysis]
        if parameters.resource is not None:
            wanted.append(or_(Pair.a == parameters.resource, Pair.b == parameters.resource))
        if parameters.handovers is not None:
            wanted.append(Pair.handovers > 0 if parameters.handovers else Pair.handovers == 0)
        keys = (
            select(Pair.handovers, Pair.cases, Pair.a, Pair.b)
            .where(*wanted)
            .order_by(Pair.handovers.desc(), Pair.cases.desc(), Pair.a, Pair.b)
        )
        return self.cursor(scope, keys)

    def resources(self) -> str | None:
        from sqlalchemy import select  # noqa: PLC0415

        from pulse.modules.organization.models import OrganizationResource  # noqa: PLC0415
        from pulse.pagination import cursor_scope  # noqa: PLC0415

        scope = cursor_scope("organization-resources/1", self.analysis, None)
        keys = (
            select(OrganizationResource.steps, OrganizationResource.number)
            .where(OrganizationResource.result_id == self.analysis)
            .order_by(OrganizationResource.steps.desc(), OrganizationResource.number)
        )
        return self.cursor(scope, keys)


@dataclass(frozen=True)
class Subject:
    """What the lists of one dataset are asked about."""

    dataset_id: uuid.UUID
    analysis: uuid.UUID
    evaluation: uuid.UUID
    case_id: str
    older: tuple[str, str] | None  # the model and the analytics result of the older operations
    largest: bool  # also the pages of 500 rows, for the bound on an answer


def _pages(url: str, subject: Subject) -> dict[str, Page]:
    """The first and, where the list has two rows, the middle page of every list."""
    analysis = f"/api/v1/organization-results/{subject.analysis}"
    evaluation = f"/api/v1/sla-results/{subject.evaluation}"
    dataset = f"/api/v1/datasets/{subject.dataset_id}"
    pages: dict[str, Page] = {}
    middles = _Middles(url, subject.analysis, subject.evaluation)

    def add(
        name: str,
        path: str,
        selection: Mapping[str, Any],
        named: bool,
        cursor: str | None = None,
        rows: int = PAGE_SIZE,
    ) -> None:
        pages[f"{name}.first"] = Page(path, _query(selection, rows), named)
        if cursor is not None:
            pages[f"{name}.middle"] = Page(path, _query(selection, rows, cursor), named)
        # The lists of a result by resource or by case take up to 500 rows.
        if subject.largest and "-results/" in path and not path.endswith("/pairs"):
            pages[f"{name}.largest"] = Page(path, _query(selection, LARGEST_PAGE), named)

    add("events", f"{dataset}/events", {}, True)
    add("events.by_case", f"{dataset}/events", {"case_id": subject.case_id}, True)
    add("analyses", f"{dataset}/organization", {}, False, rows=100)
    add("evaluations", f"{dataset}/sla", {}, False, rows=100)
    add("rules", "/api/v1/sla-rules", {}, False, rows=100)
    add("resources", f"{analysis}/resources", {}, True, middles.resources())
    add("resources.by_number", f"{analysis}/resources", {"number": 1}, True)
    top = _one(
        url,
        "SELECT number FROM organization_resource WHERE result_id = :r"
        " ORDER BY steps DESC, number LIMIT 1",
        r=subject.analysis,
    )[0]
    for name, selection in {
        "pairs": {},
        "pairs.resource_most": {"resource": top},
        "pairs.with_handovers": {"handovers": True},
        "pairs.without_handovers": {"handovers": False},
    }.items():
        add(name, f"{analysis}/pairs", selection, True, middles.pairs(selection))
    for name, selection in _case_selections(url, subject.analysis).items():
        add(name, f"{analysis}/cases", selection, True, middles.cases(selection))
    for name, selection in _handover_selections(url, subject.analysis).items():
        add(name, f"{analysis}/handovers", selection, True, middles.handovers(selection))
    for name, selection in _sla_selections(url, subject.evaluation).items():
        add(name, f"{evaluation}/cases", selection, False, middles.sla_cases(selection))
    middles.engine.dispose()
    return pages


def _older_pages(server: _Server, model_id: str, result_id: str) -> dict[str, Page]:
    """The first page of the four older operations that show a resource."""

    def items(path: str) -> list[Any]:
        status, content, _spent = _http(server.url(path, {"limit": LARGEST_PAGE}))
        if status != 200:
            msg = f"{path} answered {status}"
            raise RuntimeError(msg)
        found: list[Any] = json.loads(content)["items"]
        return found

    model = f"/api/v1/models/{model_id}"
    result = f"/api/v1/analytics/{result_id}"
    node = next(
        item["id"]
        for item in items(f"{model}/activities")
        if (item["activity"], item["lifecycle"]) == ("Pick goods", "complete")
    )
    edge = items(f"{model}/transitions")[0]["id"]
    query = {"limit": PAGE_SIZE}
    paths = {
        "older.activity_events": f"{model}/activities/{node}/events",
        "older.transition_pairs": f"{model}/transitions/{edge}/pairs",
        "older.executions": f"{result}/activities/{node}/executions",
        "older.elapsed_pairs": f"{result}/transitions/{edge}/pairs",
    }
    return {f"{name}.first": Page(path, query, True) for name, path in paths.items()}


def _timed_pages(server: _Server, pages: Mapping[str, Page]) -> dict[str, Any]:
    """Each request several times. A page that does not answer 200, one stopped by the statement
    timeout among them, is recorded with its status, and the run goes on."""
    found: dict[str, Any] = {}
    for name, page in pages.items():
        answers = [_http(server.url(page.path, page.query)) for _ in range(PAGE_REQUESTS)]
        status, content, _spent = answers[-1]
        latencies = [spent for _status, _content, spent in answers]
        rows = json.loads(content).get("items", []) if status == 200 else []
        sizes = [
            len(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode()) for row in rows
        ]
        found[name] = {
            "median_ms": round(statistics.median(latencies), 1),
            "samples_ms": [round(value, 1) for value in latencies],
            "status": max(answer[0] for answer in answers),
            "items": len(rows),
            "bytes": len(content),
            "largest_row_bytes": max(sizes, default=0),
        }
    return found


def _time_both(url: str, work: Path, subject: Subject) -> dict[str, Any]:
    """The pages of one run, with the names recorded and then pseudonymised."""
    pages = _pages(url, subject)
    found: dict[str, Any] = {}
    for mode in ("recorded", "pseudonymised"):
        server = _Server(url, work, mode == "pseudonymised")
        try:
            listed = dict(pages)
            if subject.older is not None:
                listed |= _older_pages(server, *subject.older)
            if mode == "pseudonymised":
                listed = {name: page for name, page in listed.items() if page.named}
            found[mode] = _timed_pages(server, listed)
            first = pages["resources.first"]
            _status, content, _spent = _http(server.url(first.path, first.query))
            label = json.loads(content)["items"][0]["resource"]["label"]
            found[f"{mode}_confirmed"] = label.startswith("R-") == (mode == "pseudonymised")
        finally:
            server.stop()
    return found


def _plans(url: str, work: Path, subject: Subject) -> dict[str, Any]:
    """EXPLAIN (ANALYZE, BUFFERS) of the first page's statement, as the service sends it, for
    every narrowing of the two case lists and of the handovers."""
    from sqlalchemy import create_engine  # noqa: PLC0415

    from pulse.modules.organization import service  # noqa: PLC0415

    def heard_in(table: str, found: list[tuple[str, Any]]) -> Callable[..., None]:
        def heard(*arguments: Any) -> None:
            statement, parameters = arguments[2], arguments[3]
            if re.search(rf"FROM {table}\b", statement) and "LIMIT" in statement:
                found.append((statement, parameters))

        return heard

    def sent(table: str, call: Callable[[Any, Any], Awaitable[Any]]) -> tuple[str, Any]:
        found: list[tuple[str, Any]] = []
        asyncio.run(_in_session(url, work, call, heard_in(table, found)))
        return found[-1]

    def listing(method: Any, result_id: uuid.UUID, selection: Any) -> Callable[..., Any]:
        async def call(session: Any, settings: Any) -> Any:
            return await method(
                session,
                result_id,
                selection,
                after=None,
                limit=PAGE_SIZE,
                timeout_ms=settings.provenance_timeout_ms,
            )

        return call

    statements: dict[str, tuple[str, Any]] = {}
    for name, selection in _case_selections(url, subject.analysis).items():
        chosen: Any = service.CaseSelection(**selection)
        call = listing(service.list_cases, subject.analysis, chosen)
        statements[name] = sent("organization_case", call)
    for name, selection in _handover_selections(url, subject.analysis).items():
        chosen = service.HandoverSelection(**_handover_fields(selection))
        call = listing(service.list_handovers, subject.analysis, chosen)
        statements[name] = sent("organization_handover", call)
    for name, selection in _sla_selections(url, subject.evaluation).items():
        chosen = service.SlaCaseSelection(**selection)
        call = listing(service.list_sla_cases, subject.evaluation, chosen)
        statements[name] = sent("sla_case", call)

    engine = create_engine(url, hide_parameters=True)
    plans: dict[str, Any] = {}
    with engine.connect() as connection:
        for name, (statement, parameters) in statements.items():
            rows = connection.exec_driver_sql(f"EXPLAIN (ANALYZE, BUFFERS) {statement}", parameters)
            # "Sort Key:" and its like read as a secret to a scanner.
            lines = [str(row[0]).replace("Key:", "by:")[:400] for row in rows]
            timing = [re.search(r"Execution Time: ([\d.]+) ms", line) for line in lines]
            spent = next((float(found.group(1)) for found in timing if found), None)
            plans[name] = {"execution_ms": spent, "plan": lines}
    engine.dispose()
    return plans


# --- one run of a dataset -------------------------------------------------------------------------


def _result_row(url: str, table: str, result_id: uuid.UUID) -> dict[str, Any]:
    """The stored result without what identifies it for a request: its counts and checksum."""
    from sqlalchemy import MetaData, Table, create_engine, select  # noqa: PLC0415

    engine = create_engine(url, hide_parameters=True)
    stored = Table(table, MetaData(), autoload_with=engine)
    left_out = {
        "id",
        "cache_key",
        "dataset_fingerprint",
        "dataset_id",
        "rule_id",
        "created_at",
        "config",
        "library_versions",
    }
    columns = [column for column in stored.c if column.name not in left_out]
    with engine.connect() as connection:
        row = connection.execute(select(*columns).where(stored.c.id == result_id)).one()
    engine.dispose()
    return dict(row._mapping)


def _sizes(url: str, tables: tuple[str, ...]) -> dict[str, Any]:
    """The rows and the bytes of each table and each of its indexes, from the catalog."""
    found: dict[str, Any] = {}
    for table in tables:
        heap, indexes, total = _sql(
            url,
            "SELECT pg_relation_size(to_regclass(:t)), pg_indexes_size(to_regclass(:t)),"
            " pg_total_relation_size(to_regclass(:t))",
            t=table,
        )[0]
        each = _sql(
            url,
            "SELECT indexrelid::regclass::text, pg_relation_size(indexrelid) FROM pg_index"
            " WHERE indrelid = to_regclass(:t) ORDER BY 1",
            t=table,
        )
        found[table] = {
            "rows": _sql(url, f"SELECT count(*) FROM {table}")[0][0],  # noqa: S608  # our names
            "heap": heap,
            "indexes": indexes,
            "total": total,
            # An index on the identity of a computation is named for it, and nothing that the
            # script writes holds that word.
            "index_bytes": [[name.replace("cache_key", "identity"), size] for name, size in each],
        }
    return found


def _completed(run: Mapping[str, Any], what: str) -> None:
    if run["outcome"] != "completed":
        msg = f"the {what} ended as {run['outcome']} ({run['error']})"
        raise RuntimeError(msg)


@dataclass(frozen=True)
class Dataset:
    """An imported log in a throwaway database, and how its attempts are run."""

    url: str
    work: Path
    dataset_id: uuid.UUID
    rule_id: uuid.UUID | None  # None: no evaluation
    older: tuple[str, str] | None
    settings: dict[str, int]
    largest: bool


def _one_run(data: Dataset) -> dict[str, Any]:
    url, work = data.url, data.work
    load_before = list(os.getloadavg())
    analysis = _request_analysis(url, work, data.dataset_id)
    common = {"kind": "attempt", "work": str(work), "settings": data.settings}
    run: dict[str, Any] = {
        "analysis": _child({**common, "job_id": str(analysis.job_id)}, url=url),
        "analysis_request_ms": analysis.request_ms,
    }
    _completed(run["analysis"], "analysis")
    evaluation = None
    if data.rule_id is not None:
        evaluation = _request_evaluation(url, work, data.dataset_id, data.rule_id)
        run["evaluation"] = _child({**common, "job_id": str(evaluation.job_id)}, url=url)
        run["evaluation_request_ms"] = evaluation.request_ms
        _completed(run["evaluation"], "evaluation")
    run["load_before_after"] = [load_before, list(os.getloadavg())]
    tables = ANALYSIS_TABLES + (EVALUATION_TABLES if evaluation else ())
    _sql(url, f"ANALYZE {', '.join(tables)}", autocommit=True)
    run["storage"] = _sizes(url, tables)
    run["result"] = _result_row(url, "organization_result", analysis.result_id)
    if evaluation is not None:
        run["evaluation_result"] = _result_row(url, "sla_result", evaluation.result_id)
        case_id = _one(
            url,
            "SELECT case_id FROM sla_case WHERE result_id = :r ORDER BY case_id LIMIT 1",
            r=evaluation.result_id,
        )[0]
        subject = Subject(
            data.dataset_id,
            analysis.result_id,
            evaluation.result_id,
            case_id,
            data.older,
            data.largest,
        )
        run["pages"] = _time_both(url, work, subject)
        run["_subject"] = subject
    return run


def _series(data: Dataset, runs: int, label: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for number in range(runs):
        _empty(data.url)
        run = _one_run(data)
        stages = run["analysis"]["stages_ms"]
        _say(
            f"  {label} run {number + 1}: analysis {stages['end_to_end_ms']} ms,"
            f" {run['analysis']['peak_rss_mib']} MiB"
        )
        found.append(run)
    return found


def _end_to_end(run: Mapping[str, Any], kind: str) -> float:
    return float(run[kind]["stages_ms"]["end_to_end_ms"])


def _unstable(runs: list[dict[str, Any]]) -> bool:
    times = [_end_to_end(run, "analysis") for run in runs]
    return max(times) > STABILITY_FACTOR * statistics.median(times)


def _measured(data: Dataset, runs: int) -> dict[str, Any]:
    """The series of a dataset, and what they say. The plans follow the last run."""
    series = [_series(data, runs, "series 1")]
    if _unstable(series[0]):
        _say("  repeating the series")
        series.append(_series(data, runs, "series 2"))
    counting = series[-1]
    everything = [run for each in series for run in each]
    kinds = ["analysis"] + (["evaluation"] if data.rule_id is not None else [])
    found: dict[str, Any] = {"series_count": len(series)}
    for kind, row, tables in (
        ("analysis", "result", ANALYSIS_TABLES),
        ("evaluation", "evaluation_result", EVALUATION_TABLES),
    ):
        if kind not in kinds:
            continue
        times = [_end_to_end(run, kind) for run in counting]
        found[kind] = {
            "end_to_end_ms": statistics.median(times),
            "runs_ms": times,
            "peak_rss_mib": max(run[kind]["peak_rss_mib"] for run in everything),
            "stored_bytes": max(
                sum(run["storage"][table]["total"] for table in tables) for run in counting
            ),
            "checksums": sorted({run[row]["checksum"] for run in everything}),
        }
    subject = counting[-1].get("_subject")
    if subject is not None:
        found["pages"] = {
            mode: _page_summary([run["pages"][mode] for run in counting])
            for mode in ("recorded", "pseudonymised")
        }
        found["modes_confirmed"] = all(
            run["pages"][f"{mode}_confirmed"]
            for run in everything
            for mode in ("recorded", "pseudonymised")
        )
        found["plans"] = _plans(data.url, data.work, subject)
    found["runs"] = [
        [{k: v for k, v in run.items() if k not in ("_subject", "pages")} for run in each]
        for each in series
    ]
    return found


def _page_summary(runs: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        name: {
            "median_ms": statistics.median([run[name]["median_ms"] for run in runs]),
            "by_run_ms": [run[name]["median_ms"] for run in runs],
            "status": max(run[name]["status"] for run in runs),
            "items": runs[-1][name]["items"],
            "bytes": max(run[name]["bytes"] for run in runs),
            "largest_row_bytes": max(run[name]["largest_row_bytes"] for run in runs),
        }
        for name in runs[0]
    }


# --- the sections ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Options:
    work: Path
    trial: bool
    events: int | None

    @property
    def runs(self) -> int:
        return TRIAL_RUNS if self.trial else RUNS


def _generated_log(options: Options, request: dict[str, Any], name: str) -> tuple[Path, Any]:
    source = options.work / f"log-{name}-{datetime.now(UTC):%Y%m%dT%H%M%S}.csv"
    _say(f"{name}: generating")
    log = _child({"kind": "log", "path": str(source), **request})
    return source, log


def _measure_log(name: str, options: Options) -> dict[str, Any]:
    spec = LOGS[name]
    events = (options.events or TRIAL_EVENTS) if options.trial else EVENTS
    request = {"shape": spec.scenario, "dates_only": spec.dates_only, "events": events}
    source, log = _generated_log(options, request, name)
    try:
        with _throwaway(options.work) as (database, url):
            _say(f"{name}: database {database}; importing")
            dataset_id = _import_log(
                url, options.work, source, ATTRIBUTES[spec.scenario], spec.dates_only
            )
            rule_id = _import_rule(url, options.work, RULES[spec.scenario])
            older = _request_older(url, options.work, dataset_id) if spec.existing else None
            data = Dataset(url, options.work, dataset_id, rule_id, older, {}, False)
            found = _measured(data, options.runs)
            found["log"] = log
            found["events_wanted"] = events
            return found
    finally:
        source.unlink(missing_ok=True)


def _refused(data: Dataset, runs: int) -> list[dict[str, Any]]:
    """Attempts that a limit should refuse, and what each left behind."""
    found = []
    for _ in range(runs):
        requested = _request_analysis(data.url, data.work, data.dataset_id)
        run = _child(
            {
                "kind": "attempt",
                "work": str(data.work),
                "job_id": str(requested.job_id),
                "settings": data.settings,
            },
            url=data.url,
        )
        rows = sum(
            _sql(data.url, f"SELECT count(*) FROM {table}")[0][0]  # noqa: S608  # our names
            for table in ANALYSIS_TABLES
        )
        run["to_refusal_ms"] = round(requested.request_ms + run["attempt_ms"], 1)
        run["rows_left"] = rows
        found.append(run)
    return found


def _measure_limits(options: Options) -> dict[str, Any]:
    resources = TRIAL_MAX_RESOURCES if options.trial else MAX_RESOURCES
    pairs = TRIAL_MAX_PAIRS if options.trial else MAX_PAIRS
    settings = {"organization_max_resources": resources, "organization_max_pairs": pairs}
    expected = {
        "resource": ("too_many_resources", resources),
        "pair": ("too_many_resource_pairs", pairs),
        "summed": ("too_many_resource_pairs", PAIRS_OVER_CASES * pairs),
    }
    found: dict[str, Any] = {"resources": resources, "pairs": pairs, "refusals": {}}
    for variant in ("exact", *expected):
        request = {"shape": "limit", "variant": variant, "resources": resources, "pairs": pairs}
        source, log = _generated_log(options, request, f"limit-{variant}")
        try:
            with _throwaway(options.work) as (database, url):
                _say(f"limit-{variant}: database {database}; importing")
                dataset_id = _import_log(url, options.work, source, [], False)
                rule = None
                if variant == "exact":
                    rule = _import_rule(url, options.work, RULES["long-names"])
                data = Dataset(url, options.work, dataset_id, rule, None, settings, False)
                if variant == "exact":
                    found["exact"] = _measured(data, options.runs) | {"log": log}
                else:
                    code, limit = expected[variant]
                    found["refusals"][variant] = {
                        "log": log,
                        "expected_code": code,
                        "limit": limit,
                        "runs": _refused(data, options.runs),
                    }
        finally:
            source.unlink(missing_ok=True)
    return found


def _measure_long_names(options: Options) -> dict[str, Any]:
    events = TRIAL_LONG_EVENTS if options.trial else LONG_EVENTS
    source, log = _generated_log(options, {"shape": "long-names", "events": events}, "long-names")
    try:
        with _throwaway(options.work) as (database, url):
            _say(f"long-names: database {database}; importing")
            dataset_id = _import_log(url, options.work, source, [], False)
            rule_id = _import_rule(url, options.work, RULES["long-names"])
            data = Dataset(url, options.work, dataset_id, rule_id, None, {}, True)
            return _measured(data, options.runs) | {"log": log}
    finally:
        source.unlink(missing_ok=True)


@dataclass(frozen=True)
class Document:
    name: str
    body: bytes
    status: int
    reason: str | None = None  # the rule of the refusal, or the problem's code


def _documents() -> list[Document]:
    """A rule at each limit of the budgets' section 2, accepted, and one above it, refused."""

    def rule(**changes: Any) -> bytes:
        document = _rule("Benchmark", [], "A", "B", 60) | changes
        return _rule_bytes(document)

    def conditions(count: int, values: int, length: int = 1) -> list[dict[str, Any]]:
        return [
            {
                "attribute": f"a{number}",
                "values": [f"{value:02d}".ljust(length, "v") for value in range(values)],
            }
            for number in range(count)
        ]

    def padded(length: int) -> bytes:
        body = rule()
        return body + b" " * (length - len(body))

    def one(attribute: str, value: str) -> list[dict[str, Any]]:
        return [{"attribute": attribute, "values": [value]}]

    accepted = {
        "bytes at 16384": padded(16_384),
        "4 conditions": rule(applies_to=conditions(4, 1)),
        "50 values": rule(applies_to=conditions(1, 50)),
        "name of 200": rule(name="n" * 200),
        "attribute of 255": rule(applies_to=one("a" * 255, "v")),
        "activity of 4096": rule(start={"activity": "n" * 4096}),
        "value of 4096": rule(applies_to=one("a", "v" * 4096)),
        "within 315360000": rule(within_seconds=315_360_000),
        "within 1": rule(within_seconds=1),
        "4 conditions of 50 values": rule(
            name="n" * 200, applies_to=conditions(4, 50, 40), within_seconds=315_360_000
        ),
    }
    refused = {
        "5 conditions": (rule(applies_to=conditions(5, 1)), "too_many_conditions"),
        "51 values": (rule(applies_to=conditions(1, 51)), "too_many_values"),
        "name of 201": (rule(name="n" * 201), "invalid_name"),
        "attribute of 256": (rule(applies_to=one("a" * 256, "v")), "invalid_name"),
        "activity of 4097": (rule(start={"activity": "n" * 4097}), "invalid_name"),
        "value of 4097": (rule(applies_to=one("a", "v" * 4097)), "invalid_name"),
        "within 315360001": (rule(within_seconds=315_360_001), "invalid_limit"),
        "within 0": (rule(within_seconds=0), "invalid_limit"),
        "brackets at the byte limit": (b"[" * 16_384, "not_json"),
    }
    return [
        *(Document(name, body, 201) for name, body in accepted.items()),
        *(Document(name, body, 422, reason) for name, (body, reason) in refused.items()),
        Document("bytes: one over", padded(16_385), 413, "body-too-large"),
    ]


def _import_once(server: _Server, body: bytes) -> dict[str, Any]:
    """One import, with a list of rules asked for again and again while it runs."""
    answer: list[tuple[int, bytes, float]] = []
    thread = threading.Thread(
        target=lambda: answer.append(_http(server.url("/api/v1/sla-rules"), "POST", body))
    )
    during: list[float] = []
    other = server.url("/api/v1/sla-rules", {"limit": 1})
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
        deleted = _http(server.url(f"/api/v1/sla-rules/{found['id']}"), "DELETE")[0]
        if deleted != 204:
            msg = f"the deletion of an imported rule answered {deleted}"
            raise RuntimeError(msg)
    reason = None
    if status == 422:
        reason = found.get("rule")
    elif status >= 400:  # a problem names its code in its type: urn:pulse:problem:<code>
        reason = str(found.get("type", "")).rpartition(":")[2] or None
    return {
        "status": status,
        "reason": reason,
        "ms": round(spent, 1),
        "other_ms": [round(value, 1) for value in during],
    }


def _measure_import(options: Options) -> dict[str, Any]:
    with _throwaway(options.work) as (database, url):
        _say(f"import: database {database}")
        server = _Server(url, options.work, False)
        try:
            other = server.url("/api/v1/sla-rules", {"limit": 1})
            idle = [_http(other)[2] for _ in range(IDLE_REQUESTS)]
            documents = [
                {
                    "name": document.name,
                    "bytes": len(document.body),
                    "expected_status": document.status,
                    "expected_reason": document.reason,
                    "runs": [_import_once(server, document.body) for _ in range(options.runs)],
                }
                for document in _documents()
            ]
        finally:
            server.stop()
    return {
        "idle_median_ms": round(statistics.median(idle), 1),
        "idle_max_ms": round(max(idle), 1),
        "documents": documents,
    }


# --- what was found -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Target:
    measure: str
    what: str
    target: str
    measured: str
    status: str  # met, recorded (missed), material, not judged (trial)


def _judge(measure: str, what: str, value: float, limit: float, unit: str, rule: str) -> Target:
    """The rules of the budgets' section 4. ``rule`` is "derived", "chosen", "page", "other",
    "memory" or "storage"."""
    status = "met"
    if value > limit:
        if rule in ("memory", "other"):
            status = "material"
        elif rule == "chosen" or (rule in ("derived", "page") and value <= 1.1 * limit):
            status = "recorded"
        elif rule == "storage":
            status = "recorded (section 4 names no rule for it: for the owner)"
        else:
            status = "material"
    return Target(measure, what, f"<= {limit:g} {unit} ({rule})", f"{value:g} {unit}", status)


def _page_targets(what: str, found: Mapping[str, Any]) -> list[Target]:
    targets = []
    for mode, pages in found.get("pages", {}).items():
        firsts = {n: p["median_ms"] for n, p in pages.items() if n.endswith(".first")}
        slowest = max(firsts, key=lambda name: firsts[name])
        targets.append(
            _judge(
                f"first page, {mode}, slowest: {slowest}",
                what,
                firsts[slowest],
                FIRST_PAGE_MS,
                "ms",
                "page",
            )
        )
    return targets


def _computation_targets(
    what: str, found: Mapping[str, Any], kind: str, seconds: float, rule: str, mb: float | None
) -> list[Target]:
    measured = found[kind]
    targets = [
        _judge(
            f"{kind}, end to end",
            what,
            round(measured["end_to_end_ms"] / 1000, 2),
            seconds,
            "s",
            rule,
        ),
        _judge(
            f"{kind}, peak memory",
            what,
            round(measured["peak_rss_mib"] / 1024, 3),
            1.0,
            "GiB",
            "memory",
        ),
    ]
    if mb is not None:
        stored = round(measured["stored_bytes"] / MB, 1)
        targets.append(_judge(f"{kind}, stored", what, stored, mb, "MB", "storage"))
    return targets


def _import_targets(found: Mapping[str, Any]) -> list[Target]:
    targets = []
    for label, status in (("accepted", 201), ("refused", None)):
        chosen = [d for d in found["documents"] if (d["expected_status"] == 201) is (status == 201)]
        medians = {d["name"]: statistics.median(r["ms"] for r in d["runs"]) for d in chosen}
        slowest = max(medians, key=lambda name: medians[name])
        targets.append(
            _judge(f"import, slowest {label}", slowest, medians[slowest], IMPORT_MS, "ms", "chosen")
        )
    during = [
        (max(run["other_ms"]), d["name"])
        for d in found["documents"]
        for run in d["runs"]
        if run["other_ms"]
    ]
    if during:
        value, name = max(during)
        targets.append(
            _judge("another request during an import", name, value, OTHER_REQUEST_MS, "ms", "other")
        )
    return targets


def _targets(sections: Mapping[str, Any], trial: bool) -> list[Target]:
    targets: list[Target] = []
    for name, spec in LOGS.items():
        found = sections.get(f"log:{name}")
        if not found or "error" in found:
            continue
        targets += _computation_targets(
            name, found, "analysis", spec.analysis_seconds, "derived", spec.analysis_mb
        )
        targets += _computation_targets(
            name, found, "evaluation", EVALUATION_SECONDS, "derived", spec.evaluation_mb
        )
        targets += _page_targets(name, found)
    limits = sections.get("limits")
    if limits and "error" not in limits:
        what = f"{limits['resources']} resources, {limits['pairs']} pairs"
        targets += _computation_targets(
            what, limits["exact"], "analysis", LIMIT_ANALYSIS_SECONDS, "chosen", None
        )
        targets += _page_targets(what, limits["exact"])
        for variant, refusal in limits["refusals"].items():
            peak = max(run["peak_rss_mib"] for run in refusal["runs"])
            targets.append(
                _judge(
                    "refusal, peak memory",
                    f"one over: {variant}",
                    round(peak / 1024, 3),
                    1.0,
                    "GiB",
                    "memory",
                )
            )
    long = sections.get("long-names")
    if long and "error" not in long:
        peak = max(long[kind]["peak_rss_mib"] for kind in ("analysis", "evaluation"))
        targets.append(
            _judge("peak memory", "long names", round(peak / 1024, 3), 1.0, "GiB", "memory")
        )
        targets += _page_targets("long names", long)
    imports = sections.get("import")
    if imports and "error" not in imports:
        targets += _import_targets(imports)
    if not trial:
        return targets
    return [Target(t.measure, t.what, t.target, t.measured, "not judged (trial)") for t in targets]


def _measurement_problems(key: str, found: Mapping[str, Any]) -> list[str]:
    """What is wrong in the measurement of a dataset, whatever its size."""
    problems = [
        f"{key}: the checksums of the {kind} differ between runs"
        for kind in ("analysis", "evaluation")
        if kind in found and len(found[kind]["checksums"]) != 1
    ]
    if not found.get("modes_confirmed", True):
        problems.append(f"{key}: a server did not show the names as it was set to")
    for mode, pages in found.get("pages", {}).items():
        for name, page in pages.items():
            if page["status"] != 200:
                problems.append(f"{key}: the {mode} page {name} answered {page['status']}")
            bounded = not name.startswith(("events", "older."))
            if bounded and page["bytes"] > MAX_PAGE_BYTES:
                problems.append(f"{key}: the {mode} page {name} is {page['bytes']} bytes")
    return problems


def _problems(sections: Mapping[str, Any]) -> list[str]:
    """What is not as it has to be for a measurement to mean anything."""
    problems: list[str] = []
    for key, found in sections.items():
        if "error" in found:
            problems.append(f"{key}: {found['error']}")
        elif key.startswith("log:"):
            problems += _measurement_problems(key, found)
            if found["log"]["events"] != found["events_wanted"]:
                problems.append(f"{key}: the log has {found['log']['events']} events")
        elif key == "long-names":
            problems += _measurement_problems(key, found)
        elif key == "limits":
            problems += _measurement_problems(key, found["exact"])
            problems += _refusal_problems(found["refusals"])
        else:
            problems += [
                f"import {document['name']}: answered {run['status']} {run['reason']}"
                for document in found["documents"]
                for run in document["runs"]
                if (run["status"], run["reason"])
                != (document["expected_status"], document["expected_reason"])
            ]
    return problems


def _refusal_problems(refusals: Mapping[str, Any]) -> list[str]:
    from pulse.modules.organization.pipeline import FAILURE_TEXTS  # noqa: PLC0415

    problems = []
    for variant, refusal in refusals.items():
        code, limit = refusal["expected_code"], refusal["limit"]
        wanted = ("failed", code, FAILURE_TEXTS[code].format(limit=limit), 1, 0)
        for run in refusal["runs"]:
            got = tuple(run[k] for k in ("outcome", "error", "detail", "attempts", "rows_left"))
            if got != wanted:
                problems.append(f"limits: one over ({variant}) ended as {got}, expected {wanted}")
    return problems


STATUS = {"FAILED": 1, "MATERIAL": 2, "INCOMPLETE": 3, "PASS": 0}


def _verdict(raw: Mapping[str, Any]) -> list[str]:
    sections = raw["sections"]
    words = ["FAILED"] if _problems(sections) else []
    if any(t.status == "material" for t in _targets(sections, raw["environment"]["trial"])):
        words.append("MATERIAL")
    if any(name not in sections for name in SECTIONS):
        words.append("INCOMPLETE")
    return words or ["PASS"]


# --- the report -----------------------------------------------------------------------------------


def _table(header: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return [*lines, ""]


def _measurement_report(found: Mapping[str, Any]) -> list[str]:
    lines = _table(
        ["Computation", "Runs, ms", "Median ms", "Peak MiB", "Stored MB", "Checksums"],
        [
            [
                kind,
                ", ".join(f"{value:g}" for value in found[kind]["runs_ms"]),
                found[kind]["end_to_end_ms"],
                found[kind]["peak_rss_mib"],
                round(found[kind]["stored_bytes"] / MB, 2),
                len(found[kind]["checksums"]),
            ]
            for kind in ("analysis", "evaluation")
            if kind in found
        ],
    )
    last = found["runs"][-1][-1]
    lines += _table(
        ["Table", "Rows", "Heap bytes", "Index bytes", "Total bytes"],
        [[n, t["rows"], t["heap"], t["indexes"], t["total"]] for n, t in last["storage"].items()],
    )
    if "pages" not in found:
        return lines
    recorded, pseudonymised = found["pages"]["recorded"], found["pages"]["pseudonymised"]
    rows = []
    for name, page in recorded.items():
        other = pseudonymised.get(name)
        difference = round(other["median_ms"] - page["median_ms"], 1) if other else ""
        rows.append(
            [
                name,
                page["median_ms"],
                other["median_ms"] if other else "",
                difference,
                page["items"],
                page["bytes"],
                page["largest_row_bytes"],
                page["status"],
            ]
        )
    header = ["Page", "Recorded ms", "Pseudonymised ms", "Difference ms", "Items", "Bytes"]
    lines += _table([*header, "Largest row", "Status"], rows)
    plans = []
    for name, plan in found["plans"].items():
        scans = [
            line.strip().removeprefix("->").strip().split("  (")[0]
            for line in plan["plan"]
            if "Scan" in line
        ]
        plans.append([name, plan["execution_ms"], "; ".join(scans)])
    lines += ["Plans of the first pages (the full text is in the raw file):", ""]
    return lines + _table(["List", "Execution ms", "Scans"], plans)


def _section_report(key: str, found: Mapping[str, Any]) -> list[str]:
    lines = [f"## {key}", ""]
    if "error" in found:
        return [*lines, f"Failed: {found['error']}", ""]
    if key == "import":
        lines += [
            f"The other request with no import running: median {found['idle_median_ms']} ms,"
            f" highest {found['idle_max_ms']} ms.",
            "",
        ]
        return lines + _table(
            ["Document", "Bytes", "Status", "Rule or code", "ms", "Other request, highest ms"],
            [
                [
                    d["name"],
                    d["bytes"],
                    d["runs"][-1]["status"],
                    d["runs"][-1]["reason"] or "",
                    statistics.median(r["ms"] for r in d["runs"]),
                    max((v for r in d["runs"] for v in r["other_ms"]), default=""),
                ]
                for d in found["documents"]
            ],
        )
    if key == "limits":
        lines += [f"At the limits: {found['resources']} resources, {found['pairs']} pairs.", ""]
        lines += [f"Log: {json.dumps(found['exact']['log'])}", ""]
        lines += _measurement_report(found["exact"])
        return lines + _table(
            ["One over", "Code", "Text", "Attempt", "To refusal ms", "Peak MiB", "Rows left"],
            [
                [
                    variant,
                    run["error"],
                    run["detail"],
                    run["attempts"],
                    run["to_refusal_ms"],
                    run["peak_rss_mib"],
                    run["rows_left"],
                ]
                for variant, refusal in found["refusals"].items()
                for run in refusal["runs"]
            ],
        )
    lines += [f"Log: {json.dumps(found['log'])}", ""]
    return lines + _measurement_report(found)


def _report(raw: Mapping[str, Any]) -> str:
    sections = raw["sections"]
    environment = raw["environment"]
    lines = ["# Organisational and SLA benchmarks (Phase 07)", ""]
    lines += [
        "Written by `scripts/benchmark_organization.py` from its own run. The counts of a resource"
        " are recorded steps and cases: no measure of productivity, utilisation or individual"
        " performance. Pseudonyms are not anonymity.",
        "",
        f"**Verdict of the run: {' and '.join(_verdict(raw))}.**",
        "",
        "## Environment",
        "",
    ]
    lines += _table(["", ""], [[name, value] for name, value in environment.items()])
    lines += ["## Failures of execution", ""]
    lines += [*([f"- {p}" for p in _problems(sections)] or ["None."]), ""]
    lines += ["## Against the targets", ""]
    lines += _table(
        ["Measure", "Of", "Target", "Measured", "Status"],
        [list(astuple(t)) for t in _targets(sections, environment["trial"])],
    )
    for key in SECTIONS:
        if key in sections:
            lines += _section_report(key, sections[key])
    missing = [name for name in SECTIONS if name not in sections]
    if missing:
        lines += ["## Not measured", "", *(f"- {name}" for name in missing), ""]
    return "\n".join(lines)


def _write(raw: Mapping[str, Any], work: Path, stem: str) -> None:
    text = _redact(json.dumps(raw, indent=1, default=str))
    (work / f"{stem}.json").write_text(text + "\n")
    (work / f"{stem}.md").write_text(_redact(_report(json.loads(text))))


# --- running --------------------------------------------------------------------------------------


def _read(path: str) -> str:
    try:
        return Path(path).read_text()
    except OSError:
        return ""


def _commit() -> str | None:
    """The commit, from git or, in the container, from PULSE_BENCH_COMMIT."""
    found = os.environ.get("PULSE_BENCH_COMMIT", "")
    git = shutil.which("git")
    if not found and git is not None:
        found = subprocess.run(  # noqa: S603
            [git, "rev-parse", "HEAD"], capture_output=True, text=True, check=False, cwd=REPOSITORY
        ).stdout.strip()
    return found if re.fullmatch(r"[0-9a-f]{7,40}", found) else None


def _free_gib(work: Path) -> float:
    """The smaller of the free space at the work folder and at ``/``."""
    work.mkdir(parents=True, exist_ok=True)
    return min(shutil.disk_usage(work).free, shutil.disk_usage("/").free) / GIB


def _require_space(work: Path, needed: float) -> None:
    free = _free_gib(work)
    if free < needed:
        msg = f"{free:.1f} GiB free; this needs {needed} GiB. Nothing was started for it"
        raise RuntimeError(msg)


def _environment(options: Options) -> dict[str, Any]:
    import polars  # noqa: PLC0415

    from pulse import __version__  # noqa: PLC0415
    from pulse.modules.organization.engine import (  # noqa: PLC0415
        NETWORK_ALGORITHM_VERSION,
        SLA_ALGORITHM_VERSION,
    )

    address = _admin_address()
    settings = _settings(address, options.work)
    model = re.search(r"model name\s*:\s*(.+)", _read("/proc/cpuinfo"))
    limit = _read("/sys/fs/cgroup/memory.max").strip()
    names = [n for n in type(settings).model_fields if n.startswith(("organization_", "sla_"))]
    return {
        "runs_in": "container" if Path("/.dockerenv").exists() else "host",
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "cpu": model.group(1) if model else platform.machine(),
        "logical_cpus": os.cpu_count(),
        "memory_gib": round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / GIB, 1),
        "container_memory_limit": f"{int(limit) / GIB:.2f} GiB" if limit.isdigit() else "none",
        "python": platform.python_version(),
        "polars": polars.__version__,
        "postgresql": _sql(address, "SHOW server_version")[0][0],
        "shared_buffers": _sql(address, "SHOW shared_buffers")[0][0],
        "work_mem": _sql(address, "SHOW work_mem")[0][0],
        "pulse_version": __version__,
        "analysis_algorithm": NETWORK_ALGORITHM_VERSION,
        "evaluation_algorithm": SLA_ALGORITHM_VERSION,
        "settings": ", ".join(
            f"{name}={getattr(settings, name)}"
            for name in [*names, "provenance_timeout_ms", "max_field_length"]
        ),
        "commit": _commit(),
        "trial": options.trial,
        "runs": options.runs,
        "page_requests": PAGE_REQUESTS,
        "load_at_start": list(os.getloadavg()),
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
        "free_gib_at_start": round(_free_gib(options.work), 1),
    }


def _measure_section(key: str, options: Options) -> dict[str, Any]:
    needed = NEEDED_GIB_TRIAL if options.trial else NEEDED_GIB_PER_SECTION
    _require_space(options.work, needed)
    if key.startswith("log:"):
        return _measure_log(key.removeprefix("log:"), options)
    if key == "limits":
        return _measure_limits(options)
    if key == "long-names":
        return _measure_long_names(options)
    return _measure_import(options)


def _measure(chosen: list[str], options: Options) -> int:
    work = options.work
    _require_space(work, NEEDED_GIB_TRIAL if options.trial else NEEDED_GIB_FULL)
    # Every name carries the time: nothing of an earlier run is overwritten.
    kind = "trial" if options.trial else "organization"
    stem = f"{kind}-{datetime.now(UTC):%Y%m%dT%H%M%S}"
    raw: dict[str, Any] = {"environment": _environment(options), "sections": {}}
    for key in chosen:
        try:
            raw["sections"][key] = _measure_section(key, options)
        except Exception as error:  # noqa: BLE001  # recorded, reported, and the status says so
            _say(f"{key}: FAILED, {_safe(error)}")
            sys.stderr.write(_redact(traceback.format_exc()))
            raw["sections"][key] = {"error": _safe(error)}
        _write(raw, work, stem)  # after every section, so that a stopped run keeps what it has
    sys.stdout.write(f"report: {work / stem}.md\nraw: {work / stem}.json\n")
    _handle_leftovers(work, drop=False)
    for target in _targets(raw["sections"], options.trial):
        if target.status not in ("met", "not judged (trial)"):
            sys.stdout.write(
                f"  {target.status}: {target.measure}, {target.what}: {target.measured},"
                f" target {target.target}\n"
            )
    for problem in _problems(raw["sections"]):
        sys.stdout.write(f"  failed: {problem}\n")
    words = _verdict(raw)
    sys.stdout.write(f"{' and '.join(words)}\n")
    return STATUS[words[0]]


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--trial", action="store_true", help="every section at small size")
    parser.add_argument("--only", action="append", help="a section, e.g. log:o2c")
    parser.add_argument("--events", type=int, help="with --trial: the events of each log")
    parser.add_argument("--work", type=Path, default=REPOSITORY / "dist" / "bench" / "organization")
    parser.add_argument("--leftovers", action="store_true", help="list databases left behind")
    parser.add_argument("--drop-leftovers", action="store_true", help="drop those databases")
    parser.add_argument("--self-test", action="store_true", help="check the redaction")
    parser.add_argument("--child", help=argparse.SUPPRESS)
    return parser.parse_args()


def _dispatch(args: argparse.Namespace) -> int:
    work = args.work.resolve()
    if args.self_test:
        return _self_test()
    if args.drop_leftovers:
        with _run_lock(work):
            return _handle_leftovers(work, drop=True)
    if args.leftovers:
        return _handle_leftovers(work, drop=False)
    chosen = list(args.only or SECTIONS)
    if unknown := sorted(set(chosen) - set(SECTIONS)):
        msg = f"unknown section(s) {unknown}; choose from {list(SECTIONS)}"
        raise SystemExit(msg)
    if args.events is not None and not args.trial:
        msg = "--events belongs to --trial: the full run has the sizes of the budgets"
        raise SystemExit(msg)
    _admin_address()  # refused here, before anything, when its query names a database
    observability = importlib.import_module("pulse.observability")
    config = importlib.import_module("pulse.config")
    observability.configure_logging(level="WARNING", log_format=config.LogFormat.JSON)
    with _run_lock(work):
        return _measure(chosen, Options(work, args.trial, args.events))


def main() -> int:
    args = _parse_arguments()
    try:
        if args.child:  # its parent redacts what it prints
            found = _run_child(json.loads(args.child))
            sys.stdout.write(json.dumps(found, default=str) + "\n")
            return 0
        output: Any = _Redacting(sys.stdout)
        errors: Any = _Redacting(sys.stderr)
        sys.stdout, sys.stderr = output, errors
        return _dispatch(args)
    except Exception:  # noqa: BLE001  # printed here, redacted, not by the interpreter
        sys.stderr.write(_redact(traceback.format_exc()))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
