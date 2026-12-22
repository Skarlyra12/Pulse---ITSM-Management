#!/bin/sh
# make migration-rehearsal: try the migrations that the development database does not have
# yet, on a database of its own. It reads one thing from the development database (its
# schema version) and writes nothing to it.
#
#   1. create a database named pulse_rehearsal_<epoch>_<pid>;
#   2. in a one-off API container, run migration_rehearsal.py against it: schema of the
#      development database, synthetic rows, upgrade, back, upgrade again, with every
#      earlier table compared after each step;
#   3. remove exactly the database created in step 1, whatever happened in step 2.
#
# The make target passes no argument. `--from REVISION` exists for validate.sh, which
# rehearses the last migration when the development database is already at the head.
#
# Exit codes: 0 passed or nothing to rehearse; 1 failed (also: the stack could not be read);
# 2 wrong arguments, decided here before anything reaches Docker; 5 the rehearsal program
# refused its target (not a rehearsal database, not a fresh one, or not a revision). The
# program's own exit code is passed on unchanged, and it never uses 2.

. "$(dirname -- "$0")/lib.sh"

usage() {
    echo "usage: migration-rehearsal.sh [--from REVISION]" >&2
    exit 2
}

from=""
case "$#" in
    0) ;;
    2)
        [ "$1" = "--from" ] || usage
        from=$2
        case "$from" in
            '' | *[!A-Za-z0-9_]*) usage ;;
        esac
        ;;
    *) usage ;;
esac

require_postgres
dc build api

[ -n "$from" ] || from=$(db_version)
head=$(code_heads)
if [ "$from" = "$head" ]; then
    echo "migration-rehearsal: nothing to rehearse (the database and the code are both at $head)."
    exit 0
fi

database="pulse_rehearsal_$(date +%s)_$$"

# Removes the database of this run and no other: the name is this script's own, and it is
# checked against the prefix once more before it reaches the server.
remove_rehearsal_database() {
    status=$?
    trap - EXIT
    case "$database" in
        pulse_rehearsal_*[!0-9_]* | pulse_rehearsal_) ;;
        pulse_rehearsal_*)
            dc exec -T -e REHEARSAL_DB="$database" postgres sh -c \
                'dropdb --if-exists -U "$POSTGRES_USER" "$REHEARSAL_DB"' </dev/null ||
                echo "migration-rehearsal: WARNING. Database $database was not removed." >&2
            ;;
    esac
    exit "$status"
}
trap remove_rehearsal_database EXIT
trap 'exit 130' INT TERM HUP

echo "migration-rehearsal: from $from to $head in database $database"
dc exec -T -e REHEARSAL_DB="$database" postgres sh -c \
    'createdb -U "$POSTGRES_USER" "$REHEARSAL_DB"' </dev/null

# The program arrives on standard input: the image has no copy of this folder. Its database
# address is derived inside the container; no credential is written here.
dc run --rm --no-deps -T -e REHEARSAL_DB="$database" -e REHEARSAL_FROM="$from" \
    api python - <scripts/stack/migration_rehearsal.py
