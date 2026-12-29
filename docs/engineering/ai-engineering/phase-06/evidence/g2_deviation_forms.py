"""What the deviation rows of one result cost a worker, by the forms that they come from.
Writes nothing.

Measured for the limit on deviation rows (ADR-0046, amendment of 2026-12-25; TB-38), beside
``g2_deviation_rows.py``, which has one form with many cases and starts from its finished
alignment. Here the engine's own stages run, because the alignment stage holds each deviation of a
form as an entry of a list before any table exists. The model is a sequence of 999 activities.
Two shapes give about the same number of rows:

- ``one form``: every case has the first activity only, so it misses 998;
- ``many forms``: every case also has an activity of its own, so it is a form of its own, with
  one extra step and 998 missing ones.

Each run is a process of its own, stopped by a watchdog at about 3 GiB or 120 s:

1. ``forms`` and ``check_forms``. The peak after them is the baseline;
2. ``align_forms``, then ``assemble``, then the checksum of the result;
3. the deviation table becomes the text that the publication copies into PostgreSQL. These lines
   repeat ``_as_rows`` and ``_copy_frame`` of ``pulse.modules.conformance.pipeline``, which this
   interpreter cannot import (it has no PostgreSQL driver).

The peak is the process's high-water mark so far (``ru_maxrss``), so each stage includes the
ones before it. Not measured here: the invariants, a log of many events (these logs have about
2,000 at most), and PostgreSQL itself. The benchmark measures a whole attempt in the container.

Run from the repository root, with an interpreter that can load the packages of the API's
virtual environment:

    python3 -I docs/engineering/ai-engineering/phase-06/evidence/g2_deviation_forms.py
"""

import sys

sys.dont_write_bytecode = True

import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
import resource  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from datetime import UTC, datetime, timedelta  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path(__file__).resolve().parents[5]
MAX_BYTES = 3 * 1024**3
MAX_SECONDS = 120.0
ACTIVITIES = 999
ONE_FORM, MANY_FORMS = "one form", "many forms"
RUNS = 2
# The most cases whose rows stay within 500,000 and within 1,000,000.
SIZES = ((ONE_FORM, 501), (MANY_FORMS, 500), (ONE_FORM, 1_002), (MANY_FORMS, 1_001))


def _peak() -> int:
    """Bytes on macOS, where this was run; kilobytes on Linux."""
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def _watchdog(began: float) -> None:
    while True:
        time.sleep(0.2)
        if _peak() > MAX_BYTES or time.perf_counter() - began > MAX_SECONDS:
            stopped = {"outcome": "stopped", "peak_mib": round(_peak() / 1024**2)}
            print(json.dumps(stopped), flush=True)
            os._exit(3)


def _nothing() -> None:
    """No lease to renew."""


def one(shape: str, cases: int) -> None:
    began = time.perf_counter()
    threading.Thread(target=_watchdog, args=(began,), daemon=True).start()
    sys.path.insert(0, str(REPO / "apps/api/.venv/lib/python3.12/site-packages"))
    sys.path.insert(0, str(REPO / "apps/api/src"))

    import polars as pl

    from pulse.modules.conformance import engine
    from pulse.modules.conformance.engine.forms import forms

    names = [f"A{number:03}" for number in range(ACTIVITIES)]
    document = {
        "format": "pulse-process-model",
        "version": 1,
        "name": "sequence",
        "model": {"sequence": [{"activity": name} for name in names]},
    }
    limits = engine.ModelLimits(
        max_bytes=262_144,
        max_blocks=1_000,
        max_depth=32,
        max_states=10_000,
        max_field_length=4_096,
    )
    model = engine.read_document(json.dumps(document).encode(), limits)
    budgets = engine.Budgets(100_000, 10_000_000, 1_000_000, 20_000_000)
    start = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)
    events = []
    for case in range(cases):
        steps = [names[0]] if shape == ONE_FORM else [names[0], f"X{case:05}"]
        for hour, step in enumerate(steps):
            at = start + timedelta(hours=hour)
            events.append((f"C{case:05}", step, None, at, len(events) + 1))
    log = pl.DataFrame(
        events,
        schema={
            "case_id": pl.String,
            "activity": pl.String,
            "lifecycle": pl.String,
            "timestamp": pl.Datetime("us", "UTC"),
            "source_sequence": pl.Int64,
        },
        orient="row",
    )
    found = forms(log, model.machine().activities)
    checks = engine.check_forms(found, model, budgets, _nothing)
    baseline = _peak()

    started = time.perf_counter()
    alignments = engine.align_forms(found, checks, model, budgets, _nothing)
    aligned = time.perf_counter()
    peak_aligned = _peak()

    result = engine.assemble(found, checks, alignments, model, budgets)
    del found, checks, alignments  # as the pipeline does
    built = time.perf_counter()
    peak_built = _peak()

    result.checksum()
    digested = time.perf_counter()
    peak_digested = _peak()

    table = result.deviations
    as_rows = table.select(pl.lit(str(uuid.uuid4())).alias("result_id"), pl.all())
    buffer = io.BytesIO()
    as_rows.write_csv(buffer, include_header=False, null_value="", quote_style="non_numeric")
    text = buffer.getvalue()
    peak_written = _peak()

    def mib(value: int) -> int:
        return round(value / 1024**2)

    print(
        json.dumps(
            {
                "outcome": "measured",
                "shape": shape,
                "rows": table.height,
                "forms": result.forms.height,
                "cases": cases,
                "baseline_mib": mib(baseline),
                "peak_after_aligning_mib": mib(peak_aligned),
                "peak_after_building_mib": mib(peak_built),
                "peak_after_digest_mib": mib(peak_digested),
                "peak_after_csv_mib": mib(peak_written),
                "added_mib": mib(peak_written - baseline),
                "csv_mib": mib(len(text)),
                "align_s": round(aligned - started, 2),
                "build_s": round(built - aligned, 2),
                "digest_s": round(digested - built, 2),
            }
        ),
        flush=True,
    )
    os._exit(0)


def table() -> None:
    print(f"python {platform.python_version()} on {sys.platform} {platform.machine()}")
    for shape, cases in SIZES:
        for _ in range(RUNS):
            command = [sys.executable, "-I", str(Path(__file__).resolve()), shape, str(cases)]
            try:
                done = subprocess.run(
                    command, capture_output=True, text=True, timeout=MAX_SECONDS + 30, check=False
                )
                lines = done.stdout.strip().splitlines()
                line = lines[-1] if lines else "no output: " + done.stderr.strip()[-200:]
            except subprocess.TimeoutExpired:
                line = "stopped by the table"
            print(line, flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        one(sys.argv[1], int(sys.argv[2]))
    else:
        table()
