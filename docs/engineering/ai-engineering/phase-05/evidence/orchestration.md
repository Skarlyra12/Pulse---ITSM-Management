# Phase 05: orchestration facts

Recorded by the coordinator while the phase ran, for the [acceptance report](../acceptance-report.md). Orca Run `run_af4c7da606e4`.
Phase base `1139327` (`origin/main`), implementation baseline `78bc990`, G1 recorded in `f794b3c`. Times are local commit times:
the first task started on 2026-12-21 at 16:48, and the last fix was committed on 2026-12-22 at 03:03.

## Tasks, routes and outcomes

All 32 Orca tasks are completed; none failed or was cancelled. They are the plan's tasks, the three checks and the follow-up rounds,
without T18, T19 and T20, which did not run in Orca. Reviews are in [reviews.md](reviews.md).

| Task | Role | Model, effort | Result |
| --- | --- | --- | --- |
| T2 fixtures | engineer | Sonnet, medium | `5cf353a` |
| T3 reference | qa-engineer | Sonnet, medium | `fcddbc3`; 34 tests. The coordinator fixed style and seven type errors, because no worker can run mypy |
| T4 grouping engine | engineer | **Opus, high** | `2a091e5`, `43a8787`, `b17de7f`; review fixes `1170502` |
| Check T4 | qa-engineer | Sonnet, medium | **The engine agrees with the reference**: 3,200 comparisons on random logs, the 19 committed logs, and discovery as a third opinion. Three deliberate breaks caught (46, 22 and 36 tests failed) |
| T5 shared fixes | engineer | Sonnet, medium | `50e882e`, `1f40c50`, `92d2d15`; the tests failed first (3 failed, 438 passed); review fixes `be23573` |
| T6 grouping service | engineer | Sonnet, high | Ten commits, `23c9b97` to `b9abc51`; six gate runs |
| T7 grouping benchmark | engineer | Sonnet, medium | Script `baaf930`, second round `6636db8`, report `f9d46d9` |
| T8 comparison engine | engineer | **Opus, high** | `e67253e`, `27e28a4`, `eaac1f6`, `876aa41` |
| Check T8 | qa-engineer | Sonnet, medium | **Agrees** on about 1,000 comparisons. One break (what a variant "could be") was not caught at first; the check was extended until it was |
| T9 cluster engine | engineer | **Opus, high** | `1868df1`, `d67b096`, `fbc3d81`, `e6a83ea`; two follow-ups for speed, `5375936` and `2effd0f`: 47 s to 3.8 s on the slowest shape, with the same rows |
| Check T9 | qa-engineer | Sonnet, medium | **Agrees**: 4,000 random tables and pairs per run (20,000 once), 19 logs under three budgets, five deliberate breaks caught |
| T10 comparison service | engineer | Sonnet, high | Eleven commits, `f04f8a7` to `207bc5d` |
| T11 cluster service | engineer | Sonnet, medium | Six commits, `b23f504` to `1ad536f` |
| T12 benchmarks | engineer | Sonnet, medium | Script `868c91a`, data `81fbbba`, report `080b490` |
| T13 ranking pages | engineer, Unslop | Sonnet, medium | Ten commits, `d606af8` to `2db005f`; fix round `a5680fb` after the first end-to-end run and the first look |
| T14 comparison pages | engineer, Unslop | Sonnet, medium | `62f2aec`, `6de3fe0`, `be8479b`; rounds `69eaae0`, `a9178be`, `89cbdfd`; final fix round `8408d9d` |
| T15 similar variants page | engineer, Unslop | Sonnet, medium | `2842499`, `d2976b2`, `da88deb`; round 2 `c8c61f8` |
| T16 documents | architect | Sonnet, medium | `73ef4ea`, `07ddc30`, `d1aac82` |
| T17 QA | qa-engineer | Sonnet, medium | `91236e8`, `2f20fa2`, `5aa64ed`; round 2 `ab7eb6c`; final fix round `1b51a5f` |
| T18 security audit | security-auditor | Sonnet | On `f921aee`: approve with findings |
| T19 final review | independent-reviewer | **Opus, high** | On `f921aee`: request changes; on `c44519d`: approve with findings |
| T20 closing | coordinator | Opus | This file, the reports, backlog, roadmap, README and codebase map. The plan allowed an architect or the coordinator |

Two read-only Sonnet subagents read the changed code for the update of the [codebase map](../../../../CODEBASE_MAP.md).

## Gates run by the coordinator

| Commit | Command | Result |
| --- | --- | --- |
| `78bc990` | `make check` | exit 0: 438 API, 159 web, 11 import contracts |
| Merge of T2 to T5 | `make check` | **failed**: seven type errors in the reference's tests |
| `76c3abe` | `make check` | exit 0: 588 API, 164 web, 12 contracts |
| Merge of T6, T7, T9 | `make check` | **failed**: three type errors in the benchmark script |
| `05b9cd4` | `make check` | exit 0: 1,043 API, 164 web, 14 contracts |
| `d6ee70c` with the check of T8 | `make check` | exit 0: 1,105 API, 164 web |
| Merge of T11 and T13 | `make check` | exit 0: 1,134 API, 230 web |
| Merge of T11 and T13 | `make e2e` | **failed**: 35 passed, 1 failed, 2 not run. A field error did not wrap at 390 px |
| Merge of T12, part 1 | `make check` | **failed**: four type errors in the benchmark script |
| `3b32186` | `make check`, `make e2e` | exit 0: 1,134 API, 238 web; 38 end-to-end tests |
| Merge of T14 | `make test-web`, types, `make e2e` | exit 0: 291 web; 39 end-to-end tests |
| Recording runs for T14 and T15 | `make test` | 1 failed on purpose each time: the run writes the recorded answers, which are then committed |
| `1cd8871` | `make test-web`, types, `make e2e` | exit 0: 351 web; 40 end-to-end tests |
| `81fbbba` | `make check` | exit 0: 1,136 API, 359 web |
| `242b9a8` | `make e2e` | exit 0: 41 passed |
| `f921aee` | `make check` | exit 0: 1,142 API, 360 web |
| `2833ea7` | `make e2e` | exit 0: 44 passed |
| `c44519d` | `make e2e` | exit 0: 44 passed (35.9 s) |
| `c44519d` | `make check` | **failed**: two type errors in a new test. One line, `61b0cd8` |
| `61b0cd8` | `make check` | exit 0: 1,146 API (412 s), 370 web, 14 contracts |
| All refs, 299 commits | gitleaks 8.30.1, `git . --log-opts="--all"` | no leaks found |

`61b0cd8` is the last commit that changes code. The runs on the final commit, which adds documents only, are in the G2 report.

## The owner's safeguards for the database (G1-7)

| Safeguard | What was done |
| --- | --- |
| A recoverable backup first | `pg_dump` of the local `pulse` database (28 datasets, 1,344,069 events, 59.5 MB), kept in a git-ignored folder |
| Restore proven | Restored into a database of its own; all 17 tables equal the original in row count and in an order-independent checksum |
| Migrations tested on an isolated database | On the restored copy, for each of the three migrations: upgrade (every existing table unchanged), downgrade to the old head (all 17 tables and the version row equal the original, no trigger function left), upgrade again |
| Backup still current | Just before `make up` the local database had the same 17 checksums as at the backup |
| Data kept | The local database was migrated on 2026-12-22 by `make up`. At the end of the phase it has the same 28 datasets and 1,344,069 events as the backup, and no variant results. No volume was removed and no destructive command was run |

There is no script for this in the repository: the checks were made by hand with `docker compose exec`, and this table is their record.
`test_migrations.py` covers upgrade, downgrade and existing data in every run of the gates.

## Interruptions of the owner

| # | What | Cause |
| --- | --- | --- |
| 1 | The G1 decision | Planned governance gate |
| 2 | Permission prompts for routine commands: **at least 28, probably many more** | Rules that ask for every Compose command, and habits of the coordinator. Causes and a proposal: [permission-prompts.md](permission-prompts.md) |
| 3 | The owner's correction on autonomy, 2026-12-22 | The prompts of line 2, which the coordinator had not counted |

No other question went to the owner in the conversation between G1 and G2. Workers' questions (recorded answers for T13, T14 and T15, contract
details for T3, whether a test may change a recorded count: no) were answered by the coordinator. The exception for one Orca gate
was not used, because no such gate existed.

## Where the plan had to be adapted

- **Benchmarks without the owner (G1-9).** The plan expected the owner to run them. The project's API container runs the script through
  `docker compose run`, an authorized path, so no terminal work was needed.
- **T18 and T19 as guarded subagents,** as in Phase 04.1. T20 by the coordinator.
- **T15 started before the full gate** on the merge of T14, on purpose: T14 changed only the web app, and its tests, lint and
  types had passed.
- **Worktrees reused.** The disk was nearly full, so T16, T17 and the fix round worked in worktrees of finished tasks.

## Surprises and mistakes

- **Workers cannot type-check Python**, because mypy needs uv's Python. Type errors reached the phase branch four times, the last one in
  the final fix round. Rule since the first: no worker starts from a merge that has not passed `make check`.
- **The first memory figures were wrong.** On Linux, `ru_maxrss` of a new process starts at its parent's peak. T7 noticed that two
  numbers were equal. The coordinator had already reported them as measured, and corrected that ([evidence](README.md), section 5).
- **A false bound survived until the final review** (R-1 in [reviews.md](reviews.md)). It came from the approved specification, and every
  check repeated its question. Only a reviewer who asked another one found it.
- **The first look at the running pages** showed five defects that no test had, among them headings larger than the page title. The
  later pages were looked at on real data as well.
- **A wrong sentence came from the coordinator:** the closing sentence for an empty side (T14).
- **A mistyped commit label** in one benchmark run. The run finished, so that the script removed its own database, and was repeated. Both
  gave the same checksums.
- **Gate time doubled**, from 215 s to 412 s for the API tests, and only one gate can run at a time (TB-27).
- **Checks that had to be strengthened:** the coordinator refused a lowered threshold in the check of T8, and a break that was not
  caught led to a better check.

## Subscription

Everything ran on the owner's existing subscription, with no paid API, no added credits and no change to an account or to settings. No
command available here shows what share of the plan's limits was used; the owner's account page does. Tokens are known only for the last
subagents, as their runs reported them:

| Subagent | Tokens (about) | Time |
| --- | ---: | ---: |
| Review of T12 (Sonnet) | 183,000 | 124 s |
| T18 security audit (Sonnet) | 300,000 | 175 s |
| T19 final review (Opus, high) | 75,000 | 321 s |
| T19 recheck (Opus, high) | 162,000 | 129 s |

The working log has no entry of a limit being reached.
