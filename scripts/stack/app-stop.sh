#!/bin/sh
# make app-stop: stop the four application services. PostgreSQL, Redis, the containers
# themselves and every volume stay as they are.

. "$(dirname -- "$0")/lib.sh"
no_arguments "$@"

# shellcheck disable=SC2086  # the list is a fixed set of words
dc stop $APP_SERVICES
