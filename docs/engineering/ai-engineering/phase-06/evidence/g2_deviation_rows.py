"""What the deviation rows of one result cost a worker, by their number. Writes nothing.

Measured for the limit on deviation rows (ADR-0046, amendment of 2026-12-25; TB-38). Each
size runs in a process of its own, stopped by a watchdog at about 3 GiB or 120 s:

1. the engine's own ``_deviation_rows`` builds the table: one form of ``cost`` deviations
   (one extra step, the others missing) and ``rows / cost`` cases;
2. the engine's own ``table_digest`` reads the whole table, as the checksum does;
3. the table becomes the text that the publication copies into PostgreSQL: the result's ID
   in front, CSV in memory, and the copy of that buffer that is written. These lines repeat
   ``_as_rows`` and ``_copy_frame`` of ``pulse.modules.conformance.pipeline``, which this
   interpreter cannot import (it has no PostgreSQL driver).

The peak is the process's high-water mark so far (``ru_maxrss``), so each stage includes the
ones before it. Not measured here: the invariants, the events of the log (a million events
are in memory in a real attempt until the forms are built), and PostgreSQL itself. The
benchmark measures a whole attempt in the container.

Run from the repository root, with an interpreter that can load the packages of the API's
virtual environment:

    python3 -I docs/engineering/ai-engineering/phase-06/evidence/g2_deviation_rows.py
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
from pathlib import Path  # noqa: E402

REPO = Path(__file__).resolve().parents[5]
MAX_BYTES = 3 * 1024**3
MAX_SECONDS = 120.0
SIZES = (
    (250_000, 10),
    (500_000, 10),
    (1_000_000, 10),
    (1_000_000, 1000),
    (2_000_000, 10),
    (3_000_000, 10),
    (10_000_000, 10),
)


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


def one(rows: int, cost: int) -> None:
    began = time.perf_counter()
    threading.Thread(target=_watchdog, args=(began,), daemon=True).start()
    sys.path.insert(0, str(REPO / "apps/api/.venv/lib/python3.12/site-packages"))
    sys.path.insert(0, str(REPO / "apps/api/src"))
    from types import SimpleNamespace

    import polars as pl

    from pulse.modules.conformance.engine import canonical, result

    cases = rows // cost
    found = SimpleNamespace(
        cases=pl.DataFrame(
            {
                "case_id": pl.Series([f"CASE-{i:07d}" for i in range(cases)], dtype=pl.String),
                "form_number": pl.Series([1] * cases, dtype=pl.Int32),
                "first_step": pl.Series(range(cases), dtype=pl.Int64),
            }
        ),
        step_events=pl.DataFrame({"event": pl.Series(range(1, cases + 1), dtype=pl.Int32)}),
    )
    moves = [(1, 1, "extra", 1, 0, None, None)]
    moves += [(1, place, "missing", place, None, 0, None) for place in range(2, cost + 1)]
    alignments = SimpleNamespace(
        deviations=pl.DataFrame(moves, schema=result._DEVIATION_COLUMNS, orient="row")
    )
    baseline = _peak()

    started = time.perf_counter()
    table = result._deviation_rows(found, alignments)
    built = time.perf_counter()
    peak_built = _peak()

    canonical.table_digest(table)
    digested = time.perf_counter()
    peak_digested = _peak()

    as_rows = table.select(pl.lit(str(uuid.uuid4())).alias("result_id"), pl.all())
    buffer = io.BytesIO()
    as_rows.write_csv(buffer, include_header=False, null_value="", quote_style="non_numeric")
    text = buffer.getvalue()
    written = time.perf_counter()
    peak_written = _peak()

    def mib(value: int) -> int:
        return round(value / 1024**2)

    print(
        json.dumps(
            {
                "outcome": "measured",
                "rows": table.height,
                "cases": cases,
                "cost": cost,
                "baseline_mib": mib(baseline),
                "peak_after_building_mib": mib(peak_built),
                "peak_after_digest_mib": mib(peak_digested),
                "peak_after_csv_mib": mib(peak_written),
                "added_bytes_per_row": round((peak_written - baseline) / table.height),
                "csv_mib": mib(len(text)),
                "build_s": round(built - started, 2),
                "digest_s": round(digested - built, 2),
                "csv_s": round(written - digested, 2),
            }
        ),
        flush=True,
    )
    os._exit(0)


def table() -> None:
    print(f"python {platform.python_version()} on {sys.platform} {platform.machine()}")
    for rows, cost in SIZES:
        command = [sys.executable, "-I", str(Path(__file__).resolve()), str(rows), str(cost)]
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
        one(int(sys.argv[1]), int(sys.argv[2]))
    else:
        table()
