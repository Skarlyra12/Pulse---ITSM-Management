#!/bin/sh
# make bench-variants: the whole committed suite of scripts/benchmark_variants.py in one
# container run: the seven grouping logs and the nine logs of comparisons and clusters.
# The selection is the fixed list below, not an argument. It takes long (hours).
#
# The benchmark creates databases of its own (pulse_bench_<random>) in the local cluster
# and removes each one itself. It does not read or write the development database.
#
# Mounts: three files read-only below /repo (the two benchmark programs and alembic.ini;
# nothing else of the repository, so not its .env), and dist/bench (git-ignored) writable
# at /out.
# The benchmark writes its generated logs and staged uploads below its own repository
# root, so a read-only root would stop it. Instead of opening the repository, the two
# benchmark programs are copied to /out/work and run from there: everything they write
# lands in dist/bench/work, and the report in dist/bench/variants.json.

. "$(dirname -- "$0")/lib.sh"
no_arguments "$@"

require_postgres
dc build api

# The writable mount must be a real folder of this worktree: a link would hand the container
# a writable folder somewhere else on the host.
if [ -L dist ] || [ -L dist/bench ]; then die "dist or dist/bench is a symbolic link"; fi
mkdir -p dist/bench
if [ -L dist/bench ]; then die "dist/bench is a symbolic link"; fi

# The image has no git: the benchmark records the commit from this variable.
commit=$(git rev-parse HEAD 2>/dev/null || true)

# The inner program is fixed text in single quotes: nothing of the host is interpolated.
# The administration address is built inside the container from the application's own,
# with the driver and the database name replaced; no credential is written here.
# shellcheck disable=SC2016
dc run --rm --no-deps -T \
    -v "$ROOT/scripts/benchmark_variants.py":/repo/scripts/benchmark_variants.py:ro \
    -v "$ROOT/scripts/benchmark_ingestion.py":/repo/scripts/benchmark_ingestion.py:ro \
    -v "$ROOT/apps/api/alembic.ini":/repo/apps/api/alembic.ini:ro \
    -v "$ROOT/dist/bench":/out \
    -e PULSE_BENCH_COMMIT="$commit" \
    api sh -c '
set -eu
address=${PULSE_DATABASE_URL#*://}
export PULSE_BENCH_DATABASE_URL="postgresql+psycopg://${address%/*}/postgres"
# The folder the programs run from is made anew each time: Python looks there first for
# every module, so a file left in it by anyone would run here, with the database address.
rm -rf /out/work/scripts
mkdir -p /out/work/apps/api
mkdir /out/work/scripts
cp /repo/scripts/benchmark_variants.py /repo/scripts/benchmark_ingestion.py /out/work/scripts/
cp /repo/apps/api/alembic.ini /out/work/apps/api/alembic.ini
exec python /out/work/scripts/benchmark_variants.py --out /out/variants.json \
    --only itsm:10000 \
    --only itsm:100000 \
    --only itsm:1000000 \
    --only o2c:1000000 \
    --only high-cardinality:1000000 \
    --only dates-only:1000000 \
    --only long-names:1000000 \
    --only t12:itsm \
    --only t12:high-cardinality \
    --only t12:dates-only \
    --only t12:steps-limit \
    --only t12:steps-limit-late \
    --only t12:budget-unlike \
    --only t12:budget-common \
    --only t12:budget-scattered \
    --only t12:budget-onestep \
    >/dev/null
' </dev/null

echo "bench-variants: report written to dist/bench/variants.json"
