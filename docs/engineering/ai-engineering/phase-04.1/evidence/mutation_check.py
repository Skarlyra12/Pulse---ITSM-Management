"""Phase 04.1 (T7): one mutant per correction; the tests must fail for each.

Method of the EP-04 kit (benchmarks/ep04/mutants.py): write the mutant into the tracked file,
run the tests that guard the correction, restore the file in a ``finally``. A mutant is
"caught" when the test command exits non-zero. Run from the repository root, with
PostgreSQL and Redis up for the API tests:

    python3 -I docs/engineering/ai-engineering/phase-04.1/evidence/mutation_check.py

Exit status 0 only when every mutant is caught and the tracked files are unchanged.
"""

import subprocess
import sys
from pathlib import Path

API = ["uv", "run", "--project", "apps/api", "pytest", "-q", "-x", "--no-cov", "-p", "no:cacheprovider"]
WEB = ["npm", "run", "test", "-w", "@pulse/web", "--"]
SRC = "apps/api/src/pulse/"
ANALYTICS_TESTS = ["apps/api/tests/integration/test_analytics.py"]
ENGINE_TESTS = ["apps/api/tests/unit/test_analytics_engine.py"]

# name: (file, old text, new text, test command)
MUTANTS: dict[str, tuple[str, str, str, list[str]]] = {
    "TB-02 a start paired at the last instant is a last-event candidate again": (
        SRC + "modules/analytics/engine/temporal.py",
        "at_last = (ts == ts.last()) & candidate",
        "at_last = ts == ts.last()",
        [*API, *ENGINE_TESTS, *ANALYTICS_TESTS, "-k", "tie or fixture or reference or property"],
    ),
    "R-2 the written order alone decides again which start leaves the candidates": (
        SRC + "modules/analytics/engine/lifecycle.py",
        "if policy is ResourcePolicy.IGNORE:",
        "if policy in ResourcePolicy:",
        [*API, *ENGINE_TESTS, *ANALYTICS_TESTS, "-k", "order or fixture"],
    ),
    "R-2 among several starts, a complete without a resource is ignored": (
        SRC + "modules/analytics/engine/lifecycle.py",
        '((none_named | only_own) & ((pl.col("starts") == 1) | (pl.col("unnamed") == 0)))',
        "(none_named | only_own)",
        [*API, *ENGINE_TESTS, "-k", "order"],
    ),
    "R-2 a complete without a resource is not counted at the instant": (
        SRC + "modules/analytics/engine/lifecycle.py",
        'pl.len().alias("completes")',
        'by.count().alias("completes")',
        [*API, *ENGINE_TESTS, "-k", "order"],
    ),
    "R-2 over-conservative: every start beside two completes or more stays a candidate": (
        SRC + "modules/analytics/engine/lifecycle.py",
        ".join(completes, on=instant)\n",
        '.join(completes.filter(pl.col("completes") == 1), on=instant)\n',
        [*API, *ENGINE_TESTS, *ANALYTICS_TESTS, "-k", "order or fixture"],
    ),
    "S-3 the settled starts are grouped by case and instant, forgetting the activity": (
        SRC + "modules/analytics/engine/lifecycle.py",
        '    instant = ["case_id", "activity", "ts"]\n'
        "    starts = (\n"
        '        executions.filter(pl.col("start_ts").is_not_null())\n'
        '        .group_by("case_id", "activity", pl.col("start_ts").alias("ts"))\n'
        '        .agg(pl.len().alias("starts"))\n'
        "    )\n",
        '    instant = ["case_id", "ts"]\n'
        "    starts = (\n"
        '        executions.filter(pl.col("start_ts").is_not_null())\n'
        '        .group_by("case_id", pl.col("start_ts").alias("ts"))\n'
        '        .agg(pl.len().alias("starts"))\n'
        "    )\n",
        [*API, *ENGINE_TESTS, "-k", "two_end_activities"],
    ),
    "TB-03 the unknown-activity detail names the submitted activities again": (
        SRC + "modules/analytics/service.py",
        'detail = f"{count} declared activities are not activities of this model."',
        'detail = f"{count} declared activities are not: {sorted(unknown)}"',
        [*API, *ANALYTICS_TESTS, "-k", "validated_before"],
    ),
    "TB-05 the provenance timeout is not set on the drill-down queries": (
        SRC + "modules/analytics/service.py",
        'await session.execute(text(f"SET LOCAL statement_timeout = {int(timeout_ms)}"))',
        'await session.execute(text("SELECT 1"))',
        [*API, *ANALYTICS_TESTS, "-k", "outlasts_the_provenance_timeout"],
    ),
    "TB-07 analytics integer cursor keys are not bounded": (
        SRC + "modules/analytics/api.py",
        "not 0 <= value <= INT32_MAX",
        "value < 0",
        [*API, *ANALYTICS_TESTS, "-k", "forged_integer_cursor"],
    ),
    "TB-07 discovery rank cursors are not bounded": (
        SRC + "modules/discovery/api.py",
        "not 0 <= rank <= INT32_MAX",
        "rank < 0",
        [*API, *ANALYTICS_TESTS, "apps/api/tests/integration/test_discovery.py", "-k", "forged"],
    ),
    "TB-07 the 64-bit range check of decode_cursor is dropped": (
        SRC + "pagination.py",
        "or any(isinstance(part, int) and not _INT64_MIN <= part <= _INT64_MAX for part in key)",
        "",
        [*API, "apps/api/tests/unit/test_pagination.py", *ANALYTICS_TESTS, "-k", "cursor"],
    ),
    "TB-07 a negative longest-first cursor is accepted": (
        SRC + "modules/analytics/api.py",
        "and after[0] >= 0\n",
        "\n",
        [*API, *ANALYTICS_TESTS, "-k", "negative_longest"],
    ),
    "TB-08 the waiting cell no longer names its earlier execution": (
        "apps/web/src/app/analytics/[id]/activities/[nodeId]/ExecutionTable.tsx",
        "{row.previous_completion ? (",
        "{false ? (",
        [*WEB, "src/components/analytics/analytics.test.tsx"],
    ),
    "R-1 the waiting cell falls back to the row's own activity again": (
        "apps/web/src/app/analytics/[id]/activities/[nodeId]/ExecutionTable.tsx",
        "{waitingSource(row.previous_completion)}",
        "{waitingSource({ ...row.previous_completion, activity: row.previous_completion.activity ?? row.activity })}",
        [*WEB, "src/components/analytics/analytics.test.tsx"],
    ),
    "TB-10 a failed end list renders as an empty list": (
        "apps/web/src/app/models/[id]/analytics/RequestAnalytics.tsx",
        "{failed ? (",
        "{false ? (",
        [*WEB, "src/app/models/[id]/analytics/page.test.tsx"],
    ),
    "TB-10 the request is not blocked while the end list is unreadable": (
        "apps/web/src/app/models/[id]/analytics/RequestAnalytics.tsx",
        "disabled={busy || endsFailed}",
        "disabled={busy}",
        [*WEB, "src/app/models/[id]/analytics/page.test.tsx"],
    ),
    "TB-10 the results table drops the engine version": (
        "apps/web/src/app/models/[id]/analytics/page.tsx",
        "{result.algorithm} {result.algorithm_version}",
        "{result.algorithm}",
        [*WEB, "src/app/models/[id]/analytics/page.test.tsx"],
    ),
}


def main() -> int:
    results: dict[str, str] = {}
    only_web = "--web-only" in sys.argv  # the web mutants need no services
    for name, (path, old, new, command) in MUTANTS.items():
        if only_web and command[0] != "npm":
            continue
        target = Path(path)
        original = target.read_text()
        try:
            if original.count(old) != 1:
                results[name] = f"NOT APPLIED ({original.count(old)} matches)"
                continue
            target.write_text(original.replace(old, new))
            run = subprocess.run(command, capture_output=True, text=True, check=False)
            lines = (run.stdout + run.stderr).splitlines()
            summary = [ln.strip() for ln in lines if ln.strip().startswith(("Tests ", "FAILED"))
                       or " failed" in ln or " passed" in ln]
            line = summary[-1] if summary else ""
            results[name] = f"{'caught' if run.returncode else 'SURVIVED'} ({line})"
        finally:
            target.write_text(original)
    dirty = subprocess.run(
        ["git", "status", "--short", "--untracked-files=no"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    for name, verdict in results.items():
        print(f"{verdict.split(' ')[0]:11} {name}: {verdict}")
    print("git status --short (tracked):", repr(dirty))
    ok = all(v.startswith("caught") for v in results.values()) and not dirty.strip()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
