"""The FM-01 stack commands, read as text: what the scripts may reach is fixed in the files,
so a change that widens it fails here. Nothing in this file talks to Docker."""

import ast
import re
from pathlib import Path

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
        "DOCKER_HOST",
        "DOCKER_CONTEXT",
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


def test_the_benchmark_mounts_the_repository_read_only() -> None:
    code = _code(STACK / "bench-variants.sh")
    mounts = re.findall(r"^\s*-v (\S+)", code, re.MULTILINE)
    assert mounts == ['"$ROOT":/repo:ro', '"$ROOT/dist/bench":/out']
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
