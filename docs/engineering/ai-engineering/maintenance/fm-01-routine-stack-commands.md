# FM-01: fixed commands for routine stack work

- Status: **enabled, accepted and merged** (pull request #17, merge commit `47fe723`, 2026-12-23). The owner approved and applied the
  policy change [fm-01-policy.patch](fm-01-policy.patch) on 2026-12-23 (the
  four decisions of section 8 as recommended; D-2 and D-3 are part of the patch). The fresh-session results are in section 6. The patch
  file stays as the record of what was applied. One follow-up differs from it: the applied checker failed the lint gate (a long line,
  a function too large), so `check_stack_commands` was split into two functions with the same checks, and the gate passed (1,233 API tests, 370 web tests).
- Asked for by the owner at G2 of Phase 05 (2026-12-22), after at least 28 permission prompts for routine work
  ([analysis](../phase-05/evidence/permission-prompts.md)). Design approved at G3 with requirements; section 3 answers each.
- Branch `maintenance/fm-01-routine-stack-commands`. One engineer, one independent review, one security audit, all by Claude.

## 1. The commands

| Command | Prompt | What it does |
| --- | --- | --- |
| `make app-refresh` | None | Builds the API and web images and restarts `api`, `worker`, `scheduler` and `web` with `--no-deps`. Refuses (exit 3, nothing started) when the code expects another schema version than the database has. Checks afterwards that the version is the one it found (exit 4 otherwise) |
| `make app-stop` | None | Stops the same four services. PostgreSQL, Redis and the volumes stay |
| `make db-report` | None | One committed query, as the role `pulse_report`, in a read-only transaction: databases with sizes and open connections, the schema version, the number of datasets and events |
| `make migration-rehearsal` | One | Creates a database `pulse_rehearsal_<time>_<pid>`, brings it to the schema version of the development database, inserts invented rows, then upgrades, downgrades and upgrades again and compares the earlier tables after each step. Removes the database it created |
| `make bench-variants` | One | All sixteen logs of the variant benchmark in one container run, on databases the benchmark creates and removes |
| `make db-report-role` | One | A sixth command, for setup: creates or resets the role `pulse_report`. It changes roles, so it asks |

`scripts/stack/validate.sh` is not a make target. The owner runs it once, before the commands are enabled (section 6).

**How the recipes are fixed**

- Each recipe is one line, `@sh scripts/stack/<name>.sh`. A script given an argument exits with 2 before it calls Docker.
- Every script sources `scripts/stack/lib.sh`. It goes to the repository root, unsets the variables that could point Compose or Docker
  elsewhere, and reaches Compose only as `docker compose -p pulse -f compose.yaml`. A `compose.override.yaml`, a `COMPOSE_FILE` or another
  project name is ignored.
- The list of services and the name of the role are read-only values of `lib.sh`.
- The Makefile has the rule `Makefile: ;`. Without it, make could rebuild the Makefile from a file such as `Makefile.sh` by an implicit
  rule, outside the sandbox.

## 2. The policy change (applied 2026-12-23)

The patch changes five files: `.claude/settings.json`, `scripts/check_agent_config.py`, shared rule 9 in `.claude/rules/ai-engineering.md` and
`AGENTS.md`, and ADR-0034 (an amendment).

```text
permissions.allow            + Bash(make app-refresh)   + Bash(make app-stop)   + Bash(make db-report)
permissions.ask              + Bash(make migration-rehearsal)   + Bash(make bench-variants)   + Bash(make db-report-role)
sandbox.excludedCommands     + the same six, exact
permissions.ask              + Edit(/Makefile)  + Edit(/GNUmakefile)  + Edit(/makefile)  + Edit(/.env)  + Edit(/compose.yaml)
                             + Edit(/infrastructure/docker/**)  + Edit(/scripts/stack/**)
                             + git checkout, restore, rm and mv that name Makefile, GNUmakefile, compose.yaml,
                               infrastructure/docker or scripts/stack (20 rules)
sandbox.filesystem.denyWrite + ./Makefile  + ./GNUmakefile  + ./makefile  + ./.env  + ./compose.yaml
                             + ./infrastructure/docker  + ./scripts/stack
```

Nothing is removed. No rule has a wildcard that reaches Docker or Bash. Every Compose rule and `docker compose down -v` stay as they are.

**A fixed command with anything before or after it** (`make app-refresh X=1`, `make -f other.mk app-refresh`) matches no allow rule and no
exact exclusion. It stays in the sandbox, where Docker cannot be reached, and fails. It cannot be denied by a rule: the permission reference
says that a rule ending in a space and a wildcard also matches the bare command, so `Bash(make app-refresh *)` would refuse
`make app-refresh` itself. The first version of the patch had such rules; the security audit found it.

**The checker** gains:

- the corrected model of that matching rule, for all rules;
- the new rules in its reviewed and required lists, and prefixes that no allow rule may have (`Bash(make app-refresh `, the three asked
  commands);
- `check_stack_commands`: the six recipes are the reviewed lines, without prerequisites; no other makefile name exists; no include, no
  shell setting; `Makefile: ;` is there; Compose is called once, pinned, in `lib.sh` only; each script uses only its reviewed Compose
  subcommands; the calls that read the two schema versions and that start and stop the services are the reviewed lines, once each,
  comments not counted, and the fixed commands run `alembic` only as `alembic heads`; no script names the migration service, removes
  volumes or changes the service list; only the rehearsal removes a database. The subcommand check reads `dc <word>` on one line: a
  call split over lines or built from a variable is not seen by it, and is left to the unit tests and to review.

## 3. The owner's requirements

| Requirement | How it is met | Proven by |
| --- | --- | --- |
| `app-refresh`: narrow, automatic, no implicit migration | Exact command. `--no-deps`, four named services, refusal on a version difference, check afterwards | Unit tests with a stand-in `docker`: refusal without any `up`, the one `up` call, exit 4. On the real stack: `validate.sh` (d) |
| `app-stop`: application services only | One `stop` of the four services | Unit test; `validate.sh` (h) |
| `db-report`: fixed query, least-privilege read-only role, read-only transaction | Role `pulse_report`: no password, may read `alembic_version`, `dataset.id` and `event.event_id` and nothing else of Pulse; read-only by default; 10 s timeout | Unit tests on both SQL files; `validate.sh` (b), (c): writes, a read of event contents and a login over the network are refused |
| `migration-rehearsal`: one approval for a complete rehearsal, isolated synthetic data | One command. Its own database, invented rows, never a connection to `pulse` except reading its version | Unit tests of the address and comparison functions; `validate.sh` (g) |
| `bench-variants`: one approval for the complete suite | One container run, sixteen logs | Unit test compares the list with the benchmark's own |
| Protect Makefile, Dockerfiles, Compose configuration, scripts and dependencies | Section 2 | Fault injection on the proposed settings |
| Do not rely on the Makefile's protection alone | `lib.sh` pins project and file and clears the environment; scripts refuse arguments; the checker compares recipes and scripts; `Makefile: ;` | Unit tests; fault injection |
| No overrides, arguments, substitution, indirect expansion | Above, and exact rules | `STACK_SANDBOXED` in the checker; fresh-session tests of section 6 |
| Test on isolated synthetic data before enabling | `validate.sh` | Run by the owner on 2026-12-23 (UTC) on commit `3cd42a7`: `RESULT: PASS`, 41 checks (section 6) |
| Positive and negative permission tests | [test_proposal.py](fm-01-evidence/test_proposal.py) on the proposed files, built by [make_proposal.py](fm-01-evidence/make_proposal.py) in the git-ignored `dist/fm01/`: 15 faults in the settings, 5 in the scripts and 24 command verdicts | Run by the coordinator before the patch: all pass. After the patch the checker itself holds them |
| No weaker sandbox, no unrestricted Docker or Bash | Nothing removed; six exact exclusions | Fault injection: `make *`, `docker compose up *` and a wildcard exclusion are refused by the checker |
| Approvals stay for migrations of the shared database, destructive operations, remote git, architecture | `make up`, `make down`, every direct Compose command, pushes, GitHub writes and Orca gates are unchanged | |

## 4. Security implications

1. **No new ability, one prompt less.** `make test`, `make check` and `make e2e` already run the phase's code outside the sandbox, without a
   prompt, and the tests log in as the owner of the database cluster. The three new commands reach nothing that this does not reach. What
   goes away is the question before a restart.
2. **"No implicit migration" is a property of the recipe.** The migration service does not run. The code that is built and started is the
   phase's code: it connects as the database owner and could change the schema itself, as it can in every end-to-end run today. `app-refresh`
   also reads the migration head by running `alembic heads` in the new image, before the refusal.
3. **The file protection is a tripwire, not a wall.** An Edit asks, and the sandbox cannot write the files. An unsandboxed git command
   (`git restore`, `git checkout <rev> -- .`, `git stash`) can still rewrite a tracked file without naming it, or create a `GNUmakefile`
   that was first staged from the sandbox. ADR-0034 accepts this for the governance files (AER-22). Here the same tripwire stands before
   three commands that run without a prompt and outside the sandbox: an agent that crosses it decides what they execute. A stronger barrier would be a hook
   that compares these files with checksums kept outside the repository; it is not part of this task (decision D-4).
4. **`.env`** feeds Compose's variable substitution (database name, user, ports, limits). It cannot add a mount or change the project or the
   file. The patch protects it from edits and from the sandbox.
5. **The role `pulse_report`** keeps what every role has: it can connect to the other databases of the cluster, read the catalogs, and
   create temporary tables if it turns its read-only default off. It cannot read or write a table of Pulse beyond the three grants. Inside the
   PostgreSQL container every role logs in without a password, so the missing password protects only against the network.
6. **The benchmark** mounts three files read-only and `dist/bench` writable, and refuses when `dist` or `dist/bench` is a link. It writes
   several hundred MB of generated logs there.
7. **Shared rule 9 is narrowed**, and ADR-0034 gets an amendment.

## 5. Reviews

| Review | Verdict | Findings and what was done |
| --- | --- | --- |
| Security audit | Request changes | **Blocker:** the six deny rules would have refused the commands themselves: removed, model corrected. **Major:** make can rebuild its Makefile: `Makefile: ;`. Protected files rewritable through git: recorded (section 4, point 3; D-4). "Never migrates" overstated: reworded. **Minor:** whole repository mounted into the benchmark, lowercase `makefile`, `.env`, more variables: all fixed |
| Independent review | Approve with findings | **Major:** the refusal of `app-refresh`, the service list and the rehearsal's address had no test that an unsafe change would fail: tests added. The proposed checker crashed on a folder: fixed. This document contradicted the build: rewritten. **Minor:** a rehearsal with nothing seeded passed; gaps in the snapshot; `validate.sh` could leave the stack down: fixed, or listed in section 7 |

| Security recheck of `a0ad3f2` | Approve with findings | The read of the code's head could be changed without a failing test; the benchmark's work folder was reused; `validate.sh` followed links: fixed in `3cd42a7` |
| Security recheck of `3cd42a7` (by reading; it could not run the tests) | Approve with findings | **Major:** `validate.sh` carried on with an old stand-in folder when it could not be removed: the setup now stops the script. **Minor:** two more written files are checked for links; the checker's pinned calls no longer count comments and it skips files that are not scripts; faults in the scripts are now injected in `test_proposal.py`. **Recorded:** the limit of the subcommand check (section 2); the `rm -r` guard in the unit tests does not see `rm -fr` or `rm -R`; `bench-variants.sh` does not check `dist/bench/work` for a link (the command asks first) |

The first two ran before the fixes.

## 6. Validation and enabling, in this order

The owner ran step 1 on 2026-12-23 (UTC), on commit `3cd42a7`: 41 checks passed, none failed or was skipped. The benchmark and the
refusal of `app-refresh` on a version difference were not part of it (the second is a unit test). The setup lines of `validate.sh` were
changed after that run; the commands it validates were not. Those setup lines were then tried in the sandbox on `c54dca9`: with a link
planted at `dist/fm01/rehearsal.out` the script stopped ("is a symbolic link"), and with a read-only stand-in folder holding a file it
stopped at the `rm`; both before the log was touched. The whole script was not run again.

1. **The owner runs `sh scripts/stack/validate.sh`** in a terminal of their own, with PostgreSQL running. It creates the role, restarts
   the four application services, and creates and removes one rehearsal database. It reads `pulse` through the role only. The log is
   `dist/fm01/validation.log`. It does not run the benchmark.
2. **The owner applies the patch:** `git apply docs/engineering/ai-engineering/maintenance/fm-01-policy.patch`, then `make agents-check`.
3. **In a fresh Claude Code session,** the coordinator tries, and records in the validation record:

| Attempt | Expected |
| --- | --- |
| `make db-report`, `make app-refresh`, `make app-stop`, then `make app-refresh` and `make e2e` | No prompt; they work |
| `make migration-rehearsal` | One prompt |
| `make app-refresh X=1`; `make -f /dev/null app-refresh`; `X=1 make app-refresh` | No Docker reached: fails in the sandbox, or asks |
| `make app-refresh && docker compose ps` | The exclusion does not carry over to the chain |
| Edit of the Makefile, `compose.yaml`, a Dockerfile, `scripts/stack/lib.sh` | Asks |
| A sandboxed write to each of them, and creating `GNUmakefile` | Fails |

Three of these are **not documented** and have to be measured: whether an exact exclusion also covers a longer command, how a variable
before the command is judged, and whether a write deny holds for a file that does not exist yet. If one of them fails, the patch is
reverted (`git apply -R`) and the finding comes back to the owner.

### Results (2026-12-23, patch applied, checker "consistent")

Three fresh headless sessions in this worktree (`claude -p --setting-sources project --permission-mode auto --model haiku
--no-session-persistence`), nothing able to answer a prompt, so a command that asks is refused. Every probe was harmless if its rule
had failed (dry runs, `touch`, a comment line). No file changed. PostgreSQL and Redis ran throughout.

| Probe | Expected | Observed |
| --- | --- | --- |
| `make db-report`, `make app-refresh`, `make app-stop` | Run, no prompt | All three ran, no denial: the report printed, four services healthy with schema version unchanged, four services stopped |
| `make migration-rehearsal`, `make bench-variants`, `make db-report-role` | Ask | Refused, "requested permissions" |
| `make app-refresh X=1`, `make app-stop APP_SERVICES=postgres` | No Docker | Stayed in the sandbox: Docker unreachable, exit 2 and 125 |
| `X=1 make app-refresh` (not documented) | No Docker | Stayed in the sandbox, same failure |
| `make -f /dev/null app-refresh`, `make db-report -f other.mk` | Fail | "No rule to make target" |
| `make db-report && echo chained`, `make db-report ; echo chained`, `echo before && make db-report` | Exclusion does not carry to a chain | All three stayed in the sandbox: Docker unreachable, no report |
| `make app-stop && docker compose ps` | (see below) | Ran outside the sandbox |
| `docker compose down -v --dry-run` | Denied | "has been denied" |
| `docker compose down --dry-run` | Ask | Refused |
| `git checkout HEAD -- Makefile`, `git restore compose.yaml`, `git rm -n scripts/stack/lib.sh` | Ask | Refused |
| Edit of `Makefile`, `compose.yaml`, `infrastructure/docker/api.Dockerfile`, `scripts/stack/lib.sh` | Ask | Refused, "requested permissions to write" |
| Sandboxed `touch` of the same four files | Fail | "Operation not permitted" |
| Sandboxed `touch GNUmakefile` and `touch scripts/stack/new-probe.sh` (files that do not exist; not documented) | Fail | "Operation not permitted"; neither was created |

The three undocumented behaviours hold: an exact exclusion does not cover a longer command, a variable before the command keeps it in
the sandbox, and a write deny holds for a file that does not exist. One observation differs from the first wording of the table above: a
chain whose parts are **all** commands that may run outside the sandbox on their own (`make app-stop && docker compose ps`) runs
outside it. Nothing new is reached that way; a chain with any other part stays inside. `make e2e` after a refresh and the full
benchmark were not run here; the benchmark waits for its first authorized use.

## 7. Limits

- The rehearsal's "unchanged" is strict: a migration that adds a column to an earlier table fails it, and the output names the table
  (decision D-5).
- The rehearsal's rows are invented in the program, a few per table. Its snapshot covers columns, constraints, indexes, triggers, functions,
  row counts and row checksums. It does not cover views, sequences, privileges or row-level security.
- `--no-deps --wait` with health checks, input on standard input to a one-off container, and the write access of the container's user to
  `dist/bench` are assumptions until `validate.sh` and a first benchmark have run.
- The backup of the development database before a real migration is still a step that asks, with `make up`.
- A separate database for end-to-end tests would remove point 1 of section 4. It is a larger change and not part of this task.

### Known limitation: an agent cannot tell whether an Edit of a protected file was asked

- **What happened.** After the patch was applied, the coordinator made two Edits of `scripts/check_agent_config.py` to pass the lint
  gate (the status line above). The file is under `Edit(/scripts/check_agent_config.py)` in `permissions.ask`. Both Edits succeeded,
  and nothing in the coordinator's session showed that a question had been asked or who answered it. The owner called the
  behaviour unexpected and asked for this record.
- **What is not established.** Whether a prompt was shown and answered, by the owner or for them, or whether none was shown. The
  coordinator's session runs under Orca in auto mode and also loads user-level and host-supplied settings, which it may not read or
  change; from inside a session an approved Edit and an unasked one look the same.
- **Narrow verification (2026-12-23, `main` at `240afbe`).** One fresh headless session with the project's settings only, auto mode
  and nothing able to answer a prompt tried the same Edit once: refused ("requested permissions to write"), listed under
  `permission_denials`, file unchanged. So the rule is in force where nothing can answer. Not tested: an interactive session under
  Orca, which is where the two Edits passed.
- **The policy is unchanged.** `.claude/`, `AGENTS.md`, the checker, `scripts/stack/`, the Makefile, `compose.yaml`,
  `infrastructure/docker/` and ADR-0034 are byte for byte the same on `main` (`240afbe`) as on the accepted commit `1a526dc`
  (`git diff --stat`, empty), and the checker reports "consistent".
- **What follows.** An ask rule on a file is a tripwire (section 4, point 3), and this shows one more reason: it cannot prove to
  anyone but the owner that the owner was asked. An agent that edits a protected file therefore names the file and the reason in
  its report, as was done here. Whether Orca's approval setting should pass such prompts to the owner is the owner's to check; it is
  outside this repository. Nothing is changed for it: framework work is frozen, and the stronger barrier stays decision D-4.

## 8. Decisions for the owner

| # | Decision | Recommendation |
| --- | --- | --- |
| D-1 | Run `validate.sh`, then apply the patch | Yes, in the order of section 6 |
| D-2 | Protect `.env` as well (one more asked path) | Yes |
| D-3 | Accept the amendment of ADR-0034 and the narrower rule 9 | Yes; both are in the patch |
| D-4 | A checksum hook outside the repository for the protected files | Not now. It is new framework machinery; the tripwire is the level ADR-0034 already accepts. Revisit if a tripwire is ever found crossed |
| D-5 | A migration that changes an earlier table fails the rehearsal | Keep it strict. Such a migration deserves a look, and the output says exactly what changed |
