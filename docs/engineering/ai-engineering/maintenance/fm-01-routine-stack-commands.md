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
