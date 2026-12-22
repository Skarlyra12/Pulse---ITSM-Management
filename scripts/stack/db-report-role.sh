#!/bin/sh
# make db-report-role: one-time setup of the read-only report role in the local cluster.
# It runs as the container's own PostgreSQL user and changes roles and privileges, so it
# is not one of the commands that run without a question.

. "$(dirname -- "$0")/lib.sh"
no_arguments "$@"

require_postgres

dc exec -T postgres sh -c \
    'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
    <scripts/stack/db-report-role.sql
