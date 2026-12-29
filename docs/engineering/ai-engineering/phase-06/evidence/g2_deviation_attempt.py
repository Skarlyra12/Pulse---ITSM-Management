"""The peak of one whole process that checks a log, stage by stage, the invariants included.

Written after the reviewer's check of the limit on deviation rows (ADR-0046, amendment of
2026-12-25), which found that the two earlier measurements leave out the invariants and name
no log with as many forms as cases. Unlike them, this one does not add a figure to the peak of
another run: the log, the forms, the checks, the alignments, the tables, the invariants, the
checksum and the CSV text are all in one process, and each peak is the high-water mark so far.
What it still is not: an attempt of the worker. The log is built in Python and not read from
PostgreSQL, the interpreter is the machine's, and nothing is stored. Writes nothing.

    python3 -I docs/engineering/ai-engineering/phase-06/evidence/g2_deviation_attempt.py SHAPE CASES

SHAPE is one of:
  many      CASES cases of two steps, each a form of its own, against a sequence of 999 activities
  combined  the same, in a log filled to about a million events with cases that conform
  distinct  CASES cases "A, Xi" with every Xi another activity, against the model "A": as many
            forms as cases and one deviation row each
  one       CASES cases of one step against the sequence: one form
"""

import sys

sys.dont_write_bytecode = True

import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import resource  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from datetime import UTC, datetime, timedelta  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path(__file__).resolve().parents[5]
MAX_BYTES = 4 * 1024**3
MAX_SECONDS = 400.0


def _peak():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def _watchdog(began):
    while True:
        time.sleep(0.2)
        if _peak() > MAX_BYTES or time.perf_counter() - began > MAX_SECONDS:
            print(json.dumps({"outcome": "stopped", "peak_mib": round(_peak() / 1024**2), "s": round(time.perf_counter() - began)}), flush=True)
            os._exit(3)


def main(shape, cases):
    began = time.perf_counter()
    threading.Thread(target=_watchdog, args=(began,), daemon=True).start()
    sys.path.insert(0, str(REPO / "apps/api/.venv/lib/python3.12/site-packages"))
    sys.path.insert(0, str(REPO / "apps/api/src"))
    import polars as pl

    from pulse.modules.conformance import engine
    from pulse.modules.conformance.engine.forms import forms

    if shape == "distinct":
        model_doc = {"activity": "A"}
    else:
        names = [f"A{n:03}" for n in range(999)]
        model_doc = {"sequence": [{"activity": n} for n in names]}
    document = {"format": "pulse-process-model", "version": 1, "name": "m", "model": model_doc}
    limits = engine.ModelLimits(max_bytes=262_144, max_blocks=1_000, max_depth=32, max_states=10_000, max_field_length=4_096)
    model = engine.read_document(json.dumps(document).encode(), limits)
    budgets = engine.Budgets(100_000, 10_000_000, 1_000_000, 20_000_000)
    start = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)
    case_ids, activities, stamps = [], [], []
    if shape == "combined":
        # Filled to about a million events with cases that conform to the sequence.
        for case in range((1_000_000 - 2 * cases) // 999):
            for hour, step in enumerate(names):
                case_ids.append(f"K{case:06}")
                activities.append(step)
                stamps.append(start + timedelta(hours=hour))
    for case in range(cases):
        if shape == "distinct":
            steps = ["A", f"X{case:06}"]
        elif shape in ("many", "combined"):
            steps = ["A000", f"X{case:05}"]
        else:
            steps = ["A000"]
        for hour, step in enumerate(steps):
            case_ids.append(f"C{case:06}")
            activities.append(step)
            stamps.append(start + timedelta(hours=hour))
    log = pl.DataFrame(
        {
            "case_id": pl.Series(case_ids, dtype=pl.String),
            "activity": pl.Series(activities, dtype=pl.String),
            "lifecycle": pl.Series([None] * len(case_ids), dtype=pl.String),
            "timestamp": pl.Series(stamps, dtype=pl.Datetime("us", "UTC")),
            "source_sequence": pl.Series(range(1, len(case_ids) + 1), dtype=pl.Int64),
        }
    )
    events = log.height
    del case_ids, activities, stamps
    peak_log = _peak()
    found = forms(log, model.machine().activities)
    del log
    peak_forms = _peak()
    checks = engine.check_forms(found, model, budgets, lambda: None)
    peak_checks = _peak()
    t = time.perf_counter()
    alignments = engine.align_forms(found, checks, model, budgets, lambda: None)
    align_s = time.perf_counter() - t
    peak_aligned = _peak()
    result = engine.assemble(found, checks, alignments, model, budgets)
    case_count = found.cases.height
    del found, checks, alignments
    peak_built = _peak()
    t = time.perf_counter()
    problems = engine.violations(result, model, events=events, cases=case_count)
    violations_s = time.perf_counter() - t
    peak_verified = _peak()
    result.checksum()
    peak_digested = _peak()
    as_rows = result.deviations.select(pl.lit(str(uuid.uuid4())).alias("result_id"), pl.all())
    buffer = io.BytesIO()
    as_rows.write_csv(buffer, include_header=False, null_value="", quote_style="non_numeric")
    buffer.getvalue()
    peak_written = _peak()

    def mib(v):
        return round(v / 1024**2)

    print(
        json.dumps(
            {
                "shape": shape,
                "events": events,
                "cases": case_count,
                "forms": result.forms.height,
                "rows": result.deviations.height,
                "not_listed": result.totals.forms_not_listed_form + result.totals.forms_not_listed_result,
                "problems": len(problems),
                "peak_log_mib": mib(peak_log),
                "peak_forms_mib": mib(peak_forms),
                "peak_checks_mib": mib(peak_checks),
                "peak_aligned_mib": mib(peak_aligned),
                "peak_built_mib": mib(peak_built),
                "peak_verified_mib": mib(peak_verified),
                "peak_digested_mib": mib(peak_digested),
                "peak_csv_mib": mib(peak_written),
                "align_s": round(align_s, 1),
                "violations_s": round(violations_s, 1),
                "total_s": round(time.perf_counter() - began, 1),
            }
        ),
        flush=True,
    )
    os._exit(0)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
