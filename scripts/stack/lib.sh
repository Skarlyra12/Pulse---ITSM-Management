# Shared by every script in scripts/stack/ (FM-01). Sourced, never run on its own.
#
# What it guarantees to its callers:
#   - the working directory is the repository root, wherever the script was called from;
#   - every Compose call names the project and the Compose file, so an override file, a
#     COMPOSE_FILE setting or another project name cannot change what a command reaches;
#   - a script takes no command-line argument unless it declares one itself.

set -eu

# The repository root, from this script's own location (not from the caller's directory).
STACK_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
ROOT=$(CDPATH='' cd -- "$STACK_DIR/../.." && pwd -P)
cd "$ROOT"

# Nothing from the caller's environment may point Compose or Docker somewhere else.
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES COMPOSE_ENV_FILES \
    COMPOSE_PATH_SEPARATOR COMPOSE_BAKE DOCKER_HOST DOCKER_CONTEXT DOCKER_CONFIG \
    DOCKER_TLS_VERIFY DOCKER_CERT_PATH BUILDKIT_HOST

# The only way a script in this folder talks to Compose.
dc() {
    docker compose -p pulse -f compose.yaml "$@"
}

# The services that the routine commands may build, start and stop. The database, Redis
# and the one-shot schema job are deliberately not in this list. Read-only: a script that
# tried to name other services would stop with an error instead.
readonly APP_SERVICES="api worker scheduler web"

# The read-only role of `make db-report` (created once by db-report-role.sh).
readonly REPORT_ROLE=pulse_report

die() {
    echo "$(basename -- "$0"): $*" >&2
    exit 1
}

# Called first by every script that takes no argument: `no_arguments "$@"`.
# Exit code 2, before anything reaches Docker.
no_arguments() {
    if [ "$#" -ne 0 ]; then
        echo "$(basename -- "$0"): takes no arguments (got: $*)" >&2
        exit 2
    fi
}

[ -f compose.yaml ] || die "compose.yaml not found in $ROOT"

# The routine commands never start the database: they need it to be there already.
require_postgres() {
    running=$(dc ps --status running --services) || die "cannot list the running services"
    if ! printf '%s\n' "$running" | grep -qx postgres; then
        die "PostgreSQL is not running. Start the stack with 'make up' (asks the owner)."
    fi
}

# The schema version of the development database, read as the report role over the
# container's local socket. Exactly one revision, or an error.
db_version() {
    found=$(dc exec -T -e REPORT_ROLE="$REPORT_ROLE" postgres sh -c \
        'psql -X -At -U "$REPORT_ROLE" -d "$POSTGRES_DB" -c "select version_num from alembic_version"' \
        </dev/null) || die "cannot read the schema version (has 'make db-report-role' been run once?)"
    case "$found" in
        '' | *[!A-Za-z0-9_]*) die "expected exactly one schema version, found: '$found'" ;;
    esac
    printf '%s\n' "$found"
}

# The revision that the code in the API image expects. `alembic heads` reads the migration
# files only; it does not connect to a database. More than one head is an error.
code_heads() {
    listed=$(dc run --rm --no-deps -T api alembic heads </dev/null) ||
        die "cannot read the migration head from the API image"
    heads=$(printf '%s\n' "$listed" | awk 'NF {print $1}')
    case "$heads" in
        '' | *[!A-Za-z0-9_]*) die "expected exactly one migration head, found: '$heads'" ;;
    esac
    printf '%s\n' "$heads"
}
