"""Conformance check benchmark (Phase 06, T11): five logs of the budgets document through the
production pipeline, two logs at the limit on deviation rows, each also past it, the import of
models at their limits, the size of one built state and one long alignment. It writes the raw JSON
and the report; nothing in the report is typed by hand.

For each log this script generates it (``pulse.synthetic``, noisy where the budgets say so),
imports it and its reference model into a throwaway, migrated database, then three times runs one
cold attempt of ``ConformancePipeline`` in a fresh subprocess, with ANALYZE, table and index
sizes and the first and middle page of every list after each. If the slowest run takes more than
1.5 times the median the series is repeated once; both are kept and the second counts. Each
database is dropped as soon as its log is measured. Nothing is optimised. The development
database is never read or written: every database here is created and removed by this script.
Its name begins with ``pulse_bench_p06_`` and is written to a ledger in the work folder before the
database is created. No file of an earlier run is overwritten: every name carries the time.

Modes:

    --trial            every section at small size; ends PASS, MATERIAL or FAILED
    (none)             everything
    --only NAME        one section (repeatable): log:NAME, deviation-rows, import, state-sizes,
                       long-alignment
    --render A.json .. write the report from earlier raw files (a later section replaces an
                       earlier one, which is kept under ``superseded``)
    --leftovers        list the databases of the ledger that still exist (after an interruption)
    --drop-leftovers   drop exactly those
    --documents DIR    write the import documents and their expected outcomes; no database
    --generate-only    write the log files and print their seed and SHA-256; no database
    --self-test        check that addresses and passwords are removed from texts; no database

PASS is exit status 0. FAILED (1: something was not measured as it has to be), MATERIAL (2: a
result of the plan, section 9, that stops the work) and INCOMPLETE (3: a section did not run)
are not.

Run it where the earlier reports were run, in the API container (see the handoff of T11):

    docker compose run --rm --no-deps ... api python /repo/scripts/benchmark_conformance.py \\
        --work /out/conformance --trial

or on the host: ``uv run --project apps/api python scripts/benchmark_conformance.py --trial``.
The administration address is PULSE_BENCH_DATABASE_URL, else it is made from PULSE_DATABASE_URL.
The pure parts (``--documents``, ``--generate-only``, ``--render``, ``--self-test``) need no
database and no installed package.
"""

import argparse
import asyncio
import csv
import fcntl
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
import socket
import statistics
import subprocess
import sys
import threading
import time
import traceback
import types
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, astuple, dataclass
from datetime import UTC, datetime, timedelta
from itertools import pairwise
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
NEEDED_GIB_BETWEEN_RUNS = 3.0
NEEDED_GIB_TRIAL = 2.0
TRIAL_EVENTS = 10_000
TRIAL_RUNS = 2
DEVIATION_SECTION = "deviation-rows"
DEVIATION_STEPS = 10  # steps of a case of the log with few forms
TRIAL_DEVIATION_EVENTS = 100_000  # the trial's logs; the limit on deviation rows goes down with it
DATABASE_PREFIX = "pulse_bench_p06_"
DATABASE_NAME = re.compile(rf"^{DATABASE_PREFIX}[0-9a-f]{{12}}$")
LEDGER = "databases.ledger"
CHILD_URL = "PULSE_BENCH_CHILD_DATABASE_URL"  # how a child gets an address: never an argument
BUDGETS = "docs/engineering/ai-engineering/phase-06/budgets.md"
STATE_SIZES = (8, 9, 10, 11, 12, 16, 30)  # ascending: the section stops where rule 11 fails
STATE_SIZE_REFUSED_FROM = 10  # ADR-0044, amendment of 2026-12-25: refused for the size from here
STATE_SIZE_TIMEOUT_SECONDS = 120
STATE_SIZE_MEMORY_MIB = 1024
MEMORY_EXIT = 86  # how a child ends that passed its memory limit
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
# The two logs whose results stand at the limit on deviation rows; their models are built from
# the size of each log (_limit_models).
ROW_LOGS: dict[str, LogSpec] = {
    "few-forms": LogSpec("rows-few-forms", "few-forms", EVENTS, None),
    "many-forms": LogSpec("rows-many-forms", "many-forms", EVENTS, None),
}
ROW_LOG_NAMES = {"few-forms": "few forms", "many-forms": "many forms"}


@dataclass(frozen=True)
class Budget:
    """A row of the table of section 5 of the budgets document, with each target's origin."""

    line: int  # of the budgets document
    seconds: float
    time_origin: str
    memory_origin: str
    stored_mb: float | None  # None: the row says "reported"
    stored_origin: str
    pages_origin: str


# The row of the dates-only log names an origin for its time, memory and storage, not for its
# pages: a miss there is judged as a derived one, the stricter of the two.
UNSTATED = "not stated in the row, judged as derived"
TARGETS: dict[str, Budget] = {
    "itsm-changes": Budget(163, 6, "derived", "derived", 60, "derived", "derived"),
    "o2c-changes": Budget(164, 6, "derived", "derived", 60, "derived", "derived"),
    "itsm-dates": Budget(165, 20, "chosen", "derived", 60, "derived", UNSTATED),
    "onboarding-changes": Budget(166, 20, "chosen", "chosen", 100, "chosen", "chosen"),
    "parallel-instant": Budget(167, 60, "chosen", "chosen", None, "chosen", "chosen"),
}
IMPORT_LINE = 168  # the import's 2 s, and the other request's page target: derived
OTHER_TARGET_MS = 100  # the other request during an import
IDLE_REQUESTS = 200  # the other request alone: the baseline
FEW_SAMPLES = 20  # below it a 95th percentile says little more than the maximum
# The last table of section 8: the limit on deviation rows. Its line for the refusals states
# the memory target of both and no time.
ROW_TARGETS: dict[str, Budget] = {
    "few-forms": Budget(220, 20, "chosen", "derived", None, "reported", "derived"),
    "many-forms": Budget(221, 20, "chosen", "derived", None, "reported", UNSTATED),
}
ROW_REFUSED_LINE = 222


def _say(message: str) -> None:
    sys.stderr.write(f"[{datetime.now(UTC):%H:%M:%S}] {message}\n")


# --- nothing secret is printed or kept ----------------------------------------------------------


def _redact(text: str, environment: Mapping[str, str] | None = None) -> str:
    """``text`` without what is secret: addresses with credentials, the passwords in them and
    the values of variables whose names say password, secret, token or key. Paths and other
    values stay readable. Every error text and everything this script prints passes here."""
    environment = os.environ if environment is None else environment
    secrets: set[str] = set()
    for name, value in environment.items():
        if found := re.match(r"[\w+.-]+://[^:@/]*:(.*)@", value):
            secrets |= {found.group(1), urllib.parse.unquote(found.group(1))}
        if re.search("PASSWORD|SECRET|TOKEN|KEY", name, re.IGNORECASE) and len(value) >= 3:
            secrets.add(value)
    text = re.sub(r"""\b[A-Za-z][\w+.-]*://\S*@[^\s"']*""", "***", text)
    text = re.sub(r"""(?i)\b(password['"]?\s*[=:]\s*)('[^']*'|"[^"]*"|[^\s,;]+)""", r"\1***", text)
    for secret in sorted(secrets - {""}, key=len, reverse=True):
        if len(secret) >= 8:
            text = text.replace(secret, "***")
        else:  # a short one only where it stands alone: "pulse" is also in names and paths
            text = re.sub(rf"(?<![\w./-]){re.escape(secret)}(?![\w./-])", "***", text)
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
    """The redaction, fed with invented addresses and passwords; no database, no package."""
    # Joined at run time, so that no string of this file reads like a credential to a scanner.
    join = "".join
    long, short = join(("s3", "cr3t/", "p@", "ss-", "word")), join(("p", "w", "9"))
    opaque = join(("t", "ok-", "abc", "def", "123", "456"))
    scheme, host = join(("postgre", "sql", "://")), join(("db.", "internal"))
    driver = join(("postgre", "sql+", "psyc", "opg://"))  # a SQLAlchemy address
    environment = {
        "PULSE_DATABASE_URL": join((driver, "bench:", long, "@", host, ":5432/pulse")),
        "OTHER_DATABASE_URL": join((scheme, "bench:", short, "@", host, "/pulse")),
        "SOME_API_TOKEN": opaque,
        "PULSE_CONFORMANCE_MAX_EVENTS": "1000000",
        "PULSE_UPLOAD_DIR": "/out/conformance/uploads",
    }
    readable = "1000000 events, report: /out/conformance/uploads"
    other = join((scheme, "u:", long, "@h/d"))
    text = _redact(
        f"Command failed: {environment['PULSE_DATABASE_URL']} and {other};"
        f" password={long}; the password {short} was refused; {opaque}; {readable}",
        environment,
    )
    leaked = [s for s in (long, short, opaque, join((host, ":5432"))) if s in text]
    if leaked or readable not in text:
        sys.stdout.write(f"self-test FAILED: {len(leaked)} secrets left; {text!r}\n")
        return 1
    sys.stdout.write(f"self-test ok: {text}\n")
    return 0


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
        "parallel": [{"sequence": [_activity("A"), _activity(f"B{n:02d}")]} for n in range(width)]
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


def _optionals_and_repeat() -> dict[str, Any]:
    """In parallel: 480 times optional A, 9 times optional B and one repeat of a choice of 18
    activities. Blocks: 1 + 480 x 2 + 9 x 2 + 20 = 999. Built states: 481 x 10 x 2 = 9,620.
    Transitions: 480 x 10 x 2 for A + 481 x 9 x 2 for B + 9,620 x 18 for the choice = 191,418."""
    parts: list[dict[str, Any]] = [{"optional": _activity("A")} for _ in range(480)]
    parts.extend({"optional": _activity("B")} for _ in range(9))
    parts.append({"repeat": {"choice": [_activity(f"c{n:02d}") for n in range(18)]}})
    return {"parallel": parts}


def _twelfth_from_last() -> dict[str, Any]:
    """An optional repeat of a choice of 20 activities (x01 to x20), then x01, then twelve times
    a choice of the same 20. Blocks: 1 + 23 + 1 + 12 x 21 = 277. Built states: 2^13 + 1 = 8,193
    (which of the last thirteen were x01, and the start). Transitions: 8,193 x 20 = 163,860."""
    choice = {"choice": [_activity(f"x{n:02d}") for n in range(1, 21)]}
    return {"sequence": [{"optional": {"repeat": choice}}, _activity("x01"), *[choice] * 12]}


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
    body = _document({"choice": [_activity(f"{n:04d}" + "n" * longer) for n in range(999)]})
    return body + b" " * (length - len(body))


@dataclass(frozen=True)
class Case:
    name: str
    body: bytes
    expected: str  # "accepted", or the rule that refuses it
    exceeded: str | None = None


# The slowest accepted document of the budgets document's measurements, until the amendment.
TEN_SAME_FIRST = "10 parallel, same first activity"
# The slowest accepted documents that the audit and the review of the branch knew of.
OPTIONALS_AND_REPEAT = "480 optional A, 9 optional B and a repeated choice of 18, in parallel"
TWELFTH_FROM_LAST = "optional repeated choice of 20, one of them, then twelve such choices"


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
        for n in (2, 4, 6, 8)
    ]
    cases.append(Case(TEN_SAME_FIRST, _document(_same_first(10)), "too_many_states", "state_size"))
    cases.append(Case("8 parallel choices of 120", _document(_choices(8, 120)), "accepted"))
    cases.append(Case(OPTIONALS_AND_REPEAT, _document(_optionals_and_repeat()), "accepted"))
    cases.append(Case(TWELFTH_FROM_LAST, _document(_twelfth_from_last()), "accepted"))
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
        found["limit"] = refused.limit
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


def _timed_rows(cases: list[tuple[str, list[str]]]) -> bytes:
    """The log of the given cases, every step completed at an instant of its own."""
    start = datetime(2020, 1, 6, tzinfo=UTC)
    rows: list[tuple[str, str, datetime]] = []
    for case, names in cases:
        for name in names:
            rows.append((case, name, start + timedelta(seconds=len(rows))))
    return _rows_of(rows)


def _few_forms(events: int, rows: int) -> bytes:
    """``rows`` steps of an activity that no model names, in cases of ten: each is one extra
    step, so one deviation row. The other events are cases of ten steps that conform."""
    cases = []
    for prefix, name, total in (("DEV", "Unmodelled", rows), ("FIT", "Known", events - rows)):
        cases += [
            (f"{prefix}-{n:07d}", [name] * min(DEVIATION_STEPS, total - n * DEVIATION_STEPS))
            for n in range(math.ceil(total / DEVIATION_STEPS))
        ]
    return _timed_rows(cases)


def _many_forms_shape(events: int, rows: int) -> tuple[int, int]:
    """The deviating and the conforming cases of the log with many forms. A deviating case is
    the first step of the sequence and one step of its own: one extra and all the other steps
    missing, ``LONG_STEPS`` rows, in a form of its own. A conforming case is the whole sequence.
    So the rows are the most that stay within ``rows``, and the events are short of ``events``
    by what is left of a conforming case."""
    deviating = rows // LONG_STEPS
    conforming = (events - 2 * deviating) // LONG_STEPS
    if deviating < 1 or conforming < 1:
        msg = f"{events:,} events and {rows:,} rows are too few for the log with many forms"
        raise ValueError(msg)
    return deviating, conforming


def _many_forms(events: int, rows: int) -> bytes:
    deviating, conforming = _many_forms_shape(events, rows)
    names = [f"A{n:03d}" for n in range(LONG_STEPS)]
    cases = [(f"DEV-{n:07d}", [names[0], f"X{n:05d}"]) for n in range(deviating)]
    cases += [(f"FIT-{n:07d}", names) for n in range(conforming)]
    return _timed_rows(cases)


def _limit_models(shape: str) -> tuple[bytes, bytes]:
    """The model of a log at the limit, and the one that takes the same log past it."""
    if shape == "few-forms":  # nothing, or any number of the known step
        known = {"optional": {"repeat": _activity("Known")}}
        # one missing step more in every case
        past = {"sequence": [_activity("Never"), known]}
        return (
            _document(known, "Benchmark: any number of known steps"),
            _document(past, "Benchmark: a step never logged, then known steps"),
        )
    names = [_activity(f"A{n:03d}") for n in range(LONG_STEPS)]
    # The last step replaced: a deviating case has the same rows, a conforming one now has two.
    ending = [*names[:-1], _activity("Never")]
    return (
        _document({"sequence": names}, "Benchmark: long sequence"),
        _document({"sequence": ending}, "Benchmark: long sequence, another end"),
    )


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


def _write_log(spec: LogSpec, events: int, path: Path, rows: int = 0) -> dict[str, Any]:
    """Runs in a subprocess, so that the parent stays small. ``rows`` is for the logs at the
    limit on deviation rows."""
    seed = events
    if spec.scenario == "parallel-instant":
        data = _parallel_instant(events, seed)
    elif spec.scenario == "long-alignment":
        data = _long_alignment_log()
    elif spec.scenario == "rows-few-forms":
        data = _few_forms(events, rows)
    elif spec.scenario == "rows-many-forms":
        data = _many_forms(events, rows)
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


def _child(
    request: dict[str, Any], timeout: float = CHILD_TIMEOUT_SECONDS, url: str | None = None
) -> dict[str, Any]:
    """One subprocess. The database address goes in its environment: an argument would show in
    the process list and in the text of the error when the child fails or is stopped."""
    command = [sys.executable, str(Path(__file__).resolve()), "--child", json.dumps(request)]
    environment = dict(os.environ)
    if url is not None:
        environment[CHILD_URL] = url
    completed = subprocess.run(  # noqa: S603
        command, capture_output=True, text=True, check=False, timeout=timeout, env=environment
    )
    said = _redact(completed.stderr)
    sys.stderr.write(said)
    if completed.returncode == MEMORY_EXIT:
        msg = f"the {request['kind']} child passed its memory limit"
        raise MemoryError(msg)
    lines = completed.stdout.strip().splitlines()
    if completed.returncode or not lines:
        msg = f"the {request['kind']} child ended with status {completed.returncode}: {said[-400:]}"
        raise RuntimeError(msg)
    for line in lines[:-1]:  # the product's log lines, a traceback among them
        sys.stderr.write(_redact(line) + "\n")
    found: dict[str, Any] = json.loads(lines[-1])
    return found


def _watch_memory(limit_mib: int) -> None:
    """Ends this process when it has held more than ``limit_mib``. Looked at every 20 ms."""

    def watch() -> None:
        while _peak_rss_mib() <= limit_mib:
            time.sleep(0.02)
        os._exit(MEMORY_EXIT)

    threading.Thread(target=watch, daemon=True).start()


def _run_child(request: dict[str, Any]) -> dict[str, Any]:
    if "memory_limit_mib" in request:
        _watch_memory(request["memory_limit_mib"])
    kind = request["kind"]
    if kind == "log":
        spec, path = LogSpec(**request["spec"]), Path(request["path"])
        return _write_log(spec, request["events"], path, request.get("rows", 0))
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


def _admin_address() -> str:
    """The administration address. One whose query names a database is refused: it would win
    over the throwaway name in the migration and in every other connection."""
    address: str = _shared("benchmark_ingestion").ADMIN_URL
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(address).query, keep_blank_values=True)
    if named := sorted({"dbname", "database", "dsn", "conninfo", "service"} & set(query)):
        msg = f"the administration address names a database in its query ({', '.join(named)})"
        raise RuntimeError(msg)
    return address


def _admin(statement: str, **values: Any) -> list[Any]:
    """A statement on the server's administration database."""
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
    _sql(url, "TRUNCATE conformance_job, conformance_result CASCADE")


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
    """One run at a time in a work folder, and no dropping of leftovers beside a run. The lock
    goes with the process, so a killed run leaves none behind."""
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

    ingestion = _shared("benchmark_ingestion")
    address = _admin_address()
    name = f"{DATABASE_PREFIX}{uuid.uuid4().hex[:12]}"
    _record(work, name)
    try:
        _admin(f'CREATE DATABASE "{name}"')
        url = make_url(address).set(database=name).render_as_string(hide_password=False)
        config = Config(str(ingestion.ALEMBIC_INI))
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


class _Server:
    """The API of the product in a process of its own on a free local port, as
    ``benchmark_variants`` starts it, with what it prints passed through ``_redact``."""

    def __init__(self, database_url: str) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        environment = {
            **os.environ,
            "PULSE_DATABASE_URL": database_url,
            "PULSE_REDIS_URL": os.environ.get("PULSE_REDIS_URL", "redis://127.0.0.1:6379/15"),
            "PULSE_LOG_LEVEL": "WARNING",
        }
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

    def url(self, path: str, query: dict[str, Any] | None = None) -> str:
        suffix = f"?{urllib.parse.urlencode(query)}" if query else ""
        return f"http://127.0.0.1:{self.port}{path}{suffix}"

    def stop(self) -> None:
        self.process.terminate()
        try:
            self.process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.process.kill()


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

    url, work = os.environ[CHILD_URL], Path(request["work"])
    job_id = uuid.UUID(request["job_id"])
    # The lease in effect, unless the run that shows renewal inside a form asks for another.
    values: dict[str, Any] = {}
    if "lease_seconds" in request:
        values["conformance_lease_seconds"] = request["lease_seconds"]
    if "max_deviation_rows" in request:  # only the trial lowers it
        values["conformance_max_deviation_rows"] = request["max_deviation_rows"]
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
    renewed: list[float] = []  # when the attempt started, each renewal, and its end
    beat = runner._heartbeat

    def counted(job: Any) -> None:
        beat(job)
        renewals[0] += 1
        renewed.append(time.monotonic())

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
    renewed.append(time.monotonic())
    outcome = runner.run(job_id)
    renewed.append(time.monotonic())
    elapsed = time.perf_counter() - started
    peak = _peak_rss_mib()
    table: Any = ConformanceJob.__table__
    with engine.connect() as connection:
        job = connection.execute(table.select().where(table.c.id == job_id)).one()
    engine.dispose()
    return {
        "outcome": outcome.value,
        "error": job.error_code,
        "attempts": job.attempts,
        "stages_ms": job.timings,
        "functions": functions,
        "longest_alignment": longest,
        "lease_renewals": renewals[0],
        "longest_without_renewal_ms": round(max(b - a for a, b in pairwise(renewed)) * 1000, 1),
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

    url = os.environ[CHILD_URL]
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
        "largest_pairs_of_a_form": max(pairs.to_list(), default=0),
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


ACTIVITY_LISTS: tuple[tuple[str, dict[str, bool]], ...] = (
    ("activities", {}),
    ("activities.deviating", {"deviating": True}),
    ("activities.not_deviating", {"deviating": False}),
    ("activities.in_model", {"in_model": True}),
    ("activities.not_in_model", {"in_model": False}),
    ("activities.in_log", {"in_log": True}),
    ("activities.not_in_log", {"in_log": False}),
)


def _activity_statement(result_id: uuid.UUID, selection: dict[str, bool]) -> Any:
    """The activities that a selection keeps, by number, narrowed as the service narrows them."""
    from sqlalchemy import select  # noqa: PLC0415

    from pulse.modules.conformance.models import ConformanceActivity as Activity  # noqa: PLC0415

    query = select(Activity.number).where(Activity.result_id == result_id)
    if "deviating" in selection:
        deviations = Activity.extra + Activity.missing
        query = query.where(deviations > 0 if selection["deviating"] else deviations == 0)
    if "in_model" in selection:
        query = query.where(Activity.in_model.is_(selection["in_model"]))
    if "in_log" in selection:
        query = query.where(Activity.steps > 0 if selection["in_log"] else Activity.steps == 0)
    return query.order_by(Activity.number)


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
    from pulse.modules.conformance.models import ConformanceDeviation  # noqa: PLC0415

    narrowed = _narrowed_lists(url, result_id)
    engine = create_engine(url)
    with engine.connect() as connection:
        lists = _Lists(connection, result_id)
        for name, wanted in ACTIVITY_LISTS:
            lists.add(
                name,
                "/activities",
                {**wanted},
                "conformance-activities/1",
                (wanted.get("deviating"), wanted.get("in_model"), wanted.get("in_log")),
                _activity_statement(result_id, wanted),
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
        # render_derived names the column: without it PostgreSQL calls it after the alias.
        places = func.generate_series(1, steps).table_valued("place").render_derived()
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
        places = func.generate_series(1, moves).table_valued("place").render_derived()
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
    server = _Server(url)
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
    url: str,
    work: Path,
    dataset_id: uuid.UUID,
    model_id: uuid.UUID,
    pages: bool,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """``extra`` goes into the request of the attempt."""
    variants = _shared("benchmark_variants")
    job_id, request_ms = _request_check(url, work, dataset_id, model_id)
    load_before = variants._load()
    request = {"kind": "attempt", "work": str(work), "job_id": str(job_id), **(extra or {})}
    run = _child(request, url=url)
    if run["outcome"] != "completed":
        msg = f"the attempt ended as {run['outcome']} ({run['error']})"
        raise RuntimeError(msg)
    run["cold_request_ms"] = request_ms
    run["load_average_before_after"] = [load_before, variants._load()]
    run["result"] = _result_row(url)
    _sql(url, f"ANALYZE {', '.join(TABLES)}", autocommit=True)
    run["storage"] = variants._sizes(url, tables=TABLES, counted=TABLES[2:], stored=TABLES[1:])
    if pages:
        requests = _page_requests(url, uuid.UUID(run["result"]["result_id"]))
        run["pages_ms"] = _time_pages(url, requests)
    return run


def _series(
    url: str,
    work: Path,
    ids: tuple[uuid.UUID, uuid.UUID],
    count: int,
    label: str,
    extra: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for number in range(count):
        if runs:
            _require_space(work, min(NEEDED_GIB_BETWEEN_RUNS, _needed_at_start(count)))
            _empty(url)
        run = _one_run(url, work, ids[0], ids[1], pages=True, extra=extra)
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


def _needed_at_start(runs: int) -> float:
    return NEEDED_GIB_TRIAL if runs == TRIAL_RUNS else NEEDED_GIB_FULL


def _measure_log(
    name: str,
    spec: LogSpec,
    events: int,
    work: Path,
    models: Path,
    runs: int,
    repeat: bool = False,
) -> dict[str, Any]:
    """``repeat`` repeats the series whatever its times: the trial runs that path once."""
    source = work / f"log-{name}-{events}.csv"
    _say(f"{name}: generating {events} events")
    log = _child({"kind": "log", "spec": asdict(spec), "events": events, "path": str(source)})
    try:
        with _throwaway(work) as (database, url):
            _say(f"{name}: database {database}; importing")
            dataset_id = _import_log(url, work, source, spec.dates_only)
            model_id = _import_model(url, work, _model_body(spec.model, models))
            ids = (dataset_id, model_id)
            series = [_series(url, work, ids, runs, "series 1")]
            if repeat or _unstable(series[0]):
                _say("  repeating the series")
                _empty(url)
                series.append(_series(url, work, ids, runs, "series 2"))
            found = _log_result(series)
            found["log"] = log
            found["explain"] = _explains(url, uuid.UUID(found["result"]["result_id"]))
            found["engine_alone"] = _child(
                {
                    "kind": "engine",
                    "work": str(work),
                    "dataset_id": str(dataset_id),
                    "model_id": str(model_id),
                },
                url=url,
            )
            return found
    finally:
        source.unlink(missing_ok=True)


# --- one long alignment ---------------------------------------------------------------------------


def _measure_long(work: Path, models: Path) -> dict[str, Any]:
    source = work / "log-long-alignment.csv"
    log = _child(
        {
            "kind": "log",
            "spec": asdict(LONG_LOG),
            "events": LONG_LOG.events,
            "path": str(source),
        }
    )
    try:
        with _throwaway(work) as (database, url):
            _say(f"long alignment: database {database}")
            dataset_id = _import_log(url, work, source, dates_only=False)
            model_id = _import_model(url, work, _model_body("long", models))
            as_built = _one_run(url, work, dataset_id, model_id, pages=False)
            forms = _sql(
                url,
                "SELECT step_count, cost, not_listed FROM conformance_form ORDER BY step_count",
            )
            _empty(url)
            job_id, _ms = _request_check(url, work, dataset_id, model_id)
            renewing = _child(
                {
                    "kind": "attempt",
                    "work": str(work),
                    "job_id": str(job_id),
                    "lease_seconds": 5,
                    "renew_always": True,
                },
                url=url,
            )
            if renewing["outcome"] != "completed":
                msg = (
                    "the attempt with a lease of 5 s ended as"
                    f" {renewing['outcome']} ({renewing['error']})"
                )
                raise RuntimeError(msg)
            alone = _child(
                {
                    "kind": "engine",
                    "work": str(work),
                    "dataset_id": str(dataset_id),
                    "model_id": str(model_id),
                },
                url=url,
            )
            return {
                "log": log,
                "forms": [list(row) for row in forms],
                "as_built": as_built,
                "renewing_at_every_report": renewing,
                "engine_alone": alone,
            }
    finally:
        source.unlink(missing_ok=True)


# --- deviation rows at the limit ------------------------------------------------------------------


def _refused_attempt(
    url: str, work: Path, ids: tuple[uuid.UUID, uuid.UUID], extra: Mapping[str, Any]
) -> dict[str, Any]:
    """One check that the limit on deviation rows should refuse, and what it left behind."""
    _empty(url)
    job_id, request_ms = _request_check(url, work, ids[0], ids[1])
    run = _child({"kind": "attempt", "work": str(work), "job_id": str(job_id), **extra}, url=url)
    left = {}
    for table in TABLES[1:]:  # the result and its four tables
        left[table] = _sql(url, f"SELECT count(*) FROM {table}")[0][0]  # noqa: S608  # our names
    return {
        "outcome": run["outcome"],
        "error": run["error"],
        "attempts": run["attempts"],
        "request_ms": request_ms,
        "attempt_ms": run["attempt_ms"],
        "to_failure_ms": round(request_ms + run["attempt_ms"], 1),
        "peak_rss_mib": run["peak_rss_mib"],
        "rows_left": left,
    }


def _measure_rows_log(
    shape: str, work: Path, events: int, limit: int, lowered: bool, runs: int
) -> dict[str, Any]:
    """One log whose result stands at the limit on deviation rows, and the same dataset against
    a second model that takes it past the limit. ``lowered``: the attempts are given ``limit``,
    which the trial does; else they run with the setting in effect, which ``limit`` is."""
    spec = ROW_LOGS[shape]
    source = work / f"log-{spec.scenario}-{events}.csv"
    extra = {"max_deviation_rows": limit} if lowered else {}
    expected = limit
    if shape == "many-forms":
        expected = _many_forms_shape(events, limit)[0] * LONG_STEPS
    _say(f"{spec.scenario}: generating {events} events")
    request = {"kind": "log", "spec": asdict(spec), "events": events, "path": str(source)}
    log = _child({**request, "rows": limit})
    try:
        with _throwaway(work) as (database, url):
            _say(f"{spec.scenario}: database {database}; importing")
            dataset_id = _import_log(url, work, source, dates_only=False)
            accepting, refusing = (_import_model(url, work, body) for body in _limit_models(shape))
            ids = (dataset_id, accepting)
            series = [_series(url, work, ids, runs, "series 1", extra)]
            if _unstable(series[0]):
                _say("  repeating the series")
                _empty(url)
                series.append(_series(url, work, ids, runs, "series 2", extra))
            accepted = _log_result(series)
            accepted["explain"] = _explains(url, uuid.UUID(accepted["result"]["result_id"]))
            _say("  one step past the limit")
            refused = [
                _refused_attempt(url, work, (dataset_id, refusing), extra) for _ in range(runs)
            ]
            return {
                "log": log,
                "expected_rows": expected,
                "accepted": accepted,
                "refused": refused,
            }
    finally:
        source.unlink(missing_ok=True)


def _measure_deviation_rows(work: Path, trial: bool, runs: int) -> dict[str, Any]:
    """Both logs at the limit on deviation rows, with as many events as the event limit and the
    limit on rows as set. The trial takes fewer events and lowers the limit in proportion. A
    log that fails is recorded and the other still runs."""
    settings = _settings(_admin_address(), work)
    events = settings.conformance_max_events
    limit = settings.conformance_max_deviation_rows
    if trial:
        events, limit = TRIAL_DEVIATION_EVENTS, limit * TRIAL_DEVIATION_EVENTS // events
    logs: dict[str, Any] = {}

    def measure(shape: str) -> dict[str, Any]:
        _require_space(work, NEEDED_GIB_TRIAL if trial else NEEDED_GIB_PER_LOG)
        return _measure_rows_log(shape, work, events, limit, trial, runs)

    for shape in ROW_LOGS:
        _guarded(logs, shape, lambda: measure(shape))  # noqa: B023  # called at once
    return {"events": events, "limit": limit, "lowered": trial, "logs": logs}


def _rows_logs(found: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """The logs of the section that were measured."""
    return [(shape, log) for shape, log in found["logs"].items() if not _failed(log)]


def _deviation_problems(found: dict[str, Any]) -> list[str]:
    problems = [
        f"{ROW_LOG_NAMES[shape]}: {log['error']}"
        for shape, log in found["logs"].items()
        if _failed(log)
    ]
    for shape, log in _rows_logs(found):
        problems += [f"{ROW_LOG_NAMES[shape]}: {problem}" for problem in _rows_problems(log)]
    return problems


def _rows_problems(found: dict[str, Any]) -> list[str]:
    accepted = found["accepted"]
    problems = []
    if not accepted["checksums_equal"]:
        problems.append("the checksums differ between runs")
    problems += [
        f"the page {name} answered {page['status']}"
        for name, page in accepted["pages_ms"].items()
        if page["status"] != 200
    ]
    rows = accepted["storage"]["rows"]["conformance_deviation"]
    if rows != found["expected_rows"]:
        problems.append(
            f"the accepted result has {rows:,} deviation rows, not {found['expected_rows']:,}"
        )
    for number, run in enumerate(found["refused"], 1):
        got = (run["outcome"], run["error"], run["attempts"])
        if got != ("failed", "too_many_deviations", 1):
            problems.append(
                f"the check past the limit, run {number}, ended as {got[0]} ({got[1]}) at attempt"
                f" {got[2]}, expected failed (too_many_deviations) at attempt 1"
            )
        if left := {table: n for table, n in run["rows_left"].items() if n}:
            problems.append(f"the check past the limit, run {number}, stored rows: {left}")
    return problems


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
        during.append(spent)  # every one is kept in the raw file
    thread.join()
    if not answer:
        msg = "the import did not answer"
        raise RuntimeError(msg)
    status, content, spent = answer[0]
    found = json.loads(content)
    if status == 201:  # make the next run cold: the same content would be answered as stored
        deleted = _http(server.url(f"/api/v1/reference-models/{found['id']}"), "DELETE")[0]
        if deleted not in (200, 204):
            msg = f"the deletion of an imported model answered {deleted}"
            raise RuntimeError(msg)
    return {
        "status": status,
        "rule": found.get("rule"),
        "code": found.get("code"),
        "exceeded": found.get("exceeded"),
        "ms": round(spent, 1),
        "other_requests": len(during),
        "other_max_ms": round(max(during), 1) if during else None,
        "other_median_ms": round(statistics.median(during), 1) if during else None,
        "other_ms": [round(value, 1) for value in during],
    }


def _measure_import(work: Path, models: Path, runs: int) -> Any:
    cases = _import_cases(models)
    path = work / "document.json"
    with _throwaway(work) as (_database, url):
        server = _Server(url)
        try:
            other = server.url("/api/v1/reference-models", {"limit": 1})
            idle = [_http(other)[2] for _ in range(IDLE_REQUESTS)]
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
            path.unlink(missing_ok=True)
    return {
        "other_request_idle_ms": _summary(idle),
        "other_request_idle_samples_ms": [round(value, 1) for value in idle],
        "documents": documents,
    }


def _as_expected(entry: dict[str, Any]) -> bool:
    wanted = (entry["expected"], entry["expected_exceeded"])
    return all((run["outcome"], run.get("exceeded")) == wanted for run in entry["runs"])


def _measure_state_sizes(work: Path, sizes: tuple[int, ...], runs: int) -> Any:
    """``sizes`` in ascending order. The first one that should be refused for its size and is
    not ends the section: a larger one is not run."""
    path = work / "document.json"
    request = {
        "kind": "import",
        "path": str(path),
        "memory_limit_mib": STATE_SIZE_MEMORY_MIB,
    }
    found = []
    for width in sizes:
        path.write_bytes(_document(_same_first(width)))
        refused = width >= STATE_SIZE_REFUSED_FROM
        entry: dict[str, Any] = {
            "n": width,
            "expected": "too_many_states" if refused else "accepted",
            "expected_exceeded": "state_size" if refused else None,
            "runs": [],
        }
        for _ in range(runs):
            _say(f"state sizes: n = {width}")
            try:
                entry["runs"].append(_child(request, timeout=STATE_SIZE_TIMEOUT_SECONDS))
            except subprocess.TimeoutExpired:
                entry["runs"].append({"outcome": f"no answer in {STATE_SIZE_TIMEOUT_SECONDS} s"})
            except MemoryError:
                outcome = f"stopped above {STATE_SIZE_MEMORY_MIB} MiB of memory"
                entry["runs"].append({"outcome": outcome})
            if not _as_expected(entry):
                break
        found.append(entry)
        if refused and not _as_expected(entry):
            break
    path.unlink(missing_ok=True)
    return found


def _answer(outcome: str, exceeded: str | None) -> str:
    return f"{outcome} ({exceeded})" if exceeded else outcome


def _state_size_problems(found: list[dict[str, Any]]) -> list[str]:
    problems = [
        f"state-sizes: n = {entry['n']}: expected"
        f" {_answer(entry['expected'], entry['expected_exceeded'])}, measured"
        f" {_answer(entry['runs'][-1]['outcome'], entry['runs'][-1].get('exceeded'))}"
        for entry in found
        if not _as_expected(entry)
    ]
    if found and found[-1]["n"] != STATE_SIZES[-1]:
        problems.append(f"state-sizes: stopped at n = {found[-1]['n']}; larger n were not run")
    return problems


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
        if key == DEVIATION_SECTION:
            problems += [f"{key}: {problem}" for problem in _deviation_problems(value)]
        if key == "state-sizes":
            problems += _state_size_problems(value)
        if key == "long-alignment":
            forms = value["forms"]
            if len(forms) != 2 or forms[0][1] is None or forms[1][2] != "form":
                problems.append(
                    f"{key}: the form that just fits should be aligned and the other not: {forms}"
                )
    return problems


def _failed(value: Any) -> bool:
    return isinstance(value, dict) and "error" in value


def _mismatch(document: dict[str, Any]) -> str | None:
    """How the engine's or the API's answers to a document differ from the expected one."""
    wanted = (document["expected"], document["expected_exceeded"])
    for run in document["engine"]:
        got = (run["outcome"], run.get("exceeded"))
        if got != wanted:
            return f"the engine answered {got}, expected {wanted}"
    accepted = document["expected"] == "accepted"
    for run in document["api"]:
        allowed = (201,) if accepted else (413, 422)
        other_rule = run.get("rule") not in (None, document["expected"])
        other_limit = run.get("exceeded") not in (None, document["expected_exceeded"])
        if run["status"] not in allowed or (not accepted and (other_rule or other_limit)):
            return f"the API answered {run['status']} {run.get('rule') or run.get('code') or ''}"
    return None


def _import_problems(found: dict[str, Any]) -> list[str]:
    return [
        f"import {document['name']}: {differs}"
        for document in found["documents"]
        if (differs := _mismatch(document))
    ]


# --- the report -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Target:
    measure: str
    what: str
    target: str
    measured: str
    status: str
    proposed: str = ""
    note: str = ""


PROPOSAL_RULE = (
    "The proposed values are the proposal of this task (T11) for the owner at G2; neither the plan"
    " nor the budgets document has a rule for them. Rule: the measured value plus a quarter,"
    " rounded up to one decimal."
)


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
            proposed = f"{math.ceil(value * 1.25 * 10) / 10:g} {unit}"
    return Target(
        measure, what, f"≤ {limit:g} {unit} ({origin})", f"{value:g} {unit}", status, proposed
    )


def _log_targets(name: str, found: dict[str, Any]) -> list[Target]:
    budget = TARGETS[name]
    end = found["stages_ms"]["end_to_end_ms"]["median"] / 1000
    peak = found["peak_rss_mib_highest"] / 1024
    firsts = {k: v["median"] for k, v in found["pages_ms"].items() if k.endswith(".first")}
    slowest = max(firsts, key=lambda k: firsts[k])
    targets = [
        _judge(
            "Check, end to end",
            name,
            round(end, 2),
            budget.seconds,
            "s",
            budget.time_origin,
            "time",
        ),
        _judge("Peak memory", name, round(peak, 3), 1.0, "GiB", budget.memory_origin, "memory"),
        _judge(
            f"First page of each list, slowest: {slowest}",
            name,
            firsts[slowest],
            100,
            "ms",
            budget.pages_origin,
            "time",
        ),
    ]
    if budget.stored_mb is not None:
        size = round(found["stored_bytes_highest"] / MB, 1)
        targets.append(
            _judge(
                "Stored result",
                name,
                size,
                budget.stored_mb,
                "MB",
                budget.stored_origin,
                "storage",
            )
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
    if name == "itsm-dates":
        note = (
            f"this log has {result['forms']:,} forms; the target's origin is a far more varied log,"
            " so a met here says little about a log with many forms"
        )
        targets[0] = Target(**{**asdict(targets[0]), "note": note})
    if found["log"]["events"] >= LOGS[name].events:
        return targets
    return [_not_at_size(target) for target in targets]


def _not_at_size(target: Target) -> Target:
    """A row of a log smaller than its full size is not judged. The checksum does not depend on
    size, and a case found undetermined stays what it is."""
    size_free = target.measure == "One checksum in every run"
    found_already = target.measure.startswith("Cases undetermined") and target.status != "met"
    if size_free or found_already:
        return target
    return Target(**{**asdict(target), "status": "not measured at size", "proposed": ""})


def _at_size(found: dict[str, Any]) -> bool:
    """The section ran at its full size: the trial did not lower it, and the event limit in
    effect is not below the size that the targets are for."""
    return not found["lowered"] and found["events"] >= EVENTS


def _deviation_targets(found: dict[str, Any]) -> list[Target]:
    targets: list[Target] = []
    for shape, log in _rows_logs(found):
        budget = ROW_TARGETS[shape]
        accepted = log["accepted"]
        firsts = {k: v["median"] for k, v in accepted["pages_ms"].items() if k.endswith(".first")}
        slowest = max(firsts, key=lambda k: firsts[k])
        end = accepted["stages_ms"]["end_to_end_ms"]["median"] / 1000
        peaks = (
            ("Peak memory", accepted["peak_rss_mib_highest"]),
            ("Peak memory of the refused check", max(r["peak_rss_mib"] for r in log["refused"])),
        )
        what = f"deviation rows, {ROW_LOG_NAMES[shape]}"
        rows = [
            _judge(
                "Check, end to end",
                what,
                round(end, 2),
                budget.seconds,
                "s",
                budget.time_origin,
                "time",
            ),
            *(
                _judge(
                    measure,
                    what,
                    round(mib / 1024, 3),
                    1.0,
                    "GiB",
                    budget.memory_origin,
                    "memory",
                )
                for measure, mib in peaks
            ),
            _judge(
                f"First page of each list, slowest: {slowest}",
                what,
                firsts[slowest],
                100,
                "ms",
                budget.pages_origin,
                "time",
            ),
            Target(
                "One checksum in every run",
                what,
                "1",
                str(len(accepted["checksums"])),
                "met" if accepted["checksums_equal"] else "material",
            ),
        ]
        targets += rows if _at_size(found) else [_not_at_size(target) for target in rows]
    return targets


def _targets(sections: dict[str, Any]) -> list[Target]:
    targets: list[Target] = []
    for name in LOGS:
        found = sections.get(f"log:{name}")
        if found and not _failed(found):
            targets += _log_targets(name, found)
    deviations = sections.get(DEVIATION_SECTION)
    if deviations and not _failed(deviations):
        targets += _deviation_targets(deviations)
    imports = sections.get("import")
    if imports and not _failed(imports):
        targets += _import_targets(imports)
    return targets


def _material(raw: dict[str, Any]) -> list[Target]:
    """Every material row of a report: of its sections, of the measurements that a rerun
    replaced, and of checksums that differ between a measurement and its repetition."""
    rows = [t for t in _targets(raw["sections"]) if t.status == "material"]
    earlier = raw.get("superseded", [])
    for sections in earlier:
        rows += [
            Target(**{**asdict(t), "note": "of a measurement that a rerun replaced"})
            for t in _targets(sections)
            if t.status == "material"
        ]
    everything = (raw["sections"], *earlier)
    by_name = {
        name: [
            found
            for sections in everything
            if (found := sections.get(f"log:{name}")) and not _failed(found)
        ]
        for name in LOGS
    }
    for shape in ROW_LOGS:  # the section on deviation rows keeps its checksums one level down
        by_name[ROW_LOG_NAMES[shape]] = [
            log["accepted"]
            for sections in everything
            if (found := sections.get(DEVIATION_SECTION)) and not _failed(found)
            for name, log in _rows_logs(found)
            if name == shape
        ]
    for name, measured in by_name.items():
        checksums = {checksum for found in measured for checksum in found["checksums"]}
        if len(measured) > 1 and len(checksums) > 1:
            count = str(len(checksums))
            rows.append(Target("One checksum across reruns", name, "1", count, "material"))
    return rows


def _absent(sections: dict[str, Any]) -> list[str]:
    return [key for key in _section_names() if key not in sections]


# the word, and the exit status when it is the gravest that applies (the first of the list)
STATUS = {"FAILED": 1, "MATERIAL": 2, "INCOMPLETE": 3, "PASS": 0}


def _verdict(raw: dict[str, Any]) -> list[str]:
    """``FAILED``, ``MATERIAL`` and ``INCOMPLETE``, each when it applies; else ``PASS``."""
    words = ["FAILED"] if _problems(raw["sections"]) else []
    if _material(raw):
        words.append("MATERIAL")
    if _absent(raw["sections"]):
        words.append("INCOMPLETE")
    return words or ["PASS"]


def _failed_sections(sections: dict[str, Any]) -> list[str]:
    """The sections with a failure of execution."""
    return [key for key, value in sections.items() if _problems({key: value})]


def _both_kinds(raw: dict[str, Any]) -> str:
    """Failures of execution and results against the targets, counted apart. A missed target is
    a recorded or a material row; the material ones are counted again by themselves."""
    material = len(_material(raw))
    recorded = sum(t.status.startswith("recorded") for t in _targets(raw["sections"]))
    return (
        f"execution: {len(_failed_sections(raw['sections']))} sections failed; performance:"
        f" {recorded + material} targets missed, {material} material"
    )


def _import_targets(found: dict[str, Any]) -> list[Target]:
    targets = []
    for accepted in (True, False):
        chosen = [d for d in found["documents"] if (d["expected"] == "accepted") is accepted]
        if not chosen:
            continue
        slowest = max(chosen, key=lambda d: statistics.median(r["ms"] for r in d["api"]))
        value = round(statistics.median(r["ms"] for r in slowest["api"]) / 1000, 3)
        label = "accepted" if accepted else "refused"
        target = _judge(
            f"Import, slowest {label}", slowest["name"], value, 2, "s", "derived", "time"
        )
        amended = any(
            d["name"] == TEN_SAME_FIRST and d["expected_exceeded"] == "state_size"
            for d in found["documents"]
        )
        if accepted and amended:
            note = (
                f"'{TEN_SAME_FIRST}', the slowest accepted document of the budgets document's"
                " measurements, is refused since the amendment of 2026-12-25 to ADR-0044"
                " (state_size); judged here is the slowest document that is still accepted"
            )
            target = Target(**{**asdict(target), "note": note})
        targets.append(target)
    probed = [
        (run["other_max_ms"], d["name"])
        for d in found["documents"]
        for run in d["api"]
        if run["other_max_ms"] is not None
    ]
    if probed:
        value, name = max(probed)
        targets.append(
            _judge(
                "Another request during an import",
                name,
                value,
                OTHER_TARGET_MS,
                "ms",
                "derived",
                "time",
            )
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
    lines += _run_tables(found)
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


def _run_tables(found: dict[str, Any]) -> list[str]:
    """The stages and the memory of each run of the series that counts."""
    runs = found["series"][-1]["runs"]
    lines: list[str] = []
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
    return lines


def _rows_at_limit_report(found: dict[str, Any]) -> list[str]:
    limit = f"{found['limit']:,}" + (" (lowered for the trial)" if found["lowered"] else "")
    lines = [
        "## Deviation rows at the limit",
        "",
        f"Limit on deviation rows: {limit}. Event limit: {found['events']:,}. Each step of both"
        " logs is completed at an instant of its own. The log with few forms: cases of"
        f" {DEVIATION_STEPS} steps of an activity that the model does not name, each step an extra"
        " one, and cases that conform. The log with many forms: cases of two steps, the first of a"
        f" sequence of {LONG_STEPS} and one of their own, each a form of its own with"
        f" {LONG_STEPS} deviation rows, and cases that run the whole sequence.",
        "",
    ]
    for shape, log in _rows_logs(found):
        lines += _rows_log_report(shape, log)
    return lines


def _rows_log_report(shape: str, found: dict[str, Any]) -> list[str]:
    log, accepted = found["log"], found["accepted"]
    result = accepted["result"]
    runs = accepted["series"][-1]["runs"]
    checksums = ", ".join(c[:12] for c in accepted["checksums"])
    lines = [
        f"### Log with {ROW_LOG_NAMES[shape]}",
        "",
        f"Events {log['events']:,}; cases {result['cases']:,}; forms {result['forms']:,};"
        f" deviation rows {accepted['storage']['rows']['conformance_deviation']:,}. SHA-256"
        f" `{log['sha256']}`.",
        "",
        f"**At the limit:** completed in {len(runs)} of {len(runs)} runs of the series that"
        f" counts. Checksums: {checksums}; equal: {accepted['checksums_equal']}. Series:"
        f" {accepted['series_count']}.",
        "",
    ]
    lines += _run_tables(accepted)
    lines += _deviation_report(accepted, runs)
    lines += _storage_report(accepted)
    lines += _page_report(accepted)
    lines += _plan_report(accepted)
    lines += [
        "**Past the limit, the same dataset against a second model**, which adds deviating steps."
        " Time to failure: the request and the attempt, without the queue and the start of the"
        " process.",
        "",
    ]
    lines += _table(
        ["Run", "Outcome", "Code", "Attempt", "Request ms", "To failure ms", "Peak MiB", "Rows"],
        [
            [
                number,
                run["outcome"],
                run["error"],
                run["attempts"],
                run["request_ms"],
                run["to_failure_ms"],
                run["peak_rss_mib"],
                sum(run["rows_left"].values()),
            ]
            for number, run in enumerate(found["refused"], 1)
        ],
    )
    return lines


def _deviation_report(found: dict[str, Any], runs: list[dict[str, Any]]) -> list[str]:
    storage = found["storage"]
    table = storage["tables"]["conformance_deviation"]
    empty = {"ms": 0, "peak_before_mib": 0, "peak_after_mib": 0}
    build = [r["functions"].get("assemble", empty) for r in runs]
    rows_built = [r["functions"].get("_deviation_rows", empty) for r in runs]
    written = [r["functions"].get("copy conformance_deviation", empty)["ms"] for r in runs]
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
    lines = ["Pages through the HTTP API, limit 100, five requests each:", ""]
    return [*lines, *_table(header, rows), *_first_page_report(found)]


def _percentile95(values: list[float]) -> float:
    """By the nearest rank: the smallest value with at least 95 percent at or below it."""
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def _latency_row(name: str, values: list[float]) -> list[Any]:
    """Name, requests, median, 95th percentile, maximum, and a mark where they are few."""
    if not values:
        return [name, 0, "", "", "", "no request"]
    few = f"fewer than {FEW_SAMPLES} requests ({len(values)})" if len(values) < FEW_SAMPLES else ""
    middle = f"{statistics.median(values):.1f}"
    return [name, len(values), middle, f"{_percentile95(values):.1f}", f"{max(values):.1f}", few]


LATENCY_HEADER = ["Requests", "Median ms", "p95 ms", "Max ms", "Note"]


def _first_page_report(found: dict[str, Any]) -> list[str]:
    runs = found["series"][-1]["runs"]
    rows = [
        _latency_row(name, [v for run in runs for v in run["pages_ms"][name]["samples_ms"]])
        for name in found["pages_ms"]
        if name.endswith(".first")
    ]
    return [
        "First pages, every request of all runs of the counting series together (95th percentile"
        " by the nearest rank). The target is judged, as before, on the slowest list's median of"
        " the runs' medians:",
        "",
        *_table(["First page", *LATENCY_HEADER], rows),
    ]


def _other_latency_report(found: dict[str, Any]) -> list[str]:
    """The other request, over all runs of a document together, against the request alone."""
    documents = found["documents"]
    baseline = found.get("other_request_idle_samples_ms")
    if baseline is None or any("other_ms" not in r for d in documents for r in d["api"]):
        return ["This raw file does not keep every latency of the other request.", ""]
    samples = {d["name"]: [v for r in d["api"] for v in r["other_ms"]] for d in documents}
    rows = [_latency_row("baseline, no import running", baseline)]
    rows += [_latency_row(name, values) for name, values in samples.items()]
    lines = [
        f"Latency of the other request over all runs of a document together; the baseline is the"
        f" same request {len(baseline)} times with no import running. 95th percentile by the"
        " nearest rank. The target is judged, as before, on one figure: the single highest"
        " latency of all runs of all documents.",
        "",
        *_table(["Document", *LATENCY_HEADER], rows),
    ]
    imports = [r["other_ms"] for d in documents for r in d["api"]]
    over = sum(1 for values in imports if values and max(values) > OTHER_TARGET_MS)
    measured = [values for values in samples.values() if values]
    if measured:
        lines += [
            f"All documents: {over} of {len(imports)} imports had a maximum over"
            f" {OTHER_TARGET_MS} ms; worst median of a document"
            f" {max(statistics.median(v) for v in measured):.1f} ms, worst 95th percentile"
            f" {max(_percentile95(v) for v in measured):.1f} ms, worst maximum"
            f" {max(max(v) for v in measured):.1f} ms.",
            "",
        ]
    return lines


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
    lines += ["", *_table(header, rows), *_other_latency_report(found)]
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
                _answer(entry["expected"], entry["expected_exceeded"]),
                _answer(runs[-1]["outcome"], runs[-1].get("exceeded")),
                runs[-1].get("limit") or "",
                runs[0].get("built_states", ""),
                statistics.median(timed) if timed else "",
                max((r["peak_rss_mib"] for r in runs if "peak_rss_mib" in r), default=""),
            ]
        )
    header = ["n", "Expected", "Measured", "Limit", "Built states", "Median ms"]
    ran = ", ".join(str(entry["n"]) for entry in found)
    skipped = ", ".join(str(n) for n in STATE_SIZES if n not in {e["n"] for e in found})
    return [
        "## Size of one built state",
        "",
        "n parallel branches that each begin with the same activity, default limits, each run in"
        f" its own process with a limit of {STATE_SIZE_TIMEOUT_SECONDS} s and of"
        f" {STATE_SIZE_MEMORY_MIB} MiB of memory. Expected, from the amendment of 2026-12-25 to"
        f" ADR-0044: accepted below n = {STATE_SIZE_REFUSED_FROM}, refused for the size of one"
        f" expression from it. Run: n = {ran}."
        + (f" Not run, because the section stopped: n = {skipped}." if skipped else ""),
        "",
        *_table([*header, "Highest peak MiB"], rows),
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
        f"As built: attempt {built['attempt_ms']} ms, peak {built['peak_rss_mib']} MiB, renewals"
        f" {built['lease_renewals']} (inside the long alignment"
        f" {built['longest_alignment']['renewals_inside']}), longest time without a renewal"
        f" {built['longest_without_renewal_ms']} ms, longest single alignment"
        f" {built['longest_alignment']['ms']} ms.",
        "",
        "With the renewal interval set to 0 by the benchmark and a lease of 5 s, so that every"
        f" progress report renews: the long alignment took {renewing['longest_alignment']['ms']}"
        f" ms and the lease was renewed {renewing['longest_alignment']['renewals_inside']} times"
        f" inside it; the attempt ended {renewing['outcome']}. This shows only that the progress"
        " report renews inside one form.",
        "",
    ]


# label, setting, the documents that sit at the limit and over it
IMPORT_LIMITS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "REFERENCE_MODEL_MAX_BYTES 262,144",
        "reference_model_max_bytes",
        ("bytes: exactly the limit", "bytes: one over", "bytes: brackets only"),
    ),
    (
        "REFERENCE_MODEL_MAX_BLOCKS 1,000",
        "reference_model_max_blocks",
        ("choice of 999 activities", "choice of 1000 activities (1001 blocks)",
         OPTIONALS_AND_REPEAT),
    ),
    (
        "REFERENCE_MODEL_MAX_DEPTH 32",
        "reference_model_max_depth",
        ("depth 32 of optional", "depth 33 of optional", "depth 32 of choice",
         "depth 33 of choice"),
    ),
    (
        "REFERENCE_MODEL_MAX_STATES 10,000 built states",
        "reference_model_max_states",
        ("13 parallel then a sequence of 980", "13 parallel activities",
         "both limits of rule 11, exactly", "one built state over", "14 parallel activities",
         OPTIONALS_AND_REPEAT, TWELFTH_FROM_LAST),
    ),
    (
        "Transitions, 20 x the states limit: 200,000",
        "reference_model_max_states",
        ("both limits of rule 11, exactly", "one transition over", "8 parallel choices of 120",
         "10 parallel choices of 98", "12 parallel choices of 80", "13 parallel choices of 75",
         OPTIONALS_AND_REPEAT, TWELFTH_FROM_LAST),
    ),
    (
        "Length of an activity name 4,096",
        "max_field_length",
        ("activity name of 4096", "activity name of 4097"),
    ),
    (
        "Length of the model's name 200",
        "",
        ("model name of 200", "model name of 201"),
    ),
)  # fmt: skip
# setting, its default, what the engine alone says was used, what the result says was left out
BUDGET_LIMITS: tuple[tuple[str, int, str, str], ...] = (
    (
        "conformance_check_pairs_per_form",
        100_000,
        "largest_pairs_of_a_form",
        "undetermined_limit_form",
    ),
    (
        "conformance_check_pairs_per_result",
        10_000_000,
        "pairs_used",
        "undetermined_limit_result",
    ),
    (
        "conformance_alignment_size_per_form",
        1_000_000,
        "largest_size_aligned",
        "forms_not_listed_form",
    ),
    (
        "conformance_alignment_size_per_result",
        20_000_000,
        "alignment_size_used",
        "forms_not_listed_result",
    ),
)
SCENARIO_LOGS = tuple(name for name in LOGS if name != "parallel-instant")


def _changed(environments: list[dict[str, Any]], setting: str) -> bool:
    return any(e.get("settings", {}).get(setting, {}).get("differs") for e in environments)


def _why_missing(sections: dict[str, Any], key: str) -> str:
    found = sections.get(key)
    if found is None:
        return f"{key} did not run"
    if _failed(found):
        return f"{key} failed"
    events = found.get("log", {}).get("events", 0)
    return f"{key} ran with {events:,} events, not {LOGS[key[4:]].events:,}"


def _short_of_full(sections: dict[str, Any], names: tuple[str, ...]) -> list[str]:
    """Why the logs that did not run at their full size did not: empty when all of them did."""
    missing = []
    for name in names:
        found = sections.get(f"log:{name}")
        if not found or _failed(found) or found["log"]["events"] < LOGS[name].events:
            missing.append(_why_missing(sections, f"log:{name}"))
    return missing


def _sent(document: dict[str, Any]) -> str:
    engine = document["engine"][0]
    exceeded = f" ({engine['exceeded']})" if engine.get("exceeded") else ""
    answers = sorted(
        {f"{r['status']} {r.get('rule') or r.get('code') or ''}".strip() for r in document["api"]}
    )
    spent = statistics.median(r["ms"] for r in document["api"])
    return (
        f"{document['name']}, {document['bytes']:,} bytes: engine {engine['outcome']}{exceeded},"
        f" API {', '.join(answers)}, {spent:g} ms"
    )


def _import_statements(
    sections: dict[str, Any], environments: list[dict[str, Any]]
) -> list[list[str]]:
    imports = sections.get("import")
    rows = []
    for label, setting, names in IMPORT_LIMITS:
        if not imports or _failed(imports):
            state = "failed" if imports else "did not run"
            rows.append([label, "nothing", f"not measured: the import section {state}"])
            continue
        documents = {d["name"]: d for d in imports["documents"]}
        sent = [documents[name] for name in names if name in documents]
        wrong = [d["name"] for d in sent if _mismatch(d)]
        slow = [d["name"] for d in sent if statistics.median(r["ms"] for r in d["api"]) > 2000]
        absent = [name for name in names if name not in documents]
        if _changed(environments, setting):
            verdict = "not measured: the setting differs from the default the documents are for"
        elif wrong:
            verdict = f"not confirmed: not the expected answer for {', '.join(wrong)}"
        elif slow:
            verdict = f"not confirmed: over 2 s for {', '.join(slow)}"
        elif absent:
            verdict = f"not measured: not sent: {', '.join(absent)}"
        else:
            verdict = "confirmed by these documents"
        rows.append([label, "<br>".join(_sent(d) for d in sent) or "nothing", verdict])
    return rows


def _log_statements(
    sections: dict[str, Any], environments: list[dict[str, Any]]
) -> list[list[str]]:
    ran = {
        name: found
        for name in SCENARIO_LOGS
        if (found := sections.get(f"log:{name}")) and not _failed(found)
    }
    missing = _short_of_full(sections, SCENARIO_LOGS)
    peaks = {name: found["peak_rss_mib_highest"] for name, found in ran.items()}
    if any(peak > 1024 for peak in peaks.values()):
        verdict = "not confirmed: a peak above 1.0 GiB"
    elif _changed(environments, "conformance_max_events"):
        verdict = "not measured: the setting differs from its default"
    elif missing:
        verdict = f"not measured at the limit: {'; '.join(missing)}"
    else:
        verdict = "confirmed for these logs"
    measured = "; ".join(
        f"{name}: {found['log']['events']:,} events, peak {peaks[name]} MiB"
        for name, found in ran.items()
    )
    rows = [["CONFORMANCE_MAX_EVENTS 1,000,000", measured or "nothing", verdict]]
    for setting, budget, member, left_out in BUDGET_LIMITS:
        used = [found["engine_alone"][member] for found in ran.values()]
        reached = {k: v["result"][left_out] for k, v in ran.items() if v["result"][left_out]}
        measured = (
            f"largest used {max(used):,} of {budget:,}; left out: {reached or 'none'}"
            if used
            else "nothing"
        )
        if _changed(environments, setting):
            verdict = "not measured: the setting differs from its default"
        elif reached:
            verdict = "reached: no value is derived here, the owner reads the counts"
        elif missing:
            verdict = f"not measured: {'; '.join(missing)}"
        else:
            verdict = "confirmed for these logs"
        rows.append([f"{setting.upper()} {budget:,}", measured, verdict])
    return rows


def _row_limit_statement(sections: dict[str, Any], environments: list[dict[str, Any]]) -> list[str]:
    name = "conformance_max_deviation_rows"
    listed = [e.get("settings", {}) for e in environments]
    in_effect = [settings[name]["value"] for settings in listed if name in settings]
    label = " ".join([name.upper(), *(f"{value:,}" for value in in_effect[:1])])
    found = sections.get(DEVIATION_SECTION)
    if not found or _failed(found):
        state = "failed" if found else "did not run"
        return [label, "nothing", f"not measured: the section {state}"]
    measured: list[str] = []
    peaks: list[float] = []
    for shape, log in _rows_logs(found):
        accepted, refused = log["accepted"], log["refused"]
        peak = accepted["peak_rss_mib_highest"]
        peak_refused = max(run["peak_rss_mib"] for run in refused)
        peaks += [peak, peak_refused]
        ends = sorted({f"{run['outcome']} ({run['error']})" for run in refused})
        seconds = statistics.median(run["to_failure_ms"] for run in refused) / 1000
        measured.append(
            f"{ROW_LOG_NAMES[shape]}, at the limit:"
            f" {accepted['storage']['rows']['conformance_deviation']:,} rows, check"
            f" {accepted['stages_ms']['end_to_end_ms']['median'] / 1000:.2f} s, peak {peak} MiB;"
            f" past it: {', '.join(ends)}, {seconds:.2f} s to the failure, peak {peak_refused} MiB"
        )
    if any(peak > 1024 for peak in peaks):
        verdict = "not confirmed: a peak above 1.0 GiB"
    elif _deviation_problems(found):
        verdict = "not confirmed: see the problems of this run"
    elif _changed(environments, name):
        verdict = "not measured: the setting differs from its default"
    elif not _at_size(found):
        verdict = (
            f"not measured at the limit: ran with {found['events']:,} events and a limit of"
            f" {found['limit']:,}"
        )
    else:
        verdict = "confirmed for these two logs"
    return [label, "<br>".join(measured) or "nothing", verdict]


def _attempts(sections: dict[str, Any]) -> list[dict[str, Any]]:
    """Every attempt run as built: each run of each series, and the long alignment's first."""
    runs = [
        run
        for key, found in sections.items()
        if key.startswith("log:") and not _failed(found)
        for series in found["series"]
        for run in series["runs"]
    ]
    rows = sections.get(DEVIATION_SECTION)
    if rows and not _failed(rows):
        runs += [
            run
            for _shape, log in _rows_logs(rows)
            for series in log["accepted"]["series"]
            for run in series["runs"]
        ]
    long = sections.get("long-alignment")
    if long and not _failed(long):
        runs.append(long["as_built"])
    return runs


def _lease_statements(
    sections: dict[str, Any], environments: list[dict[str, Any]]
) -> list[list[str]]:
    label = "CONFORMANCE_LEASE_SECONDS 600"
    long = sections.get("long-alignment")
    long_ran = bool(long) and not _failed(long)
    missing = _short_of_full(sections, tuple(LOGS))
    if not long_ran:
        missing.append("long-alignment " + ("failed" if long else "did not run"))
    runs = _attempts(sections)
    rows = []
    if runs:
        gap = max(run["longest_without_renewal_ms"] for run in runs) / 1000
        single = max(run["longest_alignment"]["ms"] for run in runs) / 1000
        measured = (
            f"as built, {len(runs)} attempts: longest time between two renewals (the start and the"
            f" end of an attempt count as one) {gap:.1f} s; longest single alignment"
            f" {single:.1f} s; each against 600 s"
        )
    else:
        gap = single = 0.0
        measured = "nothing"
    if max(gap, single) >= 600:
        verdict = "not confirmed: 600 s reached"
    elif _changed(environments, "conformance_lease_seconds"):
        verdict = "not measured: the setting differs from its default"
    elif missing:
        verdict = f"not measured: {'; '.join(missing)}"
    else:
        verdict = "confirmed for these runs"
    rows.append([label, measured, verdict])
    if long and long_ran:
        patched = long["renewing_at_every_report"]["longest_alignment"]
        rows.append(
            [
                "Renewal inside one form",
                f"lease 5 s and interval 0: {patched['renewals_inside']} renewals inside one"
                f" alignment of {patched['ms']} ms",
                "the progress report renews inside one form; this says nothing about 600 s"
                if patched["renewals_inside"]
                else "not shown: no renewal inside the form",
            ]
        )
    else:
        rows.append(["Renewal inside one form", "nothing", f"not measured: {missing[-1]}"])
    return rows


def _statements(sections: dict[str, Any], environments: list[dict[str, Any]]) -> list[list[str]]:
    """Each limit and budget of the budgets document, with what was measured about it."""
    return [
        *_import_statements(sections, environments),
        *_log_statements(sections, environments),
        _row_limit_statement(sections, environments),
        *_lease_statements(sections, environments),
        ["CONFORMANCE_MAX_ATTEMPTS 3", "nothing", "not measured: no benchmark measures it"],
        ["Every ceiling", "nothing", "not measured: no run at a ceiling"],
    ]


def _report(raw: dict[str, Any]) -> str:
    sections = raw["sections"]
    parts = raw.get("parts") or [{"environment": raw["environment"]}]
    environments = [part["environment"] for part in parts]
    lines = ["# Conformance benchmarks (Phase 06, T11)", ""]
    lines.append(
        "Written by `scripts/benchmark_conformance.py` from its own run; the numbers are in"
        " [`phase-06-conformance.json`](phase-06-conformance.json)."
    )
    words = " and ".join(_verdict(raw))
    lines += ["", f"**Verdict of the run: {words}; {_both_kinds(raw)}.**", ""]
    lines += _environment_report(raw)
    runs = TRIAL_RUNS if raw["environment"].get("trial") else RUNS
    lines += [
        "## Method",
        "",
        "Throwaway, migrated databases; the production pipeline; one cold attempt per fresh"
        f" process; {runs} runs, median and range (a series is repeated once if its slowest run"
        " takes over 1.5 times the median; both are in the raw report). Peak memory is the"
        " process's"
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
    lines += [
        "## Failures of execution",
        "",
        "The benchmark or the product did not do what was expected (a section that raised, an"
        " unexpected outcome, a count that does not reconcile); none of this is a performance"
        " result.",
        "",
        *([f"- {p}" for p in problems] or ["None."]),
        "",
    ]
    targets = _targets(sections)
    judged = [k for k in _failed_sections(sections) if _targets({k: sections[k]})]
    if judged:
        lines += [
            "A section that raised has no target judged. These failed without raising, and their"
            f" rows are still judged below, so do not rely on them: {', '.join(judged)}.",
            "",
        ]
    header = ["Measure", "Log or document", "Target", "Measured", "Status"]
    header += ["Proposed by this task", "Note"]
    material = _material(raw)
    lines += [
        "## Performance against the approved targets",
        "",
        "Measured values against the targets: met, missed (recorded) or material; a missed target"
        " does not mean that anything failed to run.",
        "",
    ]
    if material:
        lines += [
            "### Material: the work stops and the owner decides (plan, section 9)",
            "",
            *_table(header, [list(astuple(t)) for t in material]),
        ]
    lines += ["### Targets", "", PROPOSAL_RULE, ""]
    lines += _table(header, [list(astuple(t)) for t in targets])
    lines += [
        f"Origins of the targets, from the table of section 5 of `{BUDGETS}` and, for the logs at"
        " the limit on deviation rows, from the last table of its section 8:",
        "",
    ]
    origins = {**TARGETS, **{f"rows, {ROW_LOG_NAMES[k]}": b for k, b in ROW_TARGETS.items()}}
    lines += _table(
        ["Log", "Line", "Time", "Memory", "Storage", "First pages"],
        [
            [
                name,
                b.line,
                b.time_origin,
                b.memory_origin,
                b.stored_origin if b.stored_mb is not None else "reported, no target",
                b.pages_origin,
            ]
            for name, b in origins.items()
        ],
    )
    lines += [
        f"The refusals past the limit on deviation rows: the memory target (line"
        f" {ROW_REFUSED_LINE}); the time to the refusal is reported.",
        "",
        f"The import's 2 s and the other request's page target: derived (line {IMPORT_LINE}).",
        "",
        "## Limits and budgets",
        "",
    ]
    lines += _table(["Setting", "Measured", "Statement"], _statements(sections, environments))
    for key in _section_names():
        lines += _section_report(key, sections.get(key))
    for earlier in raw.get("superseded", []):
        for key, value in earlier.items():
            lines += [f"## Superseded: an earlier measurement of {key}", ""]
            if _failed(value):
                lines += [f"It failed: {value['error']}", ""]
            else:
                lines += [
                    "#" + line if line.startswith("## ") else line
                    for line in _section_report(key, value)
                ]
    missing = _absent(sections)
    if missing:
        lines += ["## Not measured", "", *(f"- {k}" for k in missing), ""]
    if raw["environment"].get("trial"):
        lines += ["## Not exercised by this trial", "", *(f"- {x}" for x in NOT_EXERCISED), ""]
    return "\n".join(lines)


def _section_report(key: str, value: Any) -> list[str]:
    if value is None or _failed(value):
        return []
    if key.startswith("log:"):
        return _log_report(key[4:], value)
    if key == DEVIATION_SECTION:
        return _rows_at_limit_report(value)
    if key == "import":
        return _import_report(value)
    if key == "state-sizes":
        return _state_report(value)
    return _long_report(value)


def _environment_report(raw: dict[str, Any]) -> list[str]:
    """The environment of every part of the report: one, or one for each rendered file."""
    parts = raw.get("parts") or [{"environment": raw["environment"]}]
    lines = ["## Environment", ""]
    for part in parts:
        if "file" in part:
            lines += [f"### {part['file']}: {', '.join(part['sections'])}", ""]
        environment = part["environment"]
        lines += _table(["", ""], [[k, v] for k, v in environment.items() if k != "settings"])
        lines += _table(
            ["Setting", "In effect", "Default", "Differs"],
            [
                [name, s["value"], s["default"], "YES" if s["differs"] else ""]
                for name, s in environment.get("settings", {}).items()
            ],
        )
    return lines


# --- running --------------------------------------------------------------------------------------


def _section_names() -> list[str]:
    logs = [f"log:{name}" for name in LOGS]
    return [*logs, DEVIATION_SECTION, "import", "state-sizes", "long-alignment"]


def _commit_of_run() -> str | None:
    """The commit, from git or from PULSE_BENCH_COMMIT; only something that is one is kept."""
    found = str(_shared("benchmark_variants")._commit() or "")
    return found if re.fullmatch(r"[0-9a-f]{7,40}", found) else None


def _container_limit(read: Callable[[str], str]) -> str:
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        if found := read(path).strip():
            if found.isdigit() and int(found) < 2**60:
                return f"{int(found) / GIB:.2f} GiB"
            return "none"
    return "not readable (not in a container)"


def _settings_in_effect(settings: Any) -> dict[str, dict[str, Any]]:
    """Every conformance setting and model limit, by name, with its value and its default."""
    fields = type(settings).model_fields
    names = [n for n in fields if n.startswith(("conformance_", "reference_model_"))]
    return {
        name: {
            "value": getattr(settings, name),
            "default": fields[name].default,
            "differs": getattr(settings, name) != fields[name].default,
        }
        for name in [*names, "max_field_length"]
    }


def _environment(work: Path, trial: bool) -> dict[str, Any]:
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
        "shared_buffers": _sql(ingestion.ADMIN_URL, "SHOW shared_buffers")[0][0],
        "work_mem": _sql(ingestion.ADMIN_URL, "SHOW work_mem")[0][0],
        "container_memory_limit": _container_limit(variants._read),
        "settings": _settings_in_effect(settings),
        "commit": _commit_of_run(),
        "trial": trial,
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
        "free_gib_at_start": round(_free_gib(work), 1),
        "arguments": _redact(" ".join(sys.argv[1:])),
    }


def _stamp() -> str:
    return f"{datetime.now(UTC):%Y%m%dT%H%M%S}"


def _write(raw: dict[str, Any], work: Path, stem: str) -> None:
    work.mkdir(parents=True, exist_ok=True)
    text = json.dumps(raw, indent=1, default=str)
    text = re.sub(r"\b([A-Za-z][\w+.-]*://)[^\s\"]*@", r"\1***@", text)
    (work / f"{stem}.json").write_text(text + "\n")
    (work / f"{stem}.md").write_text(_report(json.loads(text)))


def _guarded(sections: dict[str, Any], key: str, measure: Callable[[], Any]) -> None:
    """A section that fails is recorded and the next one still runs."""
    try:
        sections[key] = measure()
    except Exception as error:  # noqa: BLE001  # recorded, reported, and the exit code says so
        _say(f"{key}: FAILED, {_safe(error)}")
        sections[key] = {"error": _safe(error)}


NOT_EXERCISED = (
    "times, memory and storage at 1,000,000 events (100,000 for the parallel log), and so every"
    " target and limit that depends on size",
    "a third run of a series; a series repeated because of its times (the repeat itself runs once,"
    " forced, for itsm-changes)",
    "the time and memory limits of a state size",
    "lists behind a budget that 10,000 events do not reach (they are asked for and answer empty)",
    "the deviation rows at the limit as set (the trial runs that section with"
    f" {TRIAL_DEVIATION_EVENTS:,} events and the limit lowered in proportion)",
    "--only, a failed section, a page stopped by the statement timeout, --drop-leftovers with a"
    " database left over",
    "three runs for each state size",
    "the space checks at their full-run values",
    "rendering several files with superseded sections",
)


def _conclude(raw: dict[str, Any]) -> int:
    """The last lines: PASS with what is recorded, or what stands against it with its rows."""
    sections = raw["sections"]
    words = _verdict(raw)
    sys.stdout.write(f"{_both_kinds(raw)}\n")
    if "FAILED" in words:
        sys.stdout.write("FAILED\n" + "".join(f"  {p}\n" for p in _problems(sections)))
    if "MATERIAL" in words:
        sys.stdout.write("MATERIAL\n")
    recorded = [t for t in _targets(sections) if t.status.startswith("recorded")]
    for status, rows in (("material", _material(raw)), ("recorded", recorded)):
        for t in rows:
            note = f" ({t.note})" if t.note else ""
            sys.stdout.write(
                f"  {status}: {t.measure}, {t.what}: {t.measured}, target {t.target}{note}\n"
            )
    if "INCOMPLETE" in words:
        sys.stdout.write("INCOMPLETE\n" + "".join(f"  not run: {k}\n" for k in _absent(sections)))
    if words == ["PASS"]:
        sys.stdout.write("PASS\n")
    return STATUS[words[0]]


def _run(args: argparse.Namespace) -> int:
    work, models = args.work.resolve(), args.models.resolve()
    chosen = args.only or _section_names()
    unknown = sorted(set(chosen) - set(_section_names()))
    if unknown:
        msg = f"unknown section(s) {unknown}; choose from {_section_names()}"
        raise SystemExit(msg)
    if args.trial:
        chosen = _section_names()
    _admin_address()  # refused here, before anything, when its query names a database
    with _run_lock(work):
        return _measure(args, chosen, work, models)


def _measure(args: argparse.Namespace, chosen: list[str], work: Path, models: Path) -> int:
    _require_space(work, NEEDED_GIB_TRIAL if args.trial else NEEDED_GIB_FULL)
    # Every name carries the time: nothing of an earlier run is overwritten.
    kind = "trial" if args.trial else "rerun" if args.only else "phase-06-conformance"
    stem = f"{kind}-{_stamp()}"
    raw: dict[str, Any] = {"environment": _environment(work, args.trial), "sections": {}}
    sections = raw["sections"]
    runs = TRIAL_RUNS if args.trial else RUNS

    def log(name: str) -> Any:
        _require_space(work, NEEDED_GIB_TRIAL if args.trial else NEEDED_GIB_PER_LOG)
        events = min(TRIAL_EVENTS, LOGS[name].events) if args.trial else LOGS[name].events
        repeat = args.trial and name == "itsm-changes"
        return _measure_log(name, LOGS[name], events, work, models, runs, repeat)

    for key in chosen:
        if key.startswith("log:"):
            _guarded(sections, key, lambda: log(key[4:]))  # noqa: B023  # called at once
        elif key == DEVIATION_SECTION:
            _guarded(sections, key, lambda: _measure_deviation_rows(work, args.trial, runs))
        elif key == "import":
            import_runs = TRIAL_RUNS if args.trial else RUNS
            _guarded(
                sections,
                key,
                lambda: _measure_import(work, models, import_runs),  # noqa: B023
            )
        elif key == "state-sizes":
            size_runs = 1 if args.trial else RUNS
            _guarded(
                sections,
                key,
                lambda: _measure_state_sizes(work, STATE_SIZES, size_runs),  # noqa: B023
            )
        else:
            _guarded(sections, key, lambda: _measure_long(work, models))
        _write(raw, work, stem)  # after every section, so that a stopped run keeps what it has
    sys.stdout.write(f"report: {work / stem}.md\nraw: {work / stem}.json\n")
    if args.trial:  # the report writer of a later round, and the listing of leftovers
        _render([work / f"{stem}.json"], work, "trial-rendered", conclude=False)
        _handle_leftovers(work, drop=False)
        sys.stdout.write("not exercised by this trial:\n")
        sys.stdout.write("".join(f"  {line}\n" for line in NOT_EXERCISED))
    return _conclude(raw)


def _render(
    paths: list[Path],
    work: Path,
    kind: str = "phase-06-conformance-rendered",
    conclude: bool = True,
) -> int:
    """One report from earlier raw files, with its verdict and that verdict's exit status."""
    merged: dict[str, Any] = {"environment": {}, "sections": {}, "superseded": [], "parts": []}
    for path in paths:
        raw = json.loads(path.read_text())
        merged["environment"] = merged["environment"] or raw["environment"]
        merged["parts"] += raw.get("parts") or [
            {
                "file": path.name,
                "environment": raw["environment"],
                "sections": list(raw["sections"]),
            }
        ]
        merged["superseded"] += raw.get("superseded", [])
        for key, value in raw["sections"].items():
            if key in merged["sections"]:
                merged["superseded"].append({key: merged["sections"][key]})
            merged["sections"][key] = value
    if len({bool(part["environment"].get("trial")) for part in merged["parts"]}) > 1:
        msg = "trial files and full files are not mixed in one report"
        raise SystemExit(msg)
    stem = f"{kind}-{_stamp()}"
    _write(merged, work, stem)
    sys.stdout.write(f"report: {work / stem}.md\n")
    return _conclude(merged) if conclude else 0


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
    parser.add_argument("--trial", action="store_true", help="every section at small size")
    parser.add_argument("--leftovers", action="store_true", help="list databases left behind")
    parser.add_argument("--drop-leftovers", action="store_true", help="drop those databases")
    parser.add_argument("--self-test", action="store_true", help="check the redaction")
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
    try:
        if args.child:  # its parent redacts what it prints
            sys.stdout.write(json.dumps(_run_child(json.loads(args.child)), default=str) + "\n")
            return 0
        output: Any = _Redacting(sys.stdout)
        errors: Any = _Redacting(sys.stderr)
        sys.stdout, sys.stderr = output, errors
        return _dispatch(args)
    except Exception:  # noqa: BLE001  # printed here, redacted, not by the interpreter
        sys.stderr.write(_redact(traceback.format_exc()))
        return 1


def _dispatch(args: argparse.Namespace) -> int:
    if args.self_test:
        return _self_test()
    if args.drop_leftovers:
        with _run_lock(args.work.resolve()):
            return _handle_leftovers(args.work.resolve(), drop=True)
    if args.leftovers:
        return _handle_leftovers(args.work.resolve(), drop=False)
    if args.render:
        return _render(args.render, args.work)
    if args.documents:
        return _write_documents(args.documents, args.models)
    if args.generate_only:
        at_limit = {spec.scenario: spec for spec in ROW_LOGS.values()}
        for name, spec in {**LOGS, **at_limit, "long-alignment": LONG_LOG}.items():
            events = spec.events if args.events is None else min(args.events, spec.events)
            if spec is LONG_LOG:
                events = spec.events
            if name in at_limit:  # smaller than this, no case of the whole sequence fits
                events = max(events, 10 * LONG_STEPS)
            path = args.work / f"log-{name}-{events}.csv"
            # No settings are read here: the rows are half the events, the proportion of the
            # two limits' defaults.
            found = _write_log(spec, events, path, events // 2 if name in at_limit else 0)
            sys.stdout.write(f"{name}: {json.dumps(found)}\n")
        return 0
    return _run(args)


if __name__ == "__main__":
    raise SystemExit(main())
