# Phase 06: Conformance checking, closure report

**Phase 06 is accepted** (owner, G2, 2026-12-28: a conditional go whose condition was met the same day). It is merged
into `main` as pull request #20. This is the entry point to its evidence; the details are in the linked records.

## 1. The merge

Checked by the coordinator on 2026-12-29, after `git fetch`.

| Check | Result |
| --- | --- |
| Merge commit | `3fb5b6bc783b17cdfe7e1c26d7b3e2f3fa688256`, 2026-12-29 13:39:14 UTC, pull request #20 |
| Parents | `43b7359` (the phase base) and `adb6c25` (the accepted commit), so a merge commit with the history kept: 218 commits of the phase and the merge |
| Contents | The tree of `main` is the tree of `adb6c25`: `git diff adb6c25 origin/main` is empty |
| Secret-scan exceptions | Unchanged since the two fingerprints the owner approved during the phase. The history was not rewritten |
| Remote CI on the pull request | **Did not run.** Four jobs ended after 2 s with the annotation "The job was not started because your account is locked due to a billing issue", and the end-to-end job was skipped. That is EX-1, not a result of the code |

## 2. What was delivered

| Item | Result |
| --- | --- |
| Reference models that a person declares and imports as a document | Delivered, with refusals, identity and deletion |
| A verdict per case over every admissible order: conforming, deviating, undetermined with its reason | Delivered. A deviating case that may only be unfinished is marked |
| Least-cost alignments, deviations per case and per activity, two fitness figures | Delivered |
| Stored, immutable results that open onto cases and events | Delivered |
| Three noisy synthetic logs with hand verdicts written before the engine | Delivered: 106 hand verdicts, all matched |
| ADR-0044 to ADR-0046 | **Accepted** at G2, with the amendments of ADR-0044 and ADR-0046 |
| Precision | Not built. Deferred beyond v1.0 by the owner at G1 (TB-30) |

One new module (`conformance`), seven tables in two additive migrations, sixteen API operations, eight pages, twelve
settings, no new dependency.

## 3. Evidence

| Record | What it holds |
| --- | --- |
| [G0](g0-decision.md), [G1](g1-decision.md) and [G2](g2-decision.md) decisions | The owner's decisions, the benchmark exceptions, the condition of G2 and how it was met |
| [Acceptance report](acceptance-report.md) | Scope, criteria, targets against results, departures, gates by commit, open risks |
| [Reviews](evidence/reviews.md) and [triage](evidence/triage.md) | The security audit and the review of the branch, with the end of every finding |
| [Gate table](evidence/gate-table.md) | The test of each criterion |
| [Orchestration](evidence/orchestration.md) | Tasks, routes, gates run by the coordinator, deviations |
| [Benchmark](../../../benchmarks/phase-06-conformance.md) | One million events; no failure of execution; three targets missed |
| [Budgets](budgets.md), section 9, and [EX-2](../../exceptions-and-release-blockers.md) | The three misses as the owner accepted them, with the targets unchanged |

**Final gates before the merge**

| Gate | Commit | Result |
| --- | --- | --- |
| `make check` | `7ab20f9` | Passed, exit 0: 2,415 API tests, 562 web tests, 17 import contracts kept, mypy clean |
| `make e2e` | `6b7889b` | **Failed, because of the fix of TB-36:** 52 passed, 1 failed, 4 did not run. A test that reads every deviation sentence did not know the new words |
| `make e2e` | `ddfacd7` | Passed: 57 of 57, with the spec corrected and the new sentence expected on a real case |
| gitleaks 8.30.1, full history | `adb6c25` | No leaks in 497 commits |

Only documents differ between `ddfacd7`, `7ab20f9` and `adb6c25`. Before G2, `make e2e` on `eca6cea` failed once on a
test of Phase 04 and passed when run again; both results stay on record (TB-28, part (d)). `npm run build` and
`actionlint` last ran on `eca6cea`, before the fix; the web image built with the fix compiled. No CI has run (EX-1).

**What the evidence does not show.** Every review of the phase was made by Claude agents. The fix of TB-36 and the
change of its end-to-end spec were read by the coordinator only. The exit criterion is proved on three synthetic logs
of 100 cases each ([acceptance report](acceptance-report.md), section 2).

## 4. Exceptions and release blockers after this phase

Nothing was closed or removed. The full text is in the [register](../../exceptions-and-release-blockers.md).

| ID | What | State |
| --- | --- | --- |
| EX-1 | No remote CI since the billing lock | Open; seen again on pull request #20 |
| EX-2 | Three performance targets of this phase are missed: another request during an import (207.7 ms at most against 100 ms, material), the slowest accepted import (2.177 s against 2 s), the stored ITSM result (65.3 MB against 60 MB) | Accepted by the owner for v1.0 on 2026-12-28. The targets are unchanged and the misses stay misses |
| RB-8 | Request rate limits in front of the public demo | Open; its scope now includes the conformance paths |
| RB-10 | Database error texts in the log can quote row data (the rest of TB-39) | Open, new. Mandatory before any public deployment; Phase 09 |
| RB-1 to RB-7, RB-9 | As before the phase | Unchanged: RB-6 implemented since Phase 01, RB-1 partly addressed, the others open |

## 5. Backlog entries of this phase

The full text is in the [technical backlog](../../technical-backlog.md). No earlier entry was removed.

| ID | What | Severity | Target |
| --- | --- | --- | --- |
| TB-30 | Precision is not built | Not a defect | Deferred beyond v1.0 (owner, G1) |
| TB-31, TB-32 | Narrowed conformance lists and the model counts have no index of their own | Minor | Backlog |
| TB-33 | The dataset lock at publication is stronger than its documentation says | Minor | Backlog |
| TB-34 | A transient database error during the bulk insert is not retried | Low | Backlog |
| TB-35 | A model name with outer whitespace never matches an imported step | Minor | Backlog |
| TB-36 | The case page implied an order for two records of one instant | Minor | **Closed** 2026-12-28, in the wording. The page knows a shared instant per case, not per pair |
| TB-37 | Pages by place can end inside an instant | Minor | Backlog |
| TB-38 | No bound on the deviation rows of a result | Major | **Closed** 2026-12-25 (limit of 500,000 rows), measured on 2026-12-28 |
| TB-39 | Logged tracebacks and database error texts can hold submitted data | Major | Fixed in part on 2026-12-25; the rest is **RB-10**, Phase 09 |
| TB-40 | A long activity name that only a model has breaks every check against that model | Minor | Backlog |
| TB-41 | No `Host` validation (older than this phase) | Minor | Backlog |
| TB-42 | A case-list cursor can be longer than the API accepts (the finding of TB-23) | Nit | Backlog |
| TB-43 | A possible deadlock between publication and the deletion of a dataset | Not rated | Backlog |
| TB-44 | The row limit refuses a whole check, so such a log gets no verdict | Minor | Deferred beyond v1.0 (owner, 2026-12-25) |
| TB-45 | Deleting a model during publication answers 503 after 5 s, not 409 | Minor | Backlog |
| TB-46 | Names break inside a word at 390 and 320 pixels in three tables | Minor | Backlog |
| TB-47 | A model is built in a thread of the one API process | Minor for one local user | Backlog; with RB-8 and EX-2 |

Earlier entries that this phase extended: TB-06 (result sizes measured), TB-22 (large answers of the conformance lists;
**mandatory before a public demo**), TB-23, and TB-28, whose parts (b), (c) and (d), tests that failed once and passed
when run again, are investigated in Phase 09 without a weaker assertion.

## 6. Remaining risks

| Risk | Severity | Where |
| --- | --- | --- |
| Database error texts in the log can quote row data | Major | RB-10, TB-39 |
| Another request waits while a model near the limits is imported; imports at once are not capped and were not measured | Material miss, accepted for v1.0 | EX-2, TB-47, RB-8 |
| A log that deviates much from its model gets no verdict at all | Minor | TB-44 |
| Large answers for unusual logs | Minor | TB-22 |
| Three tests failed once each under load; the causes are not known | Minor | TB-28 |
| Page states that QA did not reach in a browser | Minor | [Acceptance report](acceptance-report.md), section 8 |
| A database migrated by this phase does not work with older code | Info | The two migrations can be reversed; that removes only conformance models and results |
| Every review was by Claude agents; the independence of the engine's later changes from the hand verdicts is not shown by the repository | Info | [Acceptance report](acceptance-report.md), sections 7 and 9 |
| No CI since the billing lock, so every gate is local | Release blocker | EX-1 |

## 7. Temporary resources

Inventory of 2026-12-29. **Nothing was deleted,** and the owner has deferred the cleanup. The data volume had 26 GiB
free of 460 GiB.

| What | State |
| --- | --- |
| 14 task worktrees used by this phase (`p05-t02-fixtures` to `p05-t15-similar`, reused from Phase 05) | Each holds a `p06-*` branch that is contained in `main`. Uncommitted and untracked files were not checked: the coordinator's sandbox cannot read these folders, which is also why git lists them as "prunable" from here. They must not be pruned on that word |
| 13 older task worktrees (`p05-check-*`, `p041-*`) and `ep001-commit-validation` | As in the [closure report of Phase 05](../phase-05/closure-report.md); `ep001-commit-validation` is kept by the owner |
| 20 local `p06-*` task branches | All contained in `main` |
| Delivery branches `phase-06/conformance-checking`, local and remote | Contained in `main`; kept, like those of the earlier phases |
| Database `pulse` | 1,042 MB, schema `a3d8f1c6b2e9`, 28 datasets, 1,344,069 events (`make db-report`). It holds the reference model "Incident management", imported by the end-to-end runs. **Kept** |
| Database `pulse_test_9cf27409dbec` | 8 MB, no connection; left by a stopped gate run |
| `dist/p06/backup/pulse-before-phase06.dump` | 59,582,001 bytes, the state before the migrations of this phase. **Kept** (owner, G2) |
| `dist/bench/conformance/` | 2.8 MB: the original raw reports of the two trials and of the full run, and the ledger. **Kept** (owner, G2). The published raw file differs from the original by 29 removed `cache_key` lines; the SHA-256 of the originals is in the preface of the benchmark report |
| `dist/p06/` without the backup | About 8 MB: the coordinator's notes, the pull request text, the evidence of the two failed end-to-end runs |
| The benchmark's throwaway databases | None left: 27 names in the ledger, none in `make db-report` |

## 8. Lessons for the next phase

These are observations. The engineering framework stays frozen; the owner approved a leaner execution for Phase 07 in
principle at G2.

- Nineteen tasks with a gate each cost more in waiting than in work: the complete gate takes over 20 minutes and only
  one can run. Fewer, larger tasks with targeted tests in the worker, and the complete gate at a few integration points.
- Fixtures and hand verdicts written before the engine, by another role, found real disagreements early. Keep that.
- A change of one sentence on a page can fail an end-to-end test that reads every sentence. Search the specs for the
  words before the change, not after the gate.
- A published raw file is scanned like code: identities that look like keys stop the secret scan. Leave them out of the
  published file from the start and say so.
- A benchmark script needs a short trial before the full run. Two trials found two defects of the script.
- Decide the fate of a missed target before the benchmark runs: the plan's rule for "recorded" against "material" made
  the owner's decision quick.
- No worker starts from a merge that has not passed the gate.

## 9. After this phase

Phase 07, organizational and SLA intelligence, starts with one design gate. Its design package is prepared after this
closure; no implementation begins before the owner approves it. Phase 08 stays deferred to v1.1. The release blockers
and every backlog entry above stay as they are.
