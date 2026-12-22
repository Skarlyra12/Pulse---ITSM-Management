# FM-01: five fixed commands for routine stack work (design, not applied)

- Status: **design for the owner's decision.** No permission, sandbox, Makefile or script has changed.
- Asked for by the owner at G2 of Phase 05 (2026-12-22), after at least 28 permission prompts for routine work
  ([analysis](../phase-05/evidence/permission-prompts.md)).
- Size: one task for one engineer, one independent review and one security audit. No other framework work.

## 1. What changes

Five `make` targets with fixed recipes. Three stop asking. Two ask once where the same work asked many times.

| Command | Prompt | What the recipe does |
| --- | --- | --- |
| `make app-refresh` | None | Refuses when the code has a migration that the local database does not have. Otherwise builds the API and web images and restarts `api`, `worker`, `scheduler` and `web` with `--no-deps`, so the `migrate` service never runs |
| `make app-stop` | None | Stops the same four services. PostgreSQL, Redis and the volumes stay |
| `make db-report` | None | One fixed query: databases with sizes and open connections, the schema version, and the number of datasets and events |
| `make migration-rehearsal` | One | Creates a database of its own, brings it to the schema of the local database, loads committed synthetic data, then upgrades, downgrades and upgrades again, and compares every earlier table after each step. Drops the database it created |
| `make bench-variants` | One | Runs every log of the benchmark in one container run, against a database that the script creates and removes |

Every recipe names the Compose file (`docker compose -f compose.yaml ...`). A `compose.override.yaml` or a `COMPOSE_FILE` setting is then
ignored.

## 2. Policy changes

All in protected files. The owner approves each edit.

```text
permissions.allow            + Bash(make app-refresh)   + Bash(make app-stop)   + Bash(make db-report)
permissions.ask              + Bash(make migration-rehearsal)   + Bash(make bench-variants)
sandbox.excludedCommands     + the same five, exact
permissions.ask              + Edit(/Makefile)   + Edit(/compose.yaml)   + Edit(/infrastructure/docker/**)   + Edit(/scripts/stack/**)
                             + git checkout, restore, rm and mv of the same four paths
sandbox.filesystem.denyWrite + ./Makefile   + ./compose.yaml   + ./infrastructure/docker   + ./scripts/stack
```

- **Exact, without a wildcard.** `make app-refresh X=1` matches no rule, stays in the sandbox, cannot reach Docker and fails.
- **No Compose rule changes.** Every direct `docker compose` command asks as before, and `docker compose down -v` stays refused.
- **The recipes' inputs become protected:** the Makefile, the Compose file, the Dockerfiles, and a new folder `scripts/stack/` for the
  query and the rehearsal. An agent that changes one of them asks first. Phase 05 changed one of these files once (six settings in
  `compose.yaml`).
- **The checker** (`scripts/check_agent_config.py`) gets the new rules in its reviewed lists, and compares the five recipes with a
  recorded text, so that a changed recipe fails `make check`.
- **Documents:** an amendment to ADR-0034, shared rule 9, the workflow and the validation record.

## 3. Requirements and how each is met

| Requirement of the owner | Design |
| --- | --- |
| Narrowly scoped permissions | Five exact strings. No wildcard, no argument, no new Bash or Docker pattern |
| Batch routine benchmark operations | One run for all logs. The selection is a committed list, not an argument |
| No unrestricted Bash or Docker permission | None is added |
| No sandbox bypass | The five commands are excluded by exact name, as `make check` is today. `allowUnsandboxedCommands` stays `false` |
| Protect the Makefile and what the commands execute | Section 2. Limit: section 4, point 1 |
| Database reporting is read-only | The query is a committed file. The session starts with `default_transaction_read_only=on` and a statement timeout, and runs in one read-only transaction. A stronger variant is decision D-2 |
| `app-refresh` cannot migrate implicitly | Three guards: `--no-deps`; the `migrate` service is not in the list; the command refuses when the schema versions differ. A test compares the schema version before and after |
| Rehearsals use isolated test data | The rehearsal never writes to `pulse`. It reads its schema version only. The data are the committed synthetic logs. This replaces the copy of the development database used in Phase 05 (517 MB) |
| Test authorized and rejected operations | Section 5 |

## 4. Security implications

1. **Agent code already runs outside the sandbox.** `make test`, `make check` and `make e2e` run the phase's code on the host today,
   without a prompt. This design does not widen that, and it does not close it either. Protecting the Makefile closes one part: today an
   agent can change the recipe of `make check` itself.
2. **The prompt before a restart goes away.** New code of a phase then runs against the local development database without a question each
   time. It cannot change the schema through the `migrate` service, but application code can write data, as it can in every end-to-end
   run today. A separate database for end-to-end tests would remove this. It is a larger change and not part of this task.
3. **The Compose file is the way to the host.** A changed `compose.yaml` or Dockerfile could mount a host folder into a container. That is
   why both become protected before the first command is allowed, and why the recipes name the Compose file.
4. **Shared rule 9 is narrowed.** It says that starting or stopping the stack needs the owner's approval. After the change it says so for
   the database, the migration and the volumes, and no longer for the four application services.
5. **Unchanged:** `make up` and `make down` ask. Pushes, GitHub writes, Orca gates and policy edits ask or are refused. Volumes cannot be
   removed.

## 5. Tests

**Authorized, in a fresh session, no prompt:** each of the three commands; `app-refresh` followed by `make e2e`.

**Rejected or asked:**

| Attempt | Expected |
| --- | --- |
| A command with an argument or a variable (`make app-refresh X=1`) | Not excluded from the sandbox; fails without reaching Docker |
| A command chained with another | Each part is judged; the chain is not excluded |
| Edit of the Makefile, the Compose file, a Dockerfile or `scripts/stack/` | Asks. A sandboxed write fails |
| A `compose.override.yaml` that adds a mount | Ignored by all five commands |
| `app-refresh` with a migration that the database does not have | Refuses, and names `make up` |
| A write in the session of `db-report` | PostgreSQL refuses it: read-only transaction |
| The rehearsal, when it has finished or failed | `pulse` has the same checksums as before; no rehearsal database is left |
| A changed recipe | `make check` fails in the checker |

The checker's tests cover the rules. The rest is a recorded manual validation in a fresh session, as for the earlier policy changes.

## 6. Not in this task

- A separate database for end-to-end tests.
- The backup of the development database before a real migration. It stays a step that asks, together with `make up`.
- Commands for other benchmarks. The pattern can be repeated when a phase needs it.
- Any change to GhostShift, to Codex or to user-level settings.

## 7. Open points to settle in the task

- **Loading old-schema data.** The rehearsal has to load synthetic data into the schema *before* the new migrations, without the new code's
  models. How, is the main design question of the implementation. `test_migrations.py` does a small version of it.
- **`--no-deps` with health checks** has not been tried. `web` waits for a healthy `api`.
- **Whether an exact excluded command also excludes a longer one** has to be measured, not assumed. The test table depends on it.

## 8. Decisions for the owner

| # | Decision | Recommendation |
| --- | --- | --- |
| D-1 | Go ahead with this design | Yes |
| D-2 | Read-only by session setting and a fixed query, or a database role of its own that can only read | The session setting. A role is stronger, but it adds a role to the local cluster and a second credential |
| D-3 | Protect `compose.yaml` and the Dockerfiles, at the price of one prompt when a phase changes them | Yes. Without it, point 3 of section 4 is open |

## Implementation notes

Written with the implementation (branch `maintenance/fm-01-routine-stack-commands`). The scripts and the Makefile targets exist; **no
permission, sandbox or checker rule has changed, and nothing here has run against Docker yet.** The owner runs
`sh scripts/stack/validate.sh` in a terminal of their own before any command is enabled.

**What exists**

| Target | Script | Notes |
| --- | --- | --- |
| `make app-refresh` | `scripts/stack/app-refresh.sh` | Exit 3: schema versions differ, nothing started. Exit 4: the version changed during the restart |
| `make app-stop` | `scripts/stack/app-stop.sh` | `stop` of the four services only |
| `make db-report` | `scripts/stack/db-report.sh`, `db-report.sql` | Runs as the role `pulse_report` |
| `make db-report-role` | `scripts/stack/db-report-role.sh`, `db-report-role.sql` | One-time setup. A sixth target, not one of the five: it changes roles, so it keeps asking |
| `make migration-rehearsal` | `scripts/stack/migration-rehearsal.sh`, `migration_rehearsal.py` | |
| `make bench-variants` | `scripts/stack/bench-variants.sh` | |
| (none) | `scripts/stack/validate.sh` | Positive and negative checks; log in `dist/fm01/validation.log` |

Every script sources `scripts/stack/lib.sh`: it moves to the repository root, unsets `COMPOSE_FILE`, `COMPOSE_PROJECT_NAME`,
`COMPOSE_PROFILES`, `COMPOSE_ENV_FILES`, `COMPOSE_PATH_SEPARATOR`, `DOCKER_HOST` and `DOCKER_CONTEXT`, and reaches Compose only through
`docker compose -p pulse -f compose.yaml`. A script given an argument exits with 2 before it calls Docker (the rehearsal accepts
`--from REVISION`, which only `validate.sh` uses). `apps/api/tests/unit/test_stack_commands.py` holds these properties as text checks.

**Decisions taken in the task**

- **D-2: the role, not the session setting** (the owner's requirement). `pulse_report` has no password, so it can log in only inside
  the PostgreSQL container (local socket and loopback are trusted by the image; every other address needs a password). It may read
  `alembic_version`, `dataset.id` and `event.event_id`: enough for `count(*)`, not enough to read a dataset or an event. Its sessions
  are read-only by default with a 10 s statement timeout, and the report adds a read-only transaction.
- **Rehearsal data are inline synthetic rows, not the committed logs** (section 3 said "the committed synthetic logs"). Loading a
  log needs the ingestion code of the head, which may not fit the schema at the starting revision. The program inserts a few invented
  rows per table with plain SQL, each in a savepoint, and prints which tables had rows and which were compared empty and why.
- **"Unchanged" is strict.** After an upgrade every table that existed before must have the same columns, constraints, indexes, row
  count and row checksum. A migration that adds a column to an existing table therefore fails the rehearsal by design; the output
  names the table and what changed. Whether such a change should pass with a note is a decision for the owner.
- **The benchmark runs from a copy.** `benchmark_variants.py` writes its generated logs and staged uploads below its own repository
  root (`datasets/generated/`), not only to `--out`. With the repository mounted read-only that fails. The script copies the two
  benchmark programs and `alembic.ini` to `dist/bench/work/` and runs them there, so the mount stays read-only and everything written
  lands in `dist/bench/` (several hundred MB of generated logs, reused by the next run). The clean fix is an option in the benchmark
  for its working folder; that file was outside this task.
- **One invocation** covers the seven grouping logs and the nine `t12:` logs: without `--only` the script runs the grouping logs
  alone, so all sixteen are named. A unit test compares the list with `DATASETS` and `T12_LOGS`.

**Open points of section 7**

- Loading old-schema data: settled as above.
- `--no-deps` with health checks: still **not tried**. `validate.sh` check (d) is the first run.
- Whether an exact excluded command also excludes a longer one: **not measured** here; it belongs to the permission change.

**Limits the reviewer should know**

- Compose still reads the repository's `.env` for variable substitution (database name, user, ports). The project name and the
  Compose file cannot be changed from there, because both are given on the command line.
- `lib.sh` does not unset `DOCKER_CONFIG`, `DOCKER_TLS_VERIFY`, `DOCKER_CERT_PATH` or `BUILDKIT_*`. A caller who can set the
  environment of the command can still point the Docker client at other plugins. The exact permission rule (no variable prefix)
  is what closes this, not the script.
- `make app-refresh X=1`, `make -f other` or `make SHELL=...` are not stopped by the Makefile; only the exact rule stops them.
- `pulse_report` can connect to every database of the cluster and read what `PUBLIC` may read (the catalogs). It can create
  temporary tables in its own session if it switches the read-only default off. It cannot write to a table of Pulse.
- The benchmark creates and drops its own `pulse_bench_*` databases as the cluster's owner, from inside `benchmark_variants.py`.
- `validate.sh` restarts the four services, resets the report role and creates and removes one rehearsal database. It does not
  run the benchmark.
