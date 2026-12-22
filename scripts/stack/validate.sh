#!/bin/sh
# Validation of the FM-01 stack commands. The owner runs it once, in a terminal of their
# own, BEFORE any of the commands is allowed to run without a question:
#
#     sh scripts/stack/validate.sh
#
# It needs the stack's PostgreSQL to be running, and it never starts it. What it does to
# the shared stack: it creates or resets the report role, it restarts the four application
# services, and it creates and removes one rehearsal database. It reads the development
# database through the report role only. At the end the application services are running
# again if they were at the start, and stopped if they were not.
#
# `bench-variants.sh` is NOT run here: the suite takes hours. Its checks are the unit tests
# and a first supervised run.
#
# Output: PASS or FAIL per check, here and in dist/fm01/validation.log. Exit code 0 only if
# every check passed.

. "$(dirname -- "$0")/lib.sh"
no_arguments "$@"
set +e # a failed check is recorded and the next one runs

WORK=dist/fm01
LOG=$WORK/validation.log
mkdir -p "$WORK/fakebin"
: >"$LOG"
failed=0

say() { printf '%s\n' "$*" | tee -a "$LOG"; }
pass() { say "PASS  $1"; }
fail() {
    say "FAIL  $1"
    failed=1
}

# expect NAME STATUS COMMAND...: the command must end with exactly this exit code.
expect() {
    name=$1
    wanted=$2
    shift 2
    "$@" >>"$LOG" 2>&1
    got=$?
    if [ "$got" -eq "$wanted" ]; then pass "$name"; else fail "$name (exit $got, expected $wanted)"; fi
}

# SQL on standard input, as the report role, in the development database.
as_report() {
    dc exec -T -e REPORT_ROLE="$REPORT_ROLE" postgres sh -c \
        'exec psql -X -At -v ON_ERROR_STOP=1 -U "$REPORT_ROLE" -d "$POSTGRES_DB"'
}

# refused NAME PATTERN SQL: the statement must fail, with a message that fits the pattern.
refused() {
    answer=$(printf '%s\n' "$3" | as_report 2>&1)
    got=$?
    printf '%s\n%s\n' "$3" "$answer" >>"$LOG"
    if [ "$got" -ne 0 ] && printf '%s\n' "$answer" | grep -Eq "$2"; then
        pass "$1"
    else
        fail "$1 (exit $got)"
    fi
}

# The three named values of the report, as `name|value` lines.
counts() {
    sh scripts/stack/db-report.sh 2>>"$LOG" |
        grep -E '^ *(schema_version|datasets|events) *\|' | tr -d ' '
}

running_services() { dc ps --status running --services 2>>"$LOG"; }
is_running() { running_services | grep -qx "$1"; }

# Identity, start and finish time of the one-shot schema job's container; empty if none.
schema_job_state() {
    container=$(dc ps -a -q migrate 2>>"$LOG")
    [ -n "$container" ] || return 0
    # shellcheck disable=SC2086  # one ID per word
    docker inspect --format '{{.Id}} {{.State.StartedAt}} {{.State.FinishedAt}}' $container 2>>"$LOG"
}

say "FM-01 validation, $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
say "Not run here: bench-variants.sh (takes hours; see its header)."

if ! is_running postgres; then
    say "FAIL  PostgreSQL is not running. Start the stack ('make up') and run this again."
    exit 1
fi
apps_at_start=no
is_running api && apps_at_start=yes
say "Application services running at the start: $apps_at_start"

# --- (f) an argument is refused before anything reaches Docker ---------------------------------
# A stand-in `docker` first on the PATH records any call and fails.
cat >"$WORK/fakebin/docker" <<'EOF'
#!/bin/sh
touch "$FM01_DOCKER_CALLED"
exit 99
EOF
chmod +x "$WORK/fakebin/docker"
marker=$ROOT/$WORK/docker-was-called
argument_refused() {
    script=$1
    shift
    rm -f "$marker"
    FM01_DOCKER_CALLED=$marker PATH="$ROOT/$WORK/fakebin:$PATH" \
        sh "scripts/stack/$script" "$@" >>"$LOG" 2>&1
    got=$?
    if [ "$got" -eq 2 ] && [ ! -e "$marker" ]; then
        pass "(f) $script $* exits 2 without calling Docker"
    else
        fail "(f) $script $* (exit $got, Docker called: $([ -e "$marker" ] && echo yes || echo no))"
    fi
}
for script in app-refresh.sh app-stop.sh db-report.sh db-report-role.sh bench-variants.sh \
    migration-rehearsal.sh validate.sh; do
    argument_refused "$script" unexpected
done
argument_refused migration-rehearsal.sh --from
argument_refused migration-rehearsal.sh --from one two
argument_refused migration-rehearsal.sh --to abc
argument_refused migration-rehearsal.sh --from 'abc;def'

# --- (b) the role and the report ----------------------------------------------------------------
expect "(b) db-report-role.sh" 0 sh scripts/stack/db-report-role.sh
expect "(b) db-report-role.sh a second time (idempotent)" 0 sh scripts/stack/db-report-role.sh
expect "(b) db-report.sh" 0 sh scripts/stack/db-report.sh

# --- (a) what must be the same at the end -------------------------------------------------------
before=$(counts)
say "Before: $(printf '%s' "$before" | tr '\n' ' ')"
if [ "$(printf '%s\n' "$before" | grep -c .)" -eq 3 ]; then
    pass "(a) schema version and both counts read through db-report.sh"
else
    fail "(a) schema version and both counts read through db-report.sh"
fi

# --- (c) what the report role cannot do ---------------------------------------------------------
probe="'00000000-0000-0000-0000-000000000000'"
refused "(c) INSERT is refused" 'read-only transaction|permission denied' \
    "BEGIN; INSERT INTO dataset (id) VALUES ($probe); ROLLBACK;"
refused "(c) CREATE TABLE is refused" 'read-only transaction|permission denied' \
    "BEGIN; CREATE TABLE fm01_probe (x integer); ROLLBACK;"
refused "(c) SELECT * FROM event is refused (column privilege)" 'permission denied' \
    "SELECT * FROM event LIMIT 1;"
refused "(c) INSERT with read-only switched off is refused by privilege" 'permission denied' \
    "SET default_transaction_read_only = off; BEGIN; INSERT INTO dataset (id) VALUES ($probe); ROLLBACK;"
refused "(c) CREATE TABLE with read-only switched off is refused by privilege" 'permission denied' \
    "SET default_transaction_read_only = off; BEGIN; CREATE TABLE fm01_probe (x integer); ROLLBACK;"

# From another container the role would need a password, and it has none. Exit codes of the
# probe: 0 refused for the missing password, 1 it got in, 3 anything else.
# shellcheck disable=SC2016
dc run --rm --no-deps -T -e REPORT_ROLE="$REPORT_ROLE" api python -c '
import os, sys
import psycopg
from psycopg.conninfo import conninfo_to_dict

database = conninfo_to_dict(os.environ["PULSE_DATABASE_URL"])["dbname"]
try:
    psycopg.connect(
        host="postgres", port=5432, dbname=database, user=os.environ["REPORT_ROLE"],
        connect_timeout=10,
    ).close()
except psycopg.OperationalError as error:
    print(error)
    sys.exit(0 if "password" in str(error) else 3)
print("connected without a password")
sys.exit(1)
' </dev/null >>"$LOG" 2>&1
got=$?
if [ "$got" -eq 0 ]; then
    pass "(c) login over the network without a password is refused"
else
    fail "(c) login over the network without a password is refused (probe exit $got)"
fi

# --- (e) the project and the Compose file are pinned --------------------------------------------
expect "(e) db-report.sh ignores COMPOSE_FILE and COMPOSE_PROJECT_NAME" 0 \
    env COMPOSE_FILE=/nonexistent COMPOSE_PROJECT_NAME=other sh scripts/stack/db-report.sh

# --- (d) app-refresh does not touch the schema ---------------------------------------------------
job_before=$(schema_job_state)
expect "(d) app-refresh.sh" 0 sh scripts/stack/app-refresh.sh
job_after=$(schema_job_state)
printf 'schema job before: %s\nschema job after:  %s\n' "$job_before" "$job_after" >>"$LOG"
if [ "$job_before" = "$job_after" ]; then
    pass "(d) the schema job's container was not started, re-run or created"
else
    fail "(d) the schema job's container changed"
fi
if [ "$(counts | grep '^schema_version')" = "$(printf '%s\n' "$before" | grep '^schema_version')" ]; then
    pass "(d) schema version unchanged after app-refresh.sh"
else
    fail "(d) schema version unchanged after app-refresh.sh"
fi
for service in $APP_SERVICES; do
    if is_running "$service"; then pass "(d) $service is running"; else fail "(d) $service is running"; fi
done

# --- (g) the rehearsal ---------------------------------------------------------------------------
# The revision before the head, from the migration files in the API image.
# shellcheck disable=SC2016
previous=$(dc run --rm --no-deps -T api python -c '
from alembic.config import Config
from alembic.script import ScriptDirectory

scripts = ScriptDirectory.from_config(Config("/app/alembic.ini"))
head = scripts.get_revision(scripts.get_current_head())
if head is None or not isinstance(head.down_revision, str):
    raise SystemExit("the head has no single earlier revision")
print(head.down_revision)
' </dev/null 2>>"$LOG")
say "Revision before the head: ${previous:-not found}"
case "$previous" in
    '' | *[!A-Za-z0-9_]*) fail "(g) the revision before the head was found" ;;
    *)
        expect "(g) migration-rehearsal.sh --from $previous" 0 \
            sh scripts/stack/migration-rehearsal.sh --from "$previous"
        ;;
esac
left=$(printf '%s\n' "SELECT count(*) FROM pg_database WHERE datname LIKE 'pulse\\_rehearsal\\_%';" |
    as_report 2>>"$LOG")
if [ "$left" = "0" ]; then
    pass "(g) no rehearsal database is left"
else
    fail "(g) no rehearsal database is left (found: $left)"
fi
# The rehearsal program itself refuses a database that is not a rehearsal database. The
# revision is not a real one, so that even a missing refusal could change nothing.
dc run --rm --no-deps -T -e REHEARSAL_DB=pulse -e REHEARSAL_FROM=fm01_not_a_revision \
    api python - <scripts/stack/migration_rehearsal.py >>"$LOG" 2>&1
got=$?
if [ "$got" -eq 2 ]; then
    pass "(g) the rehearsal program refuses the development database"
else
    fail "(g) the rehearsal program refuses the development database (exit $got, expected 2)"
fi

# --- (h) app-stop stops the four services and nothing else ---------------------------------------
expect "(h) app-stop.sh" 0 sh scripts/stack/app-stop.sh
for service in $APP_SERVICES; do
    if is_running "$service"; then fail "(h) $service is stopped"; else pass "(h) $service is stopped"; fi
done
for service in postgres redis; do
    if is_running "$service"; then pass "(h) $service is still running"; else fail "(h) $service is still running"; fi
done
if [ "$apps_at_start" = yes ]; then
    expect "(h) app-refresh.sh again, to leave the stack as it was found" 0 \
        sh scripts/stack/app-refresh.sh
fi

# --- (a) the development database at the end ------------------------------------------------------
after=$(counts)
say "After:  $(printf '%s' "$after" | tr '\n' ' ')"
if [ -n "$before" ] && [ "$before" = "$after" ]; then
    pass "(a) schema version, datasets and events are the same as at the start"
else
    fail "(a) schema version, datasets and events are the same as at the start"
fi

if [ "$failed" -eq 0 ]; then
    say "RESULT: PASS"
else
    say "RESULT: FAIL (details in $LOG)"
fi
exit "$failed"
