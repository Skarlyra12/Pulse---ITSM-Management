"""Adversarial provenance benchmark (review finding F-09).

Builds a log designed to stress transition provenance: one very frequent activity ``A``
(8 events in each of 50,000 cases), frequent ``B`` and ``C``, and in one extra case, at
the very end of the canonical case order, two rare transitions:

* ``A → Z``: a rare pair whose *target* is rare;
* ``A → C``: a rare pair between two *frequent* activities (the worst case: both ends
  have tens of thousands of events).

It then imports the log, discovers the model, and for each transition:

1. times the first page (100 rows) of the production provenance queries, three times;
2. records ``EXPLAIN (ANALYZE, BUFFERS)`` for the source-driven formulation (scan the
   source activity's events, look up each one's successor) and the target-driven one
   (scan the target's events, look up each one's predecessor).

Usage (from the repository root, with ``make services`` running):

    uv run --project apps/api python scripts/benchmark_provenance.py

Prints a JSON report. It records measurements; nothing here is a target.
"""

import asyncio
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from benchmark_discovery import _import, _request, _settings  # same directory
from benchmark_ingestion import GENERATED, _drop_database, _environment, _fresh_database

CASES = 50_000
REPEATS = 8

PAIR_SQL = {
    # Production formulation: each source event, then its successor in the case.
    "source_driven": """
        SELECT s.case_id, s.source_sequence, n.source_sequence
        FROM event s
        CROSS JOIN LATERAL (
            SELECT f.activity, f.source_sequence FROM event f
            WHERE f.dataset_id = s.dataset_id AND f.case_id = s.case_id
              AND (f.timestamp, f.source_sequence) > (s.timestamp, s.source_sequence)
            ORDER BY f.timestamp, f.source_sequence LIMIT 1
        ) n
        WHERE s.dataset_id = :d AND s.activity = :a AND n.activity = :b
        ORDER BY s.case_id, s.timestamp, s.source_sequence LIMIT 101
    """,
    # Alternative: each target event, then its predecessor in the case.
    "target_driven": """
        SELECT t.case_id, p.source_sequence, t.source_sequence
        FROM event t
        CROSS JOIN LATERAL (
            SELECT f.activity, f.source_sequence FROM event f
            WHERE f.dataset_id = t.dataset_id AND f.case_id = t.case_id
              AND (f.timestamp, f.source_sequence) < (t.timestamp, t.source_sequence)
            ORDER BY f.timestamp DESC, f.source_sequence DESC LIMIT 1
        ) p
        WHERE t.dataset_id = :d AND t.activity = :b AND p.activity = :a
        ORDER BY t.case_id, t.timestamp, t.source_sequence LIMIT 101
    """,
}


def _write_log(path: Path) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["case_id,activity,timestamp,lifecycle"]
    for case in range(CASES):
        trace = ["A"] * REPEATS + ["B", "C"]
        lines += [
            f"case-{case:06d},{activity},2026-01-01T{step // 60:02d}:{step % 60:02d}:00+00:00,"
            for step, activity in enumerate(trace)
        ]
    # Sorts after every other case: the worst position for a scan in case order.
    rare = ["A", "Z", "A", "C"]
    lines += [
        f"zzz-rare,{activity},2026-01-01T00:{step:02d}:00+00:00,"
        for step, activity in enumerate(rare)
    ]
    path.write_text("\n".join(lines) + "\n")


async def _time_service(
    database_url: str, model_id: uuid.UUID, edges: dict[str, uuid.UUID]
) -> dict[str, Any]:
    from pulse.database import create_engine, create_sessionmaker  # noqa: PLC0415
    from pulse.modules.discovery import service  # noqa: PLC0415

    settings = _settings(database_url).model_copy(update={"provenance_timeout_ms": 60_000})
    engine = create_engine(settings)
    timings: dict[str, Any] = {}
    try:
        for name, edge in edges.items():
            for query in ("transition_pairs", "transition_cases"):
                runs = []
                for _ in range(3):
                    async with create_sessionmaker(engine)() as session:
                        started = time.perf_counter()
                        rows, _ = await getattr(service, query)(
                            session, settings, model_id, edge, after=None, limit=100
                        )
                        runs.append(round((time.perf_counter() - started) * 1000, 1))
                timings[f"{name}.{query}"] = {"ms": runs, "rows": len(rows)}
    finally:
        await engine.dispose()
    return timings


def _explain(
    database_url: str, dataset_id: uuid.UUID, pairs: dict[str, tuple[str, str]]
) -> dict[str, Any]:
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url)
    plans: dict[str, Any] = {}
    with engine.connect() as connection:
        for name, (source, target) in pairs.items():
            for formulation, sql in PAIR_SQL.items():
                rows = connection.execute(
                    text("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql),
                    {"d": dataset_id, "a": source, "b": target},
                ).scalar_one()
                plan = rows[0]
                plans[f"{name}.{formulation}"] = {
                    "execution_ms": round(plan["Execution Time"], 1),
                    "shared_buffers_hit": plan["Plan"].get("Shared Hit Blocks"),
                    "shared_buffers_read": plan["Plan"].get("Shared Read Blocks"),
                    "rows": plan["Plan"].get("Actual Rows"),
                    "top_node": plan["Plan"]["Node Type"],
                }
    engine.dispose()
    return plans


def _run_discovery(database_url: str, job_id: uuid.UUID) -> uuid.UUID:
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    from pulse.modules.discovery.pipeline import DiscoveryPipeline  # noqa: PLC0415

    engine = create_engine(database_url)
    DiscoveryPipeline(engine, _settings(database_url)).run(job_id)
    with engine.connect() as connection:
        model_id: uuid.UUID = connection.execute(
            text("SELECT model_id FROM discovery_job WHERE id = :j"), {"j": job_id}
        ).scalar_one()
    engine.dispose()
    return model_id


def _explain_covering(
    database_url: str, dataset_id: uuid.UUID, pairs: dict[str, tuple[str, str]]
) -> dict[str, Any]:
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.execute(
            text(
                "CREATE INDEX ix_bench_trace_covering ON event"
                " (dataset_id, case_id, timestamp, source_sequence) INCLUDE (activity)"
            )
        )
        connection.execute(text("VACUUM ANALYZE event"))
    engine.dispose()
    return _explain(database_url, dataset_id, pairs)


def _edges(database_url: str, model_id: uuid.UUID) -> dict[tuple[str, str], uuid.UUID]:
    from sqlalchemy import create_engine, text  # noqa: PLC0415

    engine = create_engine(database_url)
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT s.activity, t.activity, e.edge_id FROM process_model_transition e"
                " JOIN process_model_activity s ON s.model_id = e.model_id"
                "  AND s.node_id = e.source_node_id"
                " JOIN process_model_activity t ON t.model_id = e.model_id"
                "  AND t.node_id = e.target_node_id WHERE e.model_id = :m"
            ),
            {"m": model_id},
        ).all()
    engine.dispose()
    return {(source, target): edge for source, target, edge in rows}


def main() -> int:
    source = GENERATED / "bench-provenance-adversarial" / "events.csv"
    _write_log(source)
    name, url = _fresh_database()
    try:
        environment = _environment(url)
        dataset_id = _import(url, source)
        job_id, _status, _ms = asyncio.run(_request(url, dataset_id))
        model_id = _run_discovery(url, job_id)
        edges = _edges(url, model_id)
        cases = {
            "frequent_A_to_A": ("A", "A"),
            "rare_A_to_Z_rare_target": ("A", "Z"),
            "rare_A_to_C_frequent_ends": ("A", "C"),
        }
        report = {
            "environment": environment,
            "log": {"cases": CASES + 1, "events_of_A": CASES * REPEATS + 2},
            "service_first_page": asyncio.run(
                _time_service(url, model_id, {k: edges[v] for k, v in cases.items()})
            ),
            "explain": _explain(url, dataset_id, cases),
            # Alternative evaluated: a covering trace-order index, so the neighbour
            # lookup can be answered from the index alone.
            "explain_with_covering_index": _explain_covering(url, dataset_id, cases),
        }
    finally:
        _drop_database(name)
    sys.stdout.write(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
