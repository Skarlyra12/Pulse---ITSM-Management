# Phase 05: permission prompts, their causes and a proposal

Written on 2026-12-22 after the owner reported too many interruptions for routine work. **Nothing here is applied.** The permission
policy, the sandbox and the Makefile are unchanged. The proposal is for a later phase and needs the owner's decision.

## 1. What can be known

An agent does not see the prompts it causes. A command that was approved looks the same to it as one that never asked. So this
analysis matches the commands that were run against the rules in `.claude/settings.json`. An `ask` rule prompts every time, also in
`auto` mode, and an approval at G1 does not change that ([validation](../../validation.md), section 9).

The coordinator's records counted decisions, not prompts. That is why the first G2 report said "one interruption". It was wrong.

## 2. Recurring prompts and their causes

| # | Commands | Rule or cause | How often |
| --- | --- | --- | --- |
| 1 | `docker compose build`, `up`, `stop`, to put a merged change on the running stack before `make e2e`, and to stop it after | `Bash(docker compose build*)`, `up*`, `stop*` in `ask`. A rule for each subcommand, whatever its arguments | 7 in the closing stage. The restarts for the six earlier end-to-end runs were not counted |
| 2 | `docker compose run` for the benchmarks | `Bash(docker compose run*)` in `ask`. One command per log, so one prompt per log | At least 16: 15 result files and one failed run |
| 3 | `docker compose exec` for the backup, the restore, the migration rehearsal and read-only queries | `Bash(docker compose exec*)` in `ask`. The safeguards of G1-7 were run by hand, step by step, for three migrations | 3 in the closing stage. The rehearsals were not counted; they were many |
| 4 | `make up` | `Bash(make up *)` in `ask` | At least 1 |
| 5 | `git log ...; docker compose images` | The coordinator's mistake: a chained command matched `Bash(docker compose images*)`, and then failed in the sandbox | 1 |

**Known matches: at least 28**, of which 11 came in the closing stage alone. The real number is higher.

**Avoidable habits of the coordinator.** These matched no `ask` rule. Whether they prompted cannot be told from here, but the project's own
rules advise against them:

| Habit | Why it can prompt | In the closing stage |
| --- | --- | --- |
| A variable in front of a command (`NOW=... python3`) | Never approved automatically ([workflow](../../workflow.md)) | 2 |
| Files edited by a script in a heredoc, instead of the edit tool | A heredoc cannot be matched to a rule. Three entries in the Phase 04.1 list of interruptions had this cause | About 16 |
| Chains, pipes and `cd` in one command | Each part is judged, and one part is enough to ask | Many |

**Workers:** the 70 newest messages of the Orca run contain no permission prompt. Older ones were not read. They do contain ten urgent
notices, "Worker stopped without reporting", each for a worker that was only waiting for an answer or for its turn at the gate.

**Not known:** whether the browser tools prompted. They have no rule in the project.

## 3. Proposal

An `ask` rule always wins over an `allow` rule, so allowing a `docker compose` command means weakening the rule that guards all its other
forms. The proposal leaves every Compose rule as it is and adds **three exact commands** instead.

| New command | What it runs, fixed in the Makefile | Why it is safe enough |
| --- | --- | --- |
| `make app-refresh` | Builds the API and web images and restarts only `api`, `worker`, `scheduler` and `web`, **without** the `migrate` service | It cannot migrate the database. With an older schema the API is not ready, and the end-to-end suite fails |
| `make app-stop` | Stops the same four services | PostgreSQL, Redis and all volumes stay |
| `make db-report` | One fixed query in a read-only transaction: databases with sizes, number of datasets and events, schema version | No free SQL |

```text
permissions.allow          + Bash(make app-refresh)   + Bash(make app-stop)   + Bash(make db-report)
sandbox.excludedCommands   + make app-refresh         + make app-stop         + make db-report
permissions.ask            + Edit(/Makefile)
sandbox.filesystem.denyWrite + ./Makefile
```

- **Exact, without a wildcard.** With any argument the command matches nothing, stays in the sandbox and fails.
- **The Makefile becomes a protected file.** Today an agent can change the recipe of `make check`, which already runs outside the sandbox. The
  last two lines close that as well. Phase 05 did not change the Makefile, so this would have cost no prompt.
- **The checker** (`scripts/check_agent_config.py`) gets the three commands in its reviewed lists and compares their recipes.

**One prompt instead of many, still asked:**

| New command | Replaces |
| --- | --- |
| `make migration-rehearsal` | Backup, restore into a database of its own, upgrade, downgrade, upgrade, and the comparison of all tables. It also leaves the proof that G1-7 had to record by hand |
| `make bench-variants` | All logs of a benchmark in one run |

**What keeps asking, on purpose:** `make up` (it migrates your local database), `make down`, every direct `docker compose exec`, `run`, `down`, `rm`
and `config`, pushes, GitHub writes, Orca gates, and changes to the policy.

**Without any permission change,** from now on: one command per call; no variable prefixes; files changed with the edit tools; stack restarts
grouped, one before the last end-to-end run instead of one for each correction.

### Expected effect

| Stage | Prompts now | With the proposal |
| --- | --- | --- |
| A merge that needs an end-to-end run | 2 to 3 | 0 |
| A benchmark | One per log | 1 |
| A migration with its safeguards | Many | 1, and 1 for `make up` |
| Closing the phase | 11 | 0 or 1 |

### What it costs

- New code of the phase would run against your local database without a question each time. The G1 approval would cover it, as it did in
  this phase, but the prompt would no longer remind you. A separate database for the end-to-end tests would remove that risk. It is a
  larger change.
- It amends ADR-0034 and shared rule 9, which says that starting or stopping the stack needs your approval.
- The recipes above are a design. They have not been run. `--no-deps` has to be tried before the commands are allowed.

**Recommendation:** decide it with G2, and make the change as a small framework task of its own before the next phase, in protected files
that only you can approve.
