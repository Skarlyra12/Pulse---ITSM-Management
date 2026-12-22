# Phase 05: Process variant explorer, closure report (G3)

**Phase 05 is accepted** (owner, G2, 2026-12-22). It is merged into `main` as pull request #15.
This is the entry point to its evidence; the details are in the linked records.

## 1. The merge

| Check | Result |
| --- | --- |
| Merge commit | `5d3ae840c0625723b0a4df3b7b0b8125071d27e0`, 2026-12-22 17:05:00 UTC |
| Parents | `1139327` (the phase base) and `6c90216` (the accepted commit), so a merge commit with the history kept |
| Contents | The tree of `main` is the tree of `6c90216`: `git diff 6c90216 origin/main` is empty |
| Secret-scan exceptions | Unchanged. No new exception; the history was not rewritten |

## 2. What was delivered

| Item | Result |
| --- | --- |
| Variant ranking with filters | Delivered |
| Comparison of two periods or filters | Delivered. A difference that unrecorded order could explain is called undetermined |
| Similar variants at 1, 2 or 3 differing steps | Delivered |
| Counts open onto cases, cases onto events | Delivered, except some numbers in the list of similar variants, which have no list of their own in the API |
| ADR-0039 to ADR-0042 | **Accepted** at G2, with the corrected ADR-0041 and the distance method of ADR-0042 |

One new module, nine tables in three additive migrations, eighteen API paths, eight pages, six settings, no new dependency.

## 3. Evidence

| Record | What it holds |
| --- | --- |
| [Decisions](g1-decision.md) | The owner's decisions at G1 and G2 |
| [Acceptance report](acceptance-report.md) | Scope, criteria, the correction of ADR-0041, benchmarks, gates by commit |
| [Reviews](evidence/reviews.md) | The security audit and the final review, with every finding |
| [Gate table](evidence/gate-table.md) | The test of each criterion |
| [Orchestration](evidence/orchestration.md) | Tasks, routes, gates run by the coordinator, interruptions, mistakes |
| [Permission prompts](evidence/permission-prompts.md) | The prompts of the phase and their causes |
| [Benchmarks](../../../benchmarks/phase-05-variants.md) | One million events, every budget met |

**Final gates before the merge**

| Gate | Commit | Result |
| --- | --- | --- |
| `make check` | `6c90216` | Passed: 1,146 API tests, 370 web tests, 14 import contracts |
| `make e2e` | `a8979c2` | 44 of 44, no accessibility violation found by axe |
| Production images | `ab48135` | Built |
| gitleaks 8.30.1, full history | `6c90216` | No leaks in 303 commits |

Only documents differ between these commits. No CI has run (EX-1). The gates of the closure documents are in their pull request.

**Found after the merge: one intermittent web test.** `Ranking.test.tsx`, "reports a ranking that did not load as a failure, never as an
empty one", failed once in `make check` on the first closure commit, which changes documents only: the status callback had not yet
received the message that the page already showed. It passed in the run before and in the two runs after. Whether the test asserts too
early or the page reports its status late is not examined. It has no backlog entry yet; that is the owner's decision.

## 4. Backlog entries of this phase

All six are open. Their full text is in the [technical backlog](../../technical-backlog.md).

| ID | What | Severity | Scope | Target |
| --- | --- | --- | --- | --- |
| TB-22 | Answers of the variant pages are bounded in rows, not in bytes | Minor | Variants API and the web filter form: one variant's repeated activities, the list of all activities, pages with long names | **Mandatory before a public demo**, with RB-8 |
| TB-23 | A long non-ASCII case ID can make a cursor longer than a list accepts | Low | Every paged list: events, discovery, analytics, variants | Backlog; one fix for all lists |
| TB-24 | Open benchmark points: a full page of a cluster's members was never timed; one grouping took 5.30 s unexplained; older scripts read memory wrongly on Linux | Minor | Benchmark scripts and reports of Phases 01 to 05 | Backlog; before the older scripts run on Linux (with TB-04) |
| TB-25 | Small points of the variant explorer, among them a comparison that does not renew its lease | Nit | Module `variants` and its pages | With the next change to these files; the lease with TB-13 |
| TB-26 | Page states and properties without a test | Minor | End-to-end and accessibility tests of variant jobs, the access log, one possible deadlock | Backlog |
| TB-27 | Slow gates, and only one at a time | Minor | The test setup of all worktrees | Backlog. The last run took 732 s for the same tests that took 412 s; not explained |

**Before Phase 06 (mandatory):** TB-13, one copy of the job code instead of four, as its own reviewed task.

## 5. Remaining risks

| Risk | Severity | Where |
| --- | --- | --- |
| Large answers for unusual logs | Minor | TB-22 |
| Old results stay until their dataset is deleted | Low | TB-06 |
| Four copies of the job code | Minor | TB-13 |
| A database migrated by this phase does not start with older code | Info | The three migrations can be reversed; that removes only variant results |
| Every review of the phase was by Claude agents; Codex is deferred | Info | [Reviews](evidence/reviews.md) |
| No CI since the billing lock, so every gate is local | Release blocker | EX-1 |
| Many permission prompts for routine work | Process | [FM-01](../maintenance/fm-01-routine-stack-commands.md), a design that waits for the owner |

## 6. Temporary resources

Inventory of 2026-12-22. **Nothing was deleted.** The data volume had 4.9 GiB free of 460 GiB.

### Worktrees and branches

| What | State | Proposal |
| --- | --- | --- |
| 17 worktrees of this phase: `p05-check-t04`, `-t08`, `-t09`, and `p05-t02-fixtures` to `p05-t15-similar` | Every branch is contained in `main`. **Uncommitted and untracked files were not checked:** the coordinator's sandbox cannot read these folders | Remove, with the branch, after the check of the procedure below |
| 10 worktrees of Phase 04.1: `p041-t10b-docs`, `-t2-engine`, `-t2b-engine`, `-t3-error`, `-t4-web`, `-t4b-fix`, `-t5-bounds`, `-t7-qa`, `-t7b-compat`, `-t7c-tests` | The same | The same |
| `ep001-commit-validation` | One commit that is not in `main`, and an uncommitted change | **Keep** (owner) |
| Eleven experiment branches (`ep001`, `ep01`, `ep03`, `ep05`) | Commits that are not in `main` | **Keep** |
| Five experiment branches contained in `main` (`ep00-codex-review`, `ep001-codex-review`, `ep01-isolation`, `ep04-eng`, `ep04-rev`) | Cited as evidence by the benchmark reports | Keep; they take no space worth naming |
| Delivery branches, local and remote (`phase-00` to `phase-05`, `integration/...`, `review/...`) | All contained in `main` | Keep |
| The main checkout | On `phase-04/performance-analytics` | Untouched |

Sizes are not known from here. The procedure prints them.

### Databases (PostgreSQL of the `pulse` stack)

No temporary database has an open connection.

| Database | Size | Content | Proposal |
| --- | ---: | --- | --- |
| `pulse` | 852 MB | The development database: 28 datasets, 1,344,069 events | **Keep** |
| `pulse_p05_restore_check` | 517 MB | The copy restored for the migration rehearsal of this phase | Drop |
| `pulse_test_01a50a4d8f2a`, `_0893caa1968a`, `_b579ad5dd761` | 7 MB each | No tables | Drop |
| `pulse_test_10f334b47138`, `_28bd8ddb0cd1`, `_8f973052cc73`, `_fd5d2902c050` | 8 to 9 MB each | Schema of Phase 04; synthetic data or none ([inventory of Phase 04.1](../phase-04.1/closure-report.md)) | Drop |

The seven test databases are the same seven as in the inventory of Phase 04.1. This phase left none.

### Files

| What | Size | Proposal |
| --- | ---: | --- |
| `/tmp/pulse-before-phase05.dump` in the PostgreSQL container | 59.5 MB | Delete. The same file is in the coordinator's `dist/p05/backup/` |
| `dist/p05/backup/` in the coordinator's worktree (git-ignored) | 63 MB with its notes | Keep until the owner no longer wants the state before Phase 05 |
| `dist/npm-cache/` in the coordinator's worktree | 138 MB | Delete; npm downloads it again |
| Docker build cache and untagged images | Not measured: the sandbox cannot reach Docker | Section below |

### Procedure (one approval, run by the owner)

From the coordinator's worktree, in the owner's own terminal. The script is `dist/p05/cleanup.sh` (git-ignored).

1. **Look first.** `sh dist/p05/cleanup.sh check` is read-only. It prints the size and the state of each of the 27 worktrees.
2. **Remove the worktrees.** `sh dist/p05/cleanup.sh remove` calls `orca worktree rm --worktree name:<name> --delete-branch` for each
   worktree that passes every check, never with `--force`. A worktree is kept when it has an uncommitted or untracked file, when its
   commit is not in `origin/main`, or when it has a git-ignored file that is not a package, a cache or build output. Orca applies its
   own check as well, and deletes a branch only when it can prove that it is merged.
3. **Drop the eight temporary databases and the copy of the backup:**

   ```sh
   docker compose exec -T postgres sh -c 'for d in pulse_p05_restore_check pulse_test_01a50a4d8f2a pulse_test_0893caa1968a pulse_test_10f334b47138 pulse_test_28bd8ddb0cd1 pulse_test_8f973052cc73 pulse_test_b579ad5dd761 pulse_test_fd5d2902c050; do dropdb -U "$POSTGRES_USER" "$d"; done; rm /tmp/pulse-before-phase05.dump'
   ```

   Each database is named in full. `pulse` is not in the list, and no volume is touched.
4. **Optional, the largest unknown: Docker.** `docker system df` shows what the images and the build cache take. `docker builder prune`
   removes build cache only, and `docker image prune` removes untagged images only. Both act on every project of this machine, not only
   on Pulse; they cost a rebuild, never data. **Do not** run `docker system prune --volumes` or `docker volume prune`: they would erase
   the development database.

What cannot be recovered afterwards: the git-ignored packages and caches of the removed worktrees, which are installed again on demand,
and the eight databases, of which none holds anything that is not in the repository or in `pulse`.

## 7. Lessons for later phases

These are observations. Any change to the framework is a separate decision.

- Count permission prompts by matching the commands against the policy. An agent does not see them.
- One command per call, files changed with the edit tools, and one stack restart before the last end-to-end run.
- Give the final reviewer hand examples to work out. Every check that repeats the specification's question agrees with a wrong
  specification.
- No worker starts from a merge that has not passed `make check`: workers cannot type-check Python.
- Measure memory of a child process on Linux with `VmHWM`.
- Look at the running pages on real data when the first page of a group merges.

## 8. After this phase

Phase 06 has not started. Before it, in this order and each with the owner's approval: the cleanup of section 6, the maintenance task
[FM-01](../maintenance/fm-01-routine-stack-commands.md), and TB-13.
