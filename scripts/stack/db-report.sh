#!/bin/sh
# make db-report: one fixed, read-only report about the local cluster. The SQL is the
# committed file next to this script; nothing is interpolated into it. It runs as the
# report role, which can read three things and write nothing (db-report-role.sql).

. "$(dirname -- "$0")/lib.sh"
no_arguments "$@"

# -X: no psqlrc. The role and the database name are read inside the container.
dc exec -T -e REPORT_ROLE="$REPORT_ROLE" postgres sh -c \
    'exec psql -X -v ON_ERROR_STOP=1 -U "$REPORT_ROLE" -d "$POSTGRES_DB"' \
    <scripts/stack/db-report.sql
