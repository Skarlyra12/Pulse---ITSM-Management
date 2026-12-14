"""Ingestion benchmark: 10k, 100k and 1M events through the real pipeline.

For each size this script:

1. generates a synthetic ITSM log (CSV) of at least that many events into
   ``datasets/generated/`` (git-ignored);
2. creates a throwaway PostgreSQL database and migrates it;
3. runs the production ``IngestionPipeline`` in a fresh subprocess, so that peak memory
   reflects one import only, and records wall time, throughput and peak RSS.

With ``--parallel N``, N imports of each size run at the same time, each in its own
process, against one database: the shape of N worker processes busy at once. Every
process reports its own peak; their sum is the resident memory to budget for.

Usage (from the repository root, with ``make services`` running):

    uv run --project apps/api python scripts/benchmark_ingestion.py \\
        [--sizes 10000 100000 1000000] [--parallel 2]

Prints a JSON report. Nothing here is a target; it records a baseline.
"""

import argparse
import hashlib
import json
import os
import platform
import resource
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

REPOSITORY = Path(__file__).resolve().parents[1]
GENERATED = REPOSITORY / "datasets" / "generated"
ALEMBIC_INI = REPOSITORY / "apps" / "api" / "alembic.ini"
ADMIN_URL = os.environ.get(
    "PULSE_BENCH_DATABASE_URL", "postgresql+psycopg://pulse:pulse@127.0.0.1:5432/postgres"
)
MAPPING = {
    "case_id": "case_id",
    "activity": "activity",
    "timestamp": "timestamp",
    "resource": "resource",
    "lifecycle": "lifecycle",
    "attributes": ["priority", "category"],
}
EVENTS_PER_CASE = 5.7  # measured on the ITSM scenario


def _generate(events: int) -> Path:
    from pulse.synthetic.generator import (  # noqa: PLC0415  # app imports stay lazy
        GENERATOR_VERSION,
        to_csv,
    )
    from pulse.synthetic.generator import generate as generate_log  # noqa: PLC0415

    # Keyed by generator version, so a changed generator never reuses a stale file.
    version = GENERATOR_VERSION.replace("/", "-")
    path = GENERATED / f"bench-itsm-{events}-{version}" / "events.csv"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        log = generate_log("itsm", int(events / EVENTS_PER_CASE) + 1, seed=events)
        path.write_bytes(to_csv(log))
    return path


def _fresh_database() -> tuple[str, str]:
    admin = create_engine(make_url(ADMIN_URL), isolation_level="AUTOCOMMIT")
    name = f"pulse_bench_{uuid.uuid4().hex[:8]}"
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    url = make_url(ADMIN_URL).set(database=name).render_as_string(hide_password=False)
    config = Config(str(ALEMBIC_INI))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    return name, url


def _drop_database(name: str) -> None:
    admin = create_engine(make_url(ADMIN_URL), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    admin.dispose()


def _run_one(source: Path, database_url: str, upload_dir: Path) -> dict[str, Any]:
    """Runs inside the subprocess: one import, measured."""
    from pulse.config import Settings  # noqa: PLC0415
    from pulse.modules.ingestion.models import IngestionJob, JobStatus  # noqa: PLC0415
    from pulse.modules.ingestion.options import IngestionOptions  # noqa: PLC0415
    from pulse.modules.ingestion.pipeline import IngestionPipeline  # noqa: PLC0415
    from pulse.modules.ingestion.uploads import staged_path  # noqa: PLC0415

    settings = Settings.model_validate(
        {
            "database_url": database_url,
            "redis_url": "redis://127.0.0.1:6379/15",
            "upload_dir": upload_dir,
            "log_level": "WARNING",
        }
    )
    engine = create_engine(database_url)
    job_id = uuid.uuid4()
    staged = staged_path(upload_dir, job_id)
    staged.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, staged)
    options = IngestionOptions.model_validate({"dataset_name": "bench", "mapping": MAPPING})
    with engine.begin() as connection:
        connection.execute(
            IngestionJob.__table__.insert().values(  # type: ignore[attr-defined]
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
    baseline_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    started = time.perf_counter()
    outcome = IngestionPipeline(engine, settings).run(job_id)
    elapsed = time.perf_counter() - started
    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with engine.connect() as connection:
        events = connection.scalar(
            text(
                "SELECT count(*) FROM event e JOIN ingestion_job j ON e.dataset_id = j.dataset_id"
                " WHERE j.id = :job_id"
            ),
            {"job_id": job_id},
        )
    engine.dispose()
    scale = 1 if sys.platform == "darwin" else 1024  # ru_maxrss: bytes on macOS, KiB on Linux
    return {
        "outcome": outcome.value,
        "events": events,
        "seconds": round(elapsed, 2),
        "events_per_second": round((events or 0) / elapsed),
        "peak_rss_mib": round(peak_rss * scale / 2**20, 1),
        "rss_before_mib": round(baseline_rss * scale / 2**20, 1),
    }


def _environment(database_url: str) -> dict[str, Any]:
    import polars  # noqa: PLC0415

    engine = create_engine(database_url)
    with engine.connect() as connection:
        postgres = connection.scalar(text("SHOW server_version"))
    engine.dispose()
    cpu = platform.processor()
    if sys.platform == "darwin":
        cpu = subprocess.run(
            ["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        memory = int(
            subprocess.run(
                ["/usr/sbin/sysctl", "-n", "hw.memsize"],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.strip()
            or 0
        )
    else:
        memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "cpu": cpu,
        "logical_cpus": os.cpu_count(),
        "memory_gib": round(memory / 2**30, 1),
        "python": platform.python_version(),
        "polars": polars.__version__,
        "postgresql": postgres,
        "postgresql_runs_in": "Docker (compose service), same host",
    }


def _measure(source: Path, url: str, parallel: int) -> list[dict[str, Any]]:
    command_line = [sys.executable, __file__, "--run", str(source), url, str(GENERATED / "uploads")]
    processes = [
        subprocess.Popen(command_line, stdout=subprocess.PIPE, text=True)  # noqa: S603
        for _ in range(parallel)
    ]
    measured = []
    for process in processes:
        stdout, _ = process.communicate()
        if process.returncode != 0:
            raise subprocess.CalledProcessError(process.returncode, command_line)
        measured.append(json.loads(stdout.strip().splitlines()[-1]))
    return measured


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sizes", type=int, nargs="+", default=[10_000, 100_000, 1_000_000])
    parser.add_argument("--parallel", type=int, default=1, help="concurrent imports per size")
    parser.add_argument("--run", nargs=3, metavar=("SOURCE", "DATABASE_URL", "UPLOAD_DIR"))
    args = parser.parse_args()
    if args.run:  # subprocess mode
        source, url, upload_dir = args.run
        sys.stdout.write(json.dumps(_run_one(Path(source), url, Path(upload_dir))) + "\n")
        return 0

    results: list[dict[str, Any]] = []
    environment: dict[str, Any] = {}
    for size in args.sizes:
        source = _generate(size)
        name, url = _fresh_database()
        try:
            environment = environment or _environment(url)
            started = time.perf_counter()
            imports = _measure(source, url, args.parallel)
            elapsed = time.perf_counter() - started
            result: dict[str, Any] = {
                "requested_events": size,
                "file_mib": round(source.stat().st_size / 2**20, 1),
            }
            if args.parallel == 1:
                result |= imports[0]
            else:
                result |= {
                    "parallel": args.parallel,
                    "wall_seconds": round(elapsed, 2),
                    "sum_of_peak_rss_mib": round(sum(i["peak_rss_mib"] for i in imports), 1),
                    "imports": imports,
                }
            results.append(result)
            sys.stderr.write(f"{size}: {result}\n")
        finally:
            _drop_database(name)
    sys.stdout.write(json.dumps({"environment": environment, "results": results}, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
