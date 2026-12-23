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
# What "the development database is unchanged" means here, exactly: its schema version, its
# number of datasets and its number of events are the same at the end as at the start.
# Three values. The contents of its rows are not read and not compared.
#
# If the code expects another schema version than the database has, the checks that restart
# or stop services are skipped, nothing is stopped, and the result is INCOMPLETE. In that
# state the refusal of app-refresh.sh is checked instead (it must exit 3 and start nothing).
# When the versions agree, that refusal cannot be shown on the real stack; it is covered by
# the unit test test_app_refresh_refuses_when_the_schema_versions_differ.
#
# `bench-variants.sh` is NOT run here: the suite takes hours. Its checks are the unit tests
# and a first supervised run.
#
# Output: PASS, FAIL or SKIP per check, here and in dist/fm01/validation.log. Exit code 0
# only if every check ran and passed.

. "$(dirname -- "$0")/lib.sh"
no_arguments "$@"

WORK=dist/fm01
LOG=$WORK/validation.log
# This script runs outside the sandbox and writes here: none of it may be a link to
# somewhere else, and the stand-in folder is made anew. These lines still run under
# `set -e` (lib.sh), so a folder that cannot be removed or made stops the script.
if [ -L dist ] || [ -L "$WORK" ]; then die "dist or $WORK is a symbolic link"; fi
mkdir -p "$WORK"
rm -rf "$WORK/fakebin"
mkdir "$WORK/fakebin"
for written in "$WORK" "$LOG" "$WORK/rehearsal.out" "$WORK/refusal.out" "$WORK/docker-was-called"; do
    if [ -L "$written" ]; then die "$written is a symbolic link"; fi
done
: >"$LOG"
set +e # from here on a failed check is recorded and the next one runs
failed=0
skipped=0

say() { printf '%s\n' "$*" | tee -a "$LOG"; }
pass() { say "PASS  $1"; }
fail() {
    say "FAIL  $1"
    failed=1
}
skip() {
    say "SKIP  $1"
    skipped=1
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

running_services() { dc ps --status running --services 2>>"$LOG" | sort; }
is_running() { running_services | grep -qx "$1"; }
three_values() { [ "$(printf '%s\n' "$1" | grep -c .)" -eq 3 ]; }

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
if three_values "$before"; then
    pass "(a) schema version and both counts read through db-report.sh"
else
    fail "(a) schema version and both counts read through db-report.sh"
fi

# Does the code expect the schema that the database has? Only then may services be restarted
# or stopped here: otherwise app-refresh.sh refuses, and a stopped stack could not be
# brought back by this script.
expected=$(code_heads 2>>"$LOG")
current=$(db_version 2>>"$LOG")
aligned=no
[ -n "$expected" ] && [ "$expected" = "$current" ] && aligned=yes
say "Schema version: the code expects '${expected:-unknown}', the database has '${current:-unknown}'"
if [ "$aligned" = no ]; then
    say "NOTE  The versions differ or could not be read. Checks (d) and (h) are skipped and"
    say "      no service is stopped. Apply the pending change ('make up') and run this again."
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
services_before=$(running_services)
refreshed=no
if [ "$aligned" = yes ]; then
    sh scripts/stack/app-refresh.sh >>"$LOG" 2>&1
    got=$?
    if [ "$got" -eq 0 ]; then
        refreshed=yes
        pass "(d) app-refresh.sh"
    else
        fail "(d) app-refresh.sh (exit $got, expected 0)"
    fi
    for service in $APP_SERVICES; do
        if is_running "$service"; then pass "(d) $service is running"; else fail "(d) $service is running"; fi
    done
    say "NOTE  The refusal of app-refresh.sh cannot be shown on this stack: there is no pending"
    say "      schema change. It is covered by the unit test"
    say "      test_app_refresh_refuses_when_the_schema_versions_differ (test_stack_commands.py)."
else
    skip "(d) app-refresh.sh restarts the services (the schema versions differ)"
    # What can be shown in this state: the refusal itself. It builds the images and must
    # then stop with exit code 3, with the same services running as before.
    expect "(d) app-refresh.sh refuses with exit 3 while the schema versions differ" 3 \
        sh scripts/stack/app-refresh.sh
    if [ -n "$services_before" ] && [ "$services_before" = "$(running_services)" ]; then
        pass "(d) the refusal started and stopped no service"
    else
        fail "(d) the refusal started and stopped no service"
    fi
fi
job_after=$(schema_job_state)
printf 'schema job before: %s\nschema job after:  %s\n' "$job_before" "$job_after" >>"$LOG"
if [ "$job_before" != "$job_after" ]; then
    fail "(d) the schema job's container changed"
elif [ -n "$job_before" ]; then
    pass "(d) the schema job's container was not started or re-run (same ID, start and finish time)"
else
    pass "(d) no container of the schema job exists, before and after"
fi
now=$(counts | grep '^schema_version')
if [ -n "$now" ] && [ "$now" = "$(printf '%s\n' "$before" | grep '^schema_version')" ]; then
    pass "(d) schema version unchanged ($now)"
else
    fail "(d) schema version unchanged (now: '${now:-unreadable}')"
fi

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
        sh scripts/stack/migration-rehearsal.sh --from "$previous" >"$WORK/rehearsal.out" 2>&1
        got=$?
        cat "$WORK/rehearsal.out" >>"$LOG"
        # Exit 0 alone could be "nothing to rehearse": the program must have said PASS, and
        # at least one table must have had rows, or only empty tables were compared.
        if [ "$got" -eq 0 ] && grep -qx 'PASS' "$WORK/rehearsal.out" &&
            grep -Eq '^ +[a-z_]+: [1-9][0-9]* rows$' "$WORK/rehearsal.out"; then
            pass "(g) migration-rehearsal.sh --from $previous: PASS, with rows in at least one table"
        else
            fail "(g) migration-rehearsal.sh --from $previous (exit $got; see the log)"
        fi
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
    api python - <scripts/stack/migration_rehearsal.py >"$WORK/refusal.out" 2>&1
got=$?
cat "$WORK/refusal.out" >>"$LOG"
if [ "$got" -eq 5 ] && grep -q "^REFUSED: 'pulse' is not a rehearsal database" "$WORK/refusal.out"; then
    pass "(g) the rehearsal program refuses the development database (exit 5)"
else
    fail "(g) the rehearsal program refuses the development database (exit $got, expected 5)"
fi

# --- (h) app-stop stops the four services and nothing else ---------------------------------------
# Only after a successful app-refresh.sh above: it is what brings the services back.
if [ "$refreshed" = yes ]; then
    expect "(h) app-stop.sh" 0 sh scripts/stack/app-stop.sh
    listed=$(running_services)
    for service in postgres redis; do
        if printf '%s\n' "$listed" | grep -qx "$service"; then
            pass "(h) $service is still running"
        else
            fail "(h) $service is still running"
        fi
    done
    for service in $APP_SERVICES; do
        # An empty list would make "not listed" true for the wrong reason.
        if [ -n "$listed" ] && ! printf '%s\n' "$listed" | grep -qx "$service"; then
            pass "(h) $service is stopped"
        else
            fail "(h) $service is stopped"
        fi
    done
    if [ "$apps_at_start" = yes ]; then
        expect "(h) app-refresh.sh again, to leave the stack as it was found" 0 \
            sh scripts/stack/app-refresh.sh
    fi
else
    skip "(h) app-stop.sh (app-refresh.sh did not succeed here, so nothing is stopped)"
fi

# --- (a) the development database at the end ------------------------------------------------------
after=$(counts)
say "After:  $(printf '%s' "$after" | tr '\n' ' ')"
say "Compared: the schema version and the numbers of datasets and events. Row contents are not."
if three_values "$before" && three_values "$after" && [ "$before" = "$after" ]; then
    pass "(a) schema version, number of datasets and number of events are the same as at the start"
else
    fail "(a) schema version, number of datasets and number of events are the same as at the start"
fi

if [ "$failed" -ne 0 ]; then
    say "RESULT: FAIL (details in $LOG)"
    exit 1
fi
if [ "$skipped" -ne 0 ]; then
    say "RESULT: INCOMPLETE (every check that ran passed, but some were skipped: see SKIP above)"
    exit 3
fi
say "RESULT: PASS"
