#!/bin/sh
# make app-refresh: rebuild the API and web images and restart the four application
# services. It never runs the migration service: it refuses when the code expects another
# schema version than the database has, it starts the services without their dependencies,
# and it checks afterwards that the schema version is the one it found. What the started
# application code does to the database is that code's own doing, as in every other run.
#
# Exit codes: 2 an argument was given; 3 the schema versions differ (nothing was started);
# 4 the schema version changed while the services restarted.

. "$(dirname -- "$0")/lib.sh"
no_arguments "$@"

require_postgres

dc build api web

expected=$(code_heads)
before=$(db_version)
if [ "$expected" != "$before" ]; then
    echo "app-refresh: refused. The code expects schema version $expected and the" >&2
    echo "development database has $before. Nothing was started. Applying a schema" >&2
    echo "change is 'make up', which asks the owner." >&2
    exit 3
fi

# --no-deps: only the services named here are created or started.
# shellcheck disable=SC2086  # the list is a fixed set of words
dc up -d --no-deps --wait $APP_SERVICES

after=$(db_version)
if [ "$after" != "$before" ]; then
    echo "app-refresh: ERROR. The schema version changed from $before to $after while the" >&2
    echo "services restarted. This command must never do that: stop and tell the owner." >&2
    exit 4
fi

echo "app-refresh: $APP_SERVICES are running; schema version $after, unchanged."
