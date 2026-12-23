"""The FM-01 stack commands. First read as text: what the scripts may reach is fixed in the
files, so a change that widens it fails here. Then run: the application commands against a
stand-in ``docker`` that records its arguments, and the functions of the rehearsal program
on values made up here. Nothing in this file talks to Docker or to a database."""

import ast
import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPOSITORY = Path(__file__).parents[4]
STACK = REPOSITORY / "scripts" / "stack"
SHELL_SCRIPTS = sorted(STACK.glob("*.sh"))
COMMANDS = [
    "app-refresh",
    "app-stop",
    "db-report",
    "db-report-role",
    "migration-rehearsal",
    "bench-variants",
]
# Every Compose subcommand that a script uses. `down`, `rm`, `kill` and `restart` are not here.
COMPOSE_SUBCOMMANDS = {"build", "up", "stop", "exec", "run", "ps"}
APP_SERVICES = "api worker scheduler web"


def _code(path: Path) -> str:
    """The script without its comment lines (a comment may name what the code may not do)."""
    return "\n".join(
        line for line in path.read_text().splitlines() if not line.lstrip().startswith("#")
    )


def _sql_statements(path: Path) -> list[str]:
    lines = [line.split("--")[0] for line in path.read_text().splitlines()]
    return [statement.strip() for statement in "\n".join(lines).split(";") if statement.strip()]


def test_the_expected_scripts_exist() -> None:
    assert [path.name for path in SHELL_SCRIPTS] == sorted(
        [*(f"{command}.sh" for command in COMMANDS), "lib.sh", "validate.sh"]
    )


@pytest.mark.parametrize("script", SHELL_SCRIPTS, ids=lambda path: path.name)
def test_every_script_goes_through_the_pinned_compose_call(script: Path) -> None:
    code = _code(script)
    if script.name == "lib.sh":
        assert code.count("docker compose") == 1
        assert 'dc() {\n    docker compose -p pulse -f compose.yaml "$@"\n}' in code
        return
    assert script.read_text().startswith("#!/bin/sh\n")
    assert '. "$(dirname -- "$0")/lib.sh"' in code
    assert "docker compose" not in code
    assert "docker-compose" not in code
    # The only direct Docker call is the read-only inspection in the validation.
    direct = re.findall(r"\bdocker\s+([a-z-]+)", code)
    assert direct == (["inspect"] if script.name == "validate.sh" else [])


def test_the_library_clears_what_could_redirect_compose_or_docker() -> None:
    code = _code(STACK / "lib.sh")
    unset = re.search(r"^unset ((?:[^\\\n]|\\\n)+)$", code, re.MULTILINE)
    assert unset is not None
    assert set(unset.group(1).replace("\\\n", " ").split()) == {
        "COMPOSE_FILE",
        "COMPOSE_PROJECT_NAME",
        "COMPOSE_PROFILES",
        "COMPOSE_ENV_FILES",
        "COMPOSE_PATH_SEPARATOR",
        "COMPOSE_BAKE",
        "DOCKER_HOST",
        "DOCKER_CONTEXT",
        "DOCKER_CONFIG",
        "DOCKER_TLS_VERIFY",
        "DOCKER_CERT_PATH",
        "BUILDKIT_HOST",
    }
    assert code.index("unset COMPOSE_FILE") < code.index("dc() {")
    assert f'APP_SERVICES="{APP_SERVICES}"' in code
    assert "REPORT_ROLE=pulse_report" in code


@pytest.mark.parametrize("script", SHELL_SCRIPTS, ids=lambda path: path.name)
def test_only_the_allowed_compose_subcommands_are_used(script: Path) -> None:
    used = set(re.findall(r"\bdc\s+([a-z]+)", _code(script)))
    assert used <= COMPOSE_SUBCOMMANDS


@pytest.mark.parametrize("script", SHELL_SCRIPTS, ids=lambda path: path.name)
def test_no_script_can_remove_containers_volumes_or_other_databases(script: Path) -> None:
    code = _code(script)
    for forbidden in (r"\bdown\b", r"--volumes", r"--force", r"\bprune\b", r"docker\s+volume"):
        assert re.search(forbidden, code) is None, forbidden
    # Two folders are made anew, each named in full: the benchmark's program folder inside
    # its container, and the stand-in folder of the validation. No other recursive removal.
    reviewed = {
        "bench-variants.sh": "rm -rf /out/work/scripts\n",
        "validate.sh": 'rm -rf "$WORK/fakebin"\n',
    }.get(script.name)
    if reviewed is not None:
        assert code.count(reviewed) == 1
        code = code.replace(reviewed, "")
    assert "rm -r" not in code
    # `-v` is psql's variable flag, or one of the two mounts of the benchmark: never Compose's
    # volume removal, which exists only for the subcommands that are not allowed at all.
    for line in code.splitlines():
        if re.search(r"(^|\s)-v\s", line):
            assert "-v ON_ERROR_STOP=1" in line or script.name == "bench-variants.sh", line
    if script.name != "migration-rehearsal.sh":
        assert "dropdb" not in code
        assert "createdb" not in code
        assert "DROP DATABASE" not in code.upper()


def test_the_rehearsal_drops_only_the_database_it_created() -> None:
    code = _code(STACK / "migration-rehearsal.sh")
    assert code.count("dropdb") == 1
    assert code.count("createdb") == 1
    assert 'database="pulse_rehearsal_$(date +%s)_$$"' in code
    guard = code.index("pulse_rehearsal_*)")
    drop = code.index("dropdb")
    assert code.index('case "$database" in') < guard < drop < code.index("esac", drop)
    assert 'dropdb --if-exists -U "$POSTGRES_USER" "$REHEARSAL_DB"' in code
    assert code.index("trap remove_rehearsal_database EXIT") < code.index("createdb")
    assert "api python - <scripts/stack/migration_rehearsal.py" in code


def test_the_rehearsal_program_refuses_other_databases() -> None:
    program = (STACK / "migration_rehearsal.py").read_text()
    assert 're.compile(r"pulse_rehearsal_[0-9]+_[0-9]+")' in program
    assert "REHEARSAL_NAME.fullmatch(database) is None" in program
    # No model of the head and nothing from the tests: neither fits the schema at FROM.
    assert re.search(r"^\s*(from|import)\s+(pulse|tests)\b", program, re.MULTILINE) is None


@pytest.mark.parametrize("name", ["app-refresh.sh", "app-stop.sh"])
def test_the_application_commands_never_name_the_schema_job(name: str) -> None:
    code = _code(STACK / name)
    assert re.search(r"\bmigrate\b", code) is None
    assert re.search(r"\b(postgres|redis)\b", code.replace("require_postgres", "")) is None


def test_app_refresh_starts_the_four_services_without_dependencies() -> None:
    code = _code(STACK / "app-refresh.sh")
    assert "dc build api web\n" in code
    assert "dc up -d --no-deps --wait $APP_SERVICES\n" in code
    assert re.findall(r"\bdc\s+([a-z]+)", code) == ["build", "up"]
    refusal = code.index("exit 3")
    assert code.index("dc build") < refusal < code.index("dc up")
    assert code.index("dc up") < code.index("exit 4")
    assert "make up" in code


def test_app_stop_stops_the_four_services_and_nothing_else() -> None:
    code = _code(STACK / "app-stop.sh")
    assert re.findall(r"\bdc\b.*", code) == ["dc stop $APP_SERVICES"]


def test_the_report_is_one_read_only_transaction_of_selects() -> None:
    statements = _sql_statements(STACK / "db-report.sql")
    assert statements[0] == "BEGIN TRANSACTION READ ONLY"
    assert statements[1] == "SET LOCAL statement_timeout = '10s'"
    assert statements[-1] == "COMMIT"
    middle = statements[2:-1]
    assert len(middle) == 2
    for statement in middle:
        assert statement.startswith("SELECT ")
        written = re.search(
            r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|GRANT|COPY|CALL|DO|INTO|SET)\b",
            statement,
            re.IGNORECASE,
        )
        assert written is None, statement
    text = "\n".join(statements)
    for needed in (
        "pg_database_size",
        "numbackends",
        "NOT d.datistemplate",
        "alembic_version",
        "count(*)::text FROM dataset",
        "count(*)::text FROM event",
    ):
        assert needed in text
    for placeholder in ("$", ":'", "\\"):  # no psql variable, no shell text, no meta-command
        assert placeholder not in (STACK / "db-report.sql").read_text()


def test_the_report_runs_the_fixed_file_as_the_report_role() -> None:
    code = _code(STACK / "db-report.sh")
    assert re.findall(r"\bdc\s+([a-z]+)", code) == ["exec"]
    assert 'exec psql -X -v ON_ERROR_STOP=1 -U "$REPORT_ROLE" -d "$POSTGRES_DB"' in code
    assert "<scripts/stack/db-report.sql" in code
    assert "POSTGRES_USER" not in code


def test_the_report_role_can_read_three_things_and_write_nothing() -> None:
    statements = _sql_statements(STACK / "db-report-role.sql")
    text = " ".join(" ".join(statements).split())
    for attribute in (
        "LOGIN",
        "NOSUPERUSER",
        "NOCREATEDB",
        "NOCREATEROLE",
        "NOREPLICATION",
        "NOBYPASSRLS",
        "NOINHERIT",
        "CONNECTION LIMIT 2",
        "PASSWORD NULL",
    ):
        pattern = rf"ALTER ROLE pulse_report WITH [A-Z0-9 ]*\b{attribute}\b"
        assert re.search(pattern, text), attribute
    assert "ALTER ROLE pulse_report SET default_transaction_read_only = on" in text
    assert "ALTER ROLE pulse_report SET statement_timeout = '10s'" in text
    grants = [statement for statement in statements if statement.startswith("GRANT")]
    assert grants == [
        "GRANT SELECT ON alembic_version TO pulse_report",
        "GRANT SELECT (id) ON dataset TO pulse_report",
        "GRANT SELECT (event_id) ON event TO pulse_report",
    ]


def test_the_makefile_recipes_are_one_script_each() -> None:
    lines = (REPOSITORY / "Makefile").read_text().splitlines()
    assert "# --- Stack commands with fixed recipes (FM-01) ---" in lines
    for command in COMMANDS:
        target = next(i for i, line in enumerate(lines) if line.startswith(f"{command}:"))
        assert lines[target - 1] == f".PHONY: {command}"
        assert re.fullmatch(rf"{command}: ## \S.*", lines[target])  # no prerequisite
        assert lines[target + 1] == f"\t@sh scripts/stack/{command}.sh"
        assert lines[target + 2] == ""  # the recipe is that one line
        # Defined once: a second rule for the same name would add to it or replace it.
        rules = [line for line in lines if line[:1] not in ("\t", "#") and ":" in line]
        named = [line for line in rules if command in line.split(":")[0].split()]
        assert named == [lines[target]]


def test_the_makefile_cannot_swap_the_shell_or_pull_in_another_file() -> None:
    lines = (REPOSITORY / "Makefile").read_text().splitlines()
    names = r"-?include|sinclude|\.RECIPEPREFIX|\.SHELLFLAGS|\.ONESHELL|SHELL"
    assert [line for line in lines if re.match(rf"\s*({names})\b", line)] == []


@pytest.mark.parametrize("script", SHELL_SCRIPTS, ids=lambda path: path.name)
def test_only_the_library_sets_the_services_and_the_role(script: Path) -> None:
    """A line ``APP_SERVICES="postgres"`` in app-stop.sh would stop the database."""
    code = _code(script)
    # `-e REPORT_ROLE="$REPORT_ROLE"` hands the value to a container; it assigns nothing here.
    assigned = re.findall(r"(?<!-e )\b(APP_SERVICES|REPORT_ROLE)=", code)
    if script.name == "lib.sh":
        assert assigned == ["APP_SERVICES", "REPORT_ROLE"]
        assert f'readonly APP_SERVICES="{APP_SERVICES}"' in code
        assert "readonly REPORT_ROLE=pulse_report" in code
        return
    assert assigned == []
    other_ways = r"\b(unset|read|export|local|readonly)\s[^\n;]*\b(APP_SERVICES|REPORT_ROLE)\b"
    assert re.search(other_ways, code) is None
    assert re.search(r"\bfor\s+(APP_SERVICES|REPORT_ROLE)\b", code) is None


def test_the_benchmark_mounts_three_files_read_only_and_one_output_folder() -> None:
    code = _code(STACK / "bench-variants.sh")
    mounts = re.findall(r"^\s*-v (\S+)", code, re.MULTILINE)
    assert mounts == [
        '"$ROOT/scripts/benchmark_variants.py":/repo/scripts/benchmark_variants.py:ro',
        '"$ROOT/scripts/benchmark_ingestion.py":/repo/scripts/benchmark_ingestion.py:ro',
        '"$ROOT/apps/api/alembic.ini":/repo/apps/api/alembic.ini:ro',
        '"$ROOT/dist/bench":/out',
    ]
    assert code.index("[ -L dist ]") < code.index("dc run")  # no link as the writable mount
    assert code.count("dc run") == 1  # the whole suite in one container run
    assert "pulse:pulse" not in code  # no credential: the address is derived in the container
    assert 'PULSE_BENCH_DATABASE_URL="postgresql+psycopg://${address%/*}/postgres"' in code


def test_the_benchmark_selection_is_the_whole_committed_suite() -> None:
    """The fixed list names every grouping log and every T12 log of the benchmark script."""
    tree = ast.parse((REPOSITORY / "scripts" / "benchmark_variants.py").read_text())
    values: dict[str, ast.expr] = {}
    target: ast.expr
    value: ast.expr | None
    for node in tree.body:
        if isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        elif isinstance(node, ast.Assign):
            target, value = node.targets[0], node.value
        else:
            continue
        if isinstance(target, ast.Name) and value is not None:
            values[target.id] = value
    datasets: list[tuple[str, int]] = ast.literal_eval(values["DATASETS"])
    logs = values["T12_LOGS"]
    assert isinstance(logs, ast.Dict)
    expected = [f"{scenario}:{events}" for scenario, events in datasets]
    expected += [f"t12:{ast.literal_eval(key)}" for key in logs.keys if key is not None]

    code = _code(STACK / "bench-variants.sh")
    assert re.findall(r"--only (\S+)", code) == expected
    assert len(expected) == 16


# --- the application commands, run against a stand-in docker ------------------------------------

SH = shutil.which("sh")
needs_sh = pytest.mark.skipif(SH is None, reason="no `sh` on the PATH: the scripts cannot run")
PINNED = "compose -p pulse -f compose.yaml "
REVISION_A = "aaaaaaaaaaaa"
REVISION_B = "bbbbbbbbbbbb"

# Records every call, one line each, and answers the four questions the scripts ask. The
# first question about the schema version gets one answer and every later one another.
STAND_IN = """#!/bin/sh
here='{here}'
printf '%s\\n' "$*" >>"$here/calls"
case "$*" in
    *" ps --status running --services") echo postgres ;;
    *" build "*) ;;
    *" alembic heads") echo "{head} (head)" ;;
    *" exec "*psql*)
        asked=$(cat "$here/asked" 2>/dev/null || echo 0)
        asked=$((asked + 1))
        echo "$asked" >"$here/asked"
        if [ "$asked" -eq 1 ]; then echo "{first}"; else echo "{later}"; fi
        ;;
    *" up "* | *" stop "*) ;;
    *)
        echo "stand-in docker: unexpected call: $*" >&2
        exit 97
        ;;
esac
"""


def _run(
    folder: Path,
    script: str,
    *arguments: str,
    head: str = REVISION_A,
    first: str = REVISION_A,
    later: str = REVISION_A,
) -> tuple[int, list[str]]:
    """Exit code and recorded docker calls of one real script, with only the stand-in to call."""
    assert SH is not None
    bin_folder = folder / "bin"
    bin_folder.mkdir()
    stand_in = bin_folder / "docker"
    stand_in.write_text(STAND_IN.format(here=folder, head=head, first=first, later=later))
    stand_in.chmod(0o700)
    path = f"{bin_folder}:/usr/bin:/bin"
    assert shutil.which("docker", path=path) == str(stand_in)  # no real docker can answer
    done = subprocess.run(  # noqa: S603  # a script of this repository, fixed arguments
        [SH, str(STACK / script), *arguments],
        env={"PATH": path, "HOME": str(folder)},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    calls = folder / "calls"
    return done.returncode, calls.read_text().splitlines() if calls.exists() else []


# Every call is compared whole. A changed word in one of them is a changed command: reading
# the head with `alembic upgrade head; alembic heads` would migrate the shared database.
ASK_RUNNING = PINNED + "ps --status running --services"
BUILD = PINNED + "build api web"
ASK_HEAD = PINNED + "run --rm --no-deps -T api alembic heads"
ASK_VERSION = (
    PINNED + "exec -T -e REPORT_ROLE=pulse_report postgres sh -c "  # noqa: S608  # compared, not run
    'psql -X -At -U "$REPORT_ROLE" -d "$POSTGRES_DB" -c "select version_num from alembic_version"'
)
START = PINNED + "up -d --no-deps --wait api worker scheduler web"
BEFORE_START = [ASK_RUNNING, BUILD, ASK_HEAD, ASK_VERSION]


@needs_sh
def test_app_refresh_refuses_when_the_schema_versions_differ(tmp_path: Path) -> None:
    status, calls = _run(tmp_path, "app-refresh.sh", first=REVISION_B, later=REVISION_B)

    assert status == 3
    assert calls == BEFORE_START  # asked, then nothing started


@needs_sh
def test_app_refresh_restarts_the_four_services_and_nothing_else(tmp_path: Path) -> None:
    status, calls = _run(tmp_path, "app-refresh.sh")

    assert status == 0
    assert calls == [*BEFORE_START, START, ASK_VERSION]
    assert [call for call in calls if "migrate" in call or "upgrade" in call] == []


@needs_sh
def test_app_refresh_fails_loudly_when_the_schema_version_changed(tmp_path: Path) -> None:
    status, calls = _run(tmp_path, "app-refresh.sh", later=REVISION_B)

    assert status == 4
    assert calls == [*BEFORE_START, START, ASK_VERSION]


@needs_sh
def test_app_stop_makes_one_call(tmp_path: Path) -> None:
    status, calls = _run(tmp_path, "app-stop.sh")

    assert status == 0
    assert calls == [PINNED + "stop api worker scheduler web"]


@needs_sh
@pytest.mark.parametrize("name", [*(f"{command}.sh" for command in COMMANDS), "validate.sh"])
def test_an_argument_is_refused_before_docker_is_called(tmp_path: Path, name: str) -> None:
    status, calls = _run(tmp_path, name, "unexpected")

    assert status == 2
    assert calls == []


@needs_sh
@pytest.mark.parametrize("arguments", [["--from"], ["--to", "abc"], ["--from", "a;b"]])
def test_the_rehearsal_takes_only_a_revision(tmp_path: Path, arguments: list[str]) -> None:
    status, calls = _run(tmp_path, "migration-rehearsal.sh", *arguments)

    assert status == 2
    assert calls == []


# --- the rehearsal program: its functions, without Alembic and without a database ----------------

REHEARSAL = STACK / "migration_rehearsal.py"
APPLICATION_URL = "postgresql://someone:made-up@postgres:5432/pulse"
Snapshot = dict[str, dict[Any, Any]]


@pytest.fixture(scope="module")
def rehearsal() -> ModuleType:
    """The program, loaded from its file. No bytecode is left beside the scripts."""
    spec = importlib.util.spec_from_file_location("fm01_migration_rehearsal", REHEARSAL)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    written = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = written
    return module


def test_the_rehearsal_program_imports_no_alembic_at_the_top() -> None:
    top_level: list[str] = []
    for node in ast.parse(REHEARSAL.read_text()).body:
        if isinstance(node, ast.Import):
            top_level += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            top_level.append(node.module or "")
    assert top_level  # the check below reads something
    assert [name for name in top_level if name.split(".")[0] in ("alembic", "pulse")] == []


@pytest.mark.parametrize(
    "name",
    [
        "pulse",
        "postgres",
        "",
        "pulse_rehearsal_",
        "pulse_rehearsal_1",
        "pulse_rehearsal_abc_1",
        "pulse_rehearsal_1_2x",
        "pulse_rehearsal_1_2\n",
        "pulse_rehearsal_1_2; DROP DATABASE pulse",
        "my_pulse_rehearsal_1_2",
        "PULSE_REHEARSAL_1_2",
    ],
)
def test_the_rehearsal_refuses_a_database_that_is_not_its_own(
    rehearsal: ModuleType, name: str
) -> None:
    with pytest.raises(rehearsal.RefusedError):
        rehearsal.rehearsal_url(APPLICATION_URL, name)


def test_the_rehearsal_address_differs_in_the_database_name_only(rehearsal: ModuleType) -> None:
    url = rehearsal.rehearsal_url(APPLICATION_URL, "pulse_rehearsal_1766400000_4242")

    assert (url.username, url.password, url.host, url.port) == (
        "someone",
        "made-up",
        "postgres",
        5432,
    )
    assert url.database == "pulse_rehearsal_1766400000_4242"
    assert url.drivername == "postgresql+psycopg"


def test_a_refusal_has_its_own_exit_code_and_opens_no_connection(
    rehearsal: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_engine(*_arguments: object, **_options: object) -> None:
        pytest.fail("a refused rehearsal must not create an engine")

    monkeypatch.setattr(rehearsal, "create_engine", no_engine)
    monkeypatch.setenv("PULSE_DATABASE_URL", APPLICATION_URL)
    monkeypatch.setenv("REHEARSAL_DB", "pulse")
    monkeypatch.setenv("REHEARSAL_FROM", REVISION_A)

    assert rehearsal.main() == 5  # not 2: that is the shell script's "wrong arguments"
    assert capsys.readouterr().out.startswith("REFUSED: 'pulse' is not a rehearsal database")


def _table(rows: int = 1, checksum: str = "c-1", column_type: str = "uuid") -> dict[str, Any]:
    return {
        "columns": [("id", 1, column_type)],
        "constraints": [("pk", "PRIMARY KEY (id)")],
        "indexes": [],
        "rows": rows,
        "checksum": checksum,
    }


def _stored() -> Snapshot:
    """Two tables, one function and one trigger: the schema at the starting revision."""
    return {
        "tables": {"dataset": _table(), "event": _table(rows=2, checksum="c-2")},
        "functions": {"reject_update()": "CREATE FUNCTION reject_update() ..."},
        "triggers": {("event", "event_immutable"): "CREATE TRIGGER event_immutable ..."},
    }


@pytest.mark.parametrize("exact", [False, True])
def test_the_same_snapshot_has_no_differences(rehearsal: ModuleType, exact: bool) -> None:
    assert rehearsal.differences(_stored(), _stored(), exact=exact) == []


@pytest.mark.parametrize("exact", [False, True])
def test_what_is_gone_or_changed_is_reported_in_both_comparisons(
    rehearsal: ModuleType, exact: bool
) -> None:
    after = _stored()
    del after["tables"]["event"]
    after["tables"]["dataset"] = _table(rows=3, checksum="other", column_type="text")
    after["functions"]["reject_update()"] = "CREATE FUNCTION reject_update() changed"
    del after["triggers"][("event", "event_immutable")]

    assert rehearsal.differences(_stored(), after, exact=exact) == [
        "table dataset: changed (columns, rows, checksum)",
        "table event: gone",
        "function reject_update(): changed (definition)",
        "trigger event.event_immutable: gone",
    ]


@pytest.mark.parametrize(
    ("part", "changed"),
    [
        ("checksum", _table(checksum="other")),
        ("rows", _table(rows=9)),
        ("columns", _table(column_type="text")),
    ],
)
def test_each_part_of_a_table_is_compared(
    rehearsal: ModuleType, part: str, changed: dict[str, Any]
) -> None:
    after = _stored()
    after["tables"]["dataset"] = changed

    found = rehearsal.differences(_stored(), after, exact=False)

    assert found == [f"table dataset: changed ({part})"]


def test_an_upgrade_may_add_tables_but_no_trigger_to_an_earlier_table(
    rehearsal: ModuleType,
) -> None:
    after = _stored()
    after["tables"]["variant"] = _table()
    after["functions"]["reject_variant_update()"] = "CREATE FUNCTION ..."
    after["triggers"][("variant", "variant_immutable")] = "CREATE TRIGGER ..."  # on a new table
    assert rehearsal.differences(_stored(), after, exact=False) == []

    after["triggers"][("dataset", "audit")] = "CREATE TRIGGER audit ..."  # on an earlier one
    assert rehearsal.differences(_stored(), after, exact=False) == [
        "trigger dataset.audit: new on an earlier table"
    ]


def test_after_the_way_back_nothing_may_be_left_behind(rehearsal: ModuleType) -> None:
    after = _stored()
    after["tables"]["variant"] = _table()
    after["functions"]["reject_variant_update()"] = "CREATE FUNCTION ..."
    after["triggers"][("variant", "variant_immutable")] = "CREATE TRIGGER ..."

    assert rehearsal.differences(_stored(), after, exact=True) == [
        "table variant: left behind",
        "function reject_variant_update(): left behind",
        "trigger variant.variant_immutable: left behind",
    ]


def test_a_table_that_did_not_take_its_rows_is_a_problem(rehearsal: ModuleType) -> None:
    refused = {"event": 'column "attributes" does not exist'}

    assert rehearsal.seeding_problems(_stored(), refused) == [
        'event: not seeded (column "attributes" does not exist)'
    ]
    assert rehearsal.seeding_problems(_stored(), {}) == []


def test_every_seed_names_one_table_once_and_binds_known_values(rehearsal: ModuleType) -> None:
    tables = [table for table, _statement in rehearsal.SEEDS]
    assert len(tables) == len(set(tables)) > 0
    for table, statement in rehearsal.SEEDS:
        assert f"INSERT INTO {table} " in statement
        assert set(rehearsal.BIND.findall(statement)) <= set(rehearsal.PARAMETERS), table


def test_a_step_that_raises_is_a_fail_line_and_ends_the_rehearsal(
    rehearsal: ModuleType, capsys: pytest.CaptureFixture[str]
) -> None:
    steps: list[tuple[str, str]] = []

    def broken(direction: str, revision: str) -> None:
        steps.append((direction, revision))
        msg = "relation does not exist\nand a second line"
        raise RuntimeError(msg)

    # No engine: the first step fails, so nothing may reach the database after it.
    assert rehearsal.rehearse(None, broken, REVISION_A) is False
    assert steps == [("upgrade", REVISION_A)]
    assert capsys.readouterr().out.splitlines() == [
        f"FAIL  upgrade to {REVISION_A} raised RuntimeError",
        "        relation does not exist",
    ]
