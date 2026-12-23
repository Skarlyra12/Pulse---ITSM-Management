"""Migration rehearsal (FM-01): run by ``migration-rehearsal.sh`` in a one-off API container,
against a database that the shell script created for this run and removes afterwards.

Steps, one line of output each:

1. ``upgrade(FROM)``: the schema that the development database has now;
2. seed a few synthetic rows with plain SQL (no ORM model: the models are those of the head,
   not of FROM). Each table is tried on its own. A table that exists at FROM and has rows in
   this script but did not take them is a FAIL: its data would be compared empty, which
   proves nothing. A table for which this script has no rows is listed as compared empty;
3. snapshot every table that exists at FROM (columns with type, length, precision, scale,
   default, identity and generation expression; constraints; indexes; row count and an
   order-independent checksum of the rows), and the functions and triggers;
4. ``upgrade(head)``: every earlier table, function and trigger must be exactly as before,
   and no trigger may be new on an earlier table;
5. ``downgrade(FROM)``: the whole snapshot must equal the first one;
6. ``upgrade(head)`` again: as after step 4.

A step that raises is one FAIL line and ends the rehearsal.

Not covered by the snapshot: views and materialised views, sequences and their values,
privileges and ownership, row-level security policies, types and extensions, and anything
outside the ``public`` schema. A migration that touches one of these needs its own check.

It never connects to the development database. The address comes from the container's
``PULSE_DATABASE_URL`` with only the database name replaced, and the name must be the one
that the shell script made up (``pulse_rehearsal_<digits>_<digits>``).

Environment: ``REHEARSAL_DB``, ``REHEARSAL_FROM``. Exit codes: 0 PASS, 1 FAIL, 5 refused
(not a rehearsal database, not a fresh one, or not a revision). Alembic is imported only
when the rehearsal runs, so the functions below can be tested without it.
"""

import os
import re
import sys
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

ALEMBIC_INI = "/app/alembic.ini"  # where the API image keeps it
REHEARSAL_NAME = re.compile(r"pulse_rehearsal_[0-9]+_[0-9]+")
REVISION = re.compile(r"[A-Za-z0-9_]+")
BIND = re.compile(r"(?<![:\w\\]):(\w+)(?!:)")  # a bound parameter, as SQLAlchemy reads it
REFUSED = 5  # not 2: the shell script uses 2 for wrong arguments

Snapshot = dict[str, dict[Any, Any]]
Migrate = Callable[[str, str], None]  # ("upgrade" or "downgrade", revision)


class RefusedError(Exception):
    """The rehearsal does not start: its target is not a rehearsal database."""


def _say(message: str) -> None:
    sys.stdout.write(message + "\n")
    sys.stdout.flush()


# --- the target -----------------------------------------------------------------------------


def rehearsal_url(application_url: str, database: str) -> URL:
    """The application's address with another database name, or a refusal."""
    if REHEARSAL_NAME.fullmatch(database) is None:
        msg = f"'{database}' is not a rehearsal database (pulse_rehearsal_<digits>_<digits>)"
        raise RefusedError(msg)
    url = make_url(application_url)
    if url.database == database:
        msg = "the rehearsal database is the application's own database"
        raise RefusedError(msg)
    return url.set(drivername="postgresql+psycopg", database=database)


def _check_target(engine: Engine, database: str) -> None:
    """Connected to the named database, and it is as empty as ``createdb`` left it."""
    with engine.connect() as connection:
        current = connection.execute(text("SELECT current_database()")).scalar_one()
        tables = connection.execute(
            text("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
        ).scalar_one()
    if current != database:
        msg = f"connected to '{current}', not to '{database}'"
        raise RefusedError(msg)
    if tables:
        msg = f"'{database}' already has {tables} tables: it is not a fresh rehearsal database"
        raise RefusedError(msg)


# --- synthetic rows ---------------------------------------------------------------------------
#
# Small invented rows, enough to notice a migration that rewrites, drops or reorders what is
# already stored. One entry per table, in dependency order. Column lists are those of the
# revision that created the table.

PARAMETERS: dict[str, Any] = {
    "published": uuid.UUID(int=1),
    "draft": uuid.UUID(int=2),
    "job": uuid.UUID(int=3),
    "model": uuid.UUID(int=4),
    "result": uuid.UUID(int=5),
    "grouping": uuid.UUID(int=6),
    "comparison": uuid.UUID(int=7),
    "event_a": uuid.UUID(int=8),
    "event_b": uuid.UUID(int=9),
    **{f"h{digit}": str(digit) * 64 for digit in range(8)},
}

SEEDS: list[tuple[str, str]] = [
    (
        "dataset",
        """
        INSERT INTO dataset (id, name, version, state, source_filename, source_format,
            source_sha256, source_bytes, ingestion_settings, parser_version, published_at)
        VALUES (:published, 'rehearsal-tickets', 1, 'published', 'events.csv', 'csv', :h0, 1,
                '{}', 'rehearsal', now()),
               (:draft, 'rehearsal-draft', NULL, 'staging', 'events.csv', 'csv', :h0, 1,
                '{}', 'rehearsal', NULL)
        """,
    ),
    # Into the staging dataset: a published one takes no more events.
    (
        "event",
        """
        INSERT INTO event (event_id, dataset_id, source_sequence, case_id, activity,
            timestamp, resource, lifecycle, attributes)
        VALUES (:event_a, :draft, 1, 'C-1', 'Open', '2026-01-05T09:00:00+00:00', 'agent-1',
                'complete', CAST('{"priority": "P2"}' AS jsonb)),
               (:event_b, :draft, 2, 'C-1', 'Close', '2026-01-05T10:30:00+00:00', NULL,
                NULL, NULL)
        """,
    ),
    (
        "ingestion_job",
        """
        INSERT INTO ingestion_job (id, status, dataset_name, source_filename, source_format,
            source_sha256, source_bytes, options, attempts, records_processed, dataset_id)
        VALUES (:job, 'completed', 'rehearsal-draft', 'events.csv', 'csv', :h0, 1, '{}', 1,
                2, :draft)
        """,
    ),
    (
        "ingestion_rejection",
        """
        INSERT INTO ingestion_rejection (job_id, source_sequence, reason, field)
        VALUES (:job, 3, 'missing_value', 'timestamp')
        """,
    ),
    (
        "dataset_lineage",
        "INSERT INTO dataset_lineage (name, last_version) VALUES ('rehearsal-tickets', 1)",
    ),
    (
        "process_model",
        """
        INSERT INTO process_model (id, dataset_id, cache_key, dataset_fingerprint, algorithm,
            algorithm_version, schema_version, config, events, cases, activities,
            transitions, checksum)
        VALUES (:model, :published, :h1, :h2, 'dfg', '1.0.0', 1, CAST('{}' AS jsonb), 9, 3,
                2, 1, :h2)
        """,
    ),
    (
        "analytics_result",
        """
        INSERT INTO analytics_result (id, dataset_id, model_id, cache_key,
            dataset_fingerprint, model_checksum, algorithm, algorithm_version,
            schema_version, config, summary, case_throughput, observed_span, checksum)
        VALUES (:result, :published, :model, :h3, :h4, :h4, 'performance', '1.0.0', 1,
                CAST('{"a": 1}' AS jsonb), CAST('{"b": [1, 2]}' AS jsonb),
                CAST('{}' AS jsonb), CAST('{}' AS jsonb), :h4)
        """,
    ),
    (
        "variant_grouping",
        """
        INSERT INTO variant_grouping (id, dataset_id, cache_key, dataset_fingerprint,
            checksum, algorithm, algorithm_version, schema_version, config, events, steps,
            other_events, cases, cases_with_steps, cases_with_other_events,
            order_dependent_cases, variants, activities, library_versions)
        VALUES (:grouping, :published, :h5, :h6, :h6, 'variant-grouping', '1.0.0', 1,
                CAST('{}' AS jsonb), 1, 1, CAST('{}' AS jsonb), 1, 1, 0, 0, 1, 1,
                CAST('{}' AS jsonb))
        """,
    ),
    ("variant_activity", "INSERT INTO variant_activity VALUES (:grouping, 1, 'Open', 1, 0)"),
    (
        "variant",
        "INSERT INTO variant VALUES (:grouping, 1, 1, 1, false, 1, 0, 1, 1, 1, ARRAY[1])",
    ),
    ("variant_case", "INSERT INTO variant_case VALUES (:grouping, 'C-1', 1, 0, 0, 0, NULL)"),
    (
        "variant_job",
        """
        INSERT INTO variant_job (id, dataset_id, kind, status, cache_key,
            dataset_fingerprint, algorithm, algorithm_version, config, attempts)
        SELECT :grouping, dataset_id, 'grouping', 'completed', cache_key,
            dataset_fingerprint, algorithm, algorithm_version, config, 1
        FROM variant_grouping WHERE id = :grouping
        """,
    ),
    (
        "variant_comparison",
        """
        INSERT INTO variant_comparison (id, grouping_id, cache_key, checksum, algorithm,
            algorithm_version, schema_version, filter_a, filter_b, max_steps,
            compared_steps, limit_reached, totals, library_versions)
        VALUES (:comparison, :grouping, :h7, :h7, 'variant-comparison', '1.0.0', 1,
                CAST('{}' AS jsonb), CAST('{}' AS jsonb), 1, 0, false, CAST('{}' AS jsonb),
                CAST('{}' AS jsonb))
        """,
    ),
    (
        "variant_comparison_item",
        "INSERT INTO variant_comparison_item "
        "VALUES (:comparison, 1, 1, 'common', 1, 1, 0, 0, NULL, false)",
    ),
]


def _tables(connection: Connection) -> list[str]:
    found = connection.execute(
        text(
            "SELECT table_name FROM information_schema.tables"
            " WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
            " AND table_name <> 'alembic_version' ORDER BY table_name"
        )
    )
    return [str(row[0]) for row in found]


def _seed(engine: Engine) -> dict[str, str]:
    """Table name to the reason it has no rows, for every table that could not be seeded."""
    not_seeded: dict[str, str] = {}
    with engine.begin() as connection:
        existing = set(_tables(connection))
        for table, statement in SEEDS:
            if table not in existing:
                continue  # created by a later revision: nothing to protect yet
            used = {name: PARAMETERS[name] for name in BIND.findall(statement)}
            try:
                with connection.begin_nested():  # a savepoint: a refusal undoes this table only
                    connection.execute(text(statement), used)
            except SQLAlchemyError as error:
                not_seeded[table] = str(getattr(error, "orig", error)).strip().split("\n")[0]
    return not_seeded


# --- snapshots --------------------------------------------------------------------------------


def _quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _table_snapshot(connection: Connection, table: str) -> dict[str, Any]:
    name = {"t": table}
    columns = connection.execute(
        text(
            "SELECT column_name, ordinal_position, data_type, udt_name, is_nullable,"
            " column_default, character_maximum_length, collation_name, numeric_precision,"
            " numeric_scale, datetime_precision, is_identity, identity_generation,"
            " is_generated, generation_expression"
            " FROM information_schema.columns"
            " WHERE table_schema = 'public' AND table_name = :t ORDER BY ordinal_position"
        ),
        name,
    )
    constraints = connection.execute(
        text(
            "SELECT c.conname, pg_get_constraintdef(c.oid) FROM pg_constraint AS c"
            " JOIN pg_class AS r ON r.oid = c.conrelid"
            " WHERE r.relnamespace = 'public'::regnamespace AND r.relname = :t"
            " ORDER BY c.conname"
        ),
        name,
    )
    indexes = connection.execute(
        text(
            "SELECT indexname, indexdef FROM pg_indexes"
            " WHERE schemaname = 'public' AND tablename = :t ORDER BY indexname"
        ),
        name,
    )
    # Every row as text, hashed, and the hashes joined in their own order: the same rows give
    # the same checksum whatever order the table returns them in.
    rows = connection.execute(
        text(
            "SELECT count(*),"  # noqa: S608  # a table name from the catalog, quoted
            " coalesce(md5(string_agg(md5(t::text), '' ORDER BY md5(t::text))), '')"
            f" FROM {_quoted(table)} AS t"
        )
    ).one()
    return {
        "columns": [tuple(row) for row in columns],
        "constraints": [tuple(row) for row in constraints],
        "indexes": [tuple(row) for row in indexes],
        "rows": int(rows[0]),
        "checksum": str(rows[1]),
    }


def _snapshot(engine: Engine) -> Snapshot:
    with engine.connect() as connection:
        tables = {table: _table_snapshot(connection, table) for table in _tables(connection)}
        functions = connection.execute(
            text(
                "SELECT p.oid::regprocedure::text, pg_get_functiondef(p.oid) FROM pg_proc AS p"
                " WHERE p.pronamespace = 'public'::regnamespace AND p.prokind = 'f'"
            )
        )
        triggers = connection.execute(
            text(
                "SELECT r.relname, g.tgname, pg_get_triggerdef(g.oid) FROM pg_trigger AS g"
                " JOIN pg_class AS r ON r.oid = g.tgrelid"
                " WHERE r.relnamespace = 'public'::regnamespace AND NOT g.tgisinternal"
            )
        )
        return {
            "tables": tables,
            "functions": {str(row[0]): str(row[1]) for row in functions},
            "triggers": {(str(row[0]), str(row[1])): str(row[2]) for row in triggers},
        }


def _named(name: Any) -> str:
    return ".".join(name) if isinstance(name, tuple) else str(name)


def differences(before: Snapshot, after: Snapshot, *, exact: bool) -> list[str]:
    """What of ``before`` is not the same in ``after``: gone, or changed and in which part.

    With ``exact`` (after the way back) everything that is new is reported too. Without it
    (after an upgrade) new tables and functions are what a migration is for, but a new
    trigger on a table that existed before changes how that table behaves, and is reported.
    """
    found: list[str] = []
    for kind in ("tables", "functions", "triggers"):
        label = kind[:-1]
        for name, earlier in before[kind].items():
            if name not in after[kind]:
                found.append(f"{label} {_named(name)}: gone")
            elif after[kind][name] != earlier:
                later = after[kind][name]
                parts = ["definition"]
                if isinstance(earlier, dict):
                    parts = [part for part in earlier if earlier[part] != later.get(part)]
                    parts += [part for part in later if part not in earlier]
                found.append(f"{label} {_named(name)}: changed ({', '.join(parts)})")
        for name in after[kind]:
            if name in before[kind]:
                continue
            if exact:
                found.append(f"{label} {_named(name)}: left behind")
            elif kind == "triggers" and name[0] in before["tables"]:
                found.append(f"trigger {_named(name)}: new on an earlier table")
    return found


# --- the rehearsal ----------------------------------------------------------------------------


def _version(engine: Engine) -> str:
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT version_num FROM alembic_version")).all()
    return ",".join(sorted(str(row[0]) for row in rows))


def _step(passed: bool, title: str, problems: list[str]) -> bool:
    _say(f"{'ok  ' if passed else 'FAIL'}  {title}")
    for problem in problems:
        _say(f"        {problem}")
    return passed


def _moved(migrate: Migrate, direction: str, revision: str) -> bool:
    """One Alembic step. Whatever it raises becomes one FAIL line, not a traceback."""
    try:
        migrate(direction, revision)
    except Exception as error:  # noqa: BLE001  # any failure of a migration ends the rehearsal
        reason = str(error).strip().split("\n")[0] or "no message"
        return _step(False, f"{direction} to {revision} raised {type(error).__name__}", [reason])
    return True


def seeding_problems(first: Snapshot, not_seeded: dict[str, str]) -> list[str]:
    """Every table that has rows in this script and did not take them."""
    return [
        f"{table}: not seeded ({reason})"
        for table, reason in not_seeded.items()
        if table in first["tables"]
    ]


def rehearse(engine: Engine, migrate: Migrate, start: str) -> bool:
    if not _moved(migrate, "upgrade", start):
        return False
    _say(f"ok    schema at {_version(engine)} (the starting point)")

    not_seeded = _seed(engine)
    first = _snapshot(engine)
    for table, snapshot in first["tables"].items():
        if snapshot["rows"]:
            _say(f"      {table}: {snapshot['rows']} rows")
        elif table not in not_seeded:
            _say(f"      {table}: compared empty (this script has no rows for it)")
    seeded = sum(1 for snapshot in first["tables"].values() if snapshot["rows"])
    problems = seeding_problems(first, not_seeded)
    passed = _step(not problems, f"seeded {seeded} of {len(first['tables'])} tables", problems)
    if not seeded:
        _say("      no table has rows: only the schema is compared")

    if not _moved(migrate, "upgrade", "head"):
        return False
    head = _version(engine)
    upgraded = differences(first, _snapshot(engine), exact=False)
    passed &= _step(not upgraded, f"upgrade to {head}: earlier tables unchanged", upgraded)

    if not _moved(migrate, "downgrade", start):
        return False
    back = differences(first, _snapshot(engine), exact=True)
    if _version(engine) != start:
        back.append(f"schema version is {_version(engine)}, expected {start}")
    passed &= _step(not back, f"back to {start}: everything as at the start", back)

    if not _moved(migrate, "upgrade", "head"):
        return False
    again = differences(first, _snapshot(engine), exact=False)
    if _version(engine) != head:
        again.append(f"schema version is {_version(engine)}, expected {head}")
    passed &= _step(not again, f"upgrade to {head} again: earlier tables unchanged", again)
    return passed


def _alembic(url: URL) -> Migrate:
    """Alembic against the rehearsal database, as ``test_migrations.py`` configures it."""
    from alembic import command  # noqa: PLC0415  # only when the rehearsal runs
    from alembic.config import Config  # noqa: PLC0415

    config = Config(ALEMBIC_INI)
    config.attributes["database_url"] = url.render_as_string(hide_password=False)

    def migrate(direction: str, revision: str) -> None:
        if direction == "upgrade":
            command.upgrade(config, revision)
        else:
            command.downgrade(config, revision)

    return migrate


def main() -> int:
    database = os.environ.get("REHEARSAL_DB", "")
    start = os.environ.get("REHEARSAL_FROM", "")
    try:
        if REVISION.fullmatch(start) is None:
            msg = f"'{start}' is not a revision"
            raise RefusedError(msg)
        url = rehearsal_url(os.environ["PULSE_DATABASE_URL"], database)
        engine = create_engine(url, poolclass=NullPool)
        _check_target(engine, database)
    except RefusedError as refusal:
        _say(f"REFUSED: {refusal}")
        return REFUSED
    try:
        passed = rehearse(engine, _alembic(url), start)
    finally:
        engine.dispose()
    _say("PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
