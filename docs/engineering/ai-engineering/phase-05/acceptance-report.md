# Phase 05: Process variant explorer, acceptance report (for G2)

- Branch `phase-05/variant-explorer`, local only. Base `1139327` (`origin/main`). Last commit that changes code: `61b0cd8`.
- Written by the coordinator on 2026-12-22 from the [gate table](evidence/gate-table.md), the [reviews](evidence/reviews.md), the
  [orchestration facts](evidence/orchestration.md), the [benchmarks](../../../benchmarks/phase-05-variants.md) and the git history.
- **Every gate result names its commit.** The gates of the final commit, which adds only documents to `61b0cd8`, cannot be recorded in it.
  They are in the G2 report.

## 1. Outcome

**The phase is ready for G2.** All tasks are done, every budget is met, and the final review and the security audit approve with findings.
No blocker or major finding is open.

Pulse now answers "in which ways does this process run?" It groups the cases of a dataset into variants and ranks them, compares two
periods or other case filters, and brings similar variants together. The counts open onto their cases, and each case onto its events.

**Three things to know before you decide:**

1. **The final review found a false statement in ADR-0041 as you approved it at G1.** It is corrected, in the record and on the page
   (section 5).
2. **The four decision records are still *Proposed*.** Accepting them is your decision (section 9).
3. **The local evidence is the only evidence.** No CI has run (EX-1), and all reviews were made by Claude.

## 2. Scope delivered

| Requirement | Delivered |
| --- | --- |
| FR-1, FR-2 Ranking, and the facts of each variant | Yes. `itsm-tiny` gives the three hand-written variants of the roadmap |
| FR-3 What is left out | Yes: cases without a step, other events by lifecycle value, activities that never complete, and both totals of cases |
| FR-4 Filter by period and by first or last step | Yes |
| FR-5, FR-6 Comparison with *new*, *disappeared*, *in both* and *undetermined* | Yes. The recorded order is never presented as proven |
| FR-7 Largest error from unrecorded order | Yes, **corrected**: order-dependent *and* borderline cases (section 5) |
| FR-8 Stored comparisons | Yes. They open unchanged beside newer versions |
| FR-9 Similar variants at 1, 2 or 3 differing steps | Yes, with the difference step by step |
| FR-10 Every count opens its cases | Yes, tested on six logs, **with one exception**: some numbers in the list of similar variants have no list of their own in the API (accepted in the review of T15) |
| FR-11 Limits refuse, or state their scope | Yes |

**Size.** One new module (`modules/variants`), nine tables in three additive migrations, eighteen API paths, eight pages, six settings, and
no new dependency. No existing path, table or stored result changed. Two shared corrections came with it: nested cursors (TB-18, in part) and keyboard
access to scrolling tables (TB-20, in part).

## 3. Acceptance criteria

All eleven are met. The [gate table](evidence/gate-table.md) names the test of each.

| Criterion | Status |
| --- | --- |
| AC-1 The roadmap's hand-written variants | Met |
| AC-2 Fifteen fixtures agree with the engines and with an independent reference | Met |
| AC-3 One checksum per log, also from CSV, JSON and XES | Met |
| AC-4 Stored comparisons open unchanged beside newer versions (roadmap) | Met |
| AC-5 Every number equals its list | Met. This proves that both agree; that both are right rests on the fixtures and the reference |
| AC-6, AC-7 "Undetermined" is exact in both directions | Met |
| AC-8 Clusters keep their guarantee | Met |
| AC-9 Limits | Met |
| AC-10 Nothing claims that all pairs in a group are close | Met |
| AC-11 Exclusions are shown | Met; the first test covered only a log with nothing left out, and QA added the other |

## 4. Your G1 decisions, one by one

| Decision | Applied |
| --- | --- |
| G1-1 The four records as the basis | Yes. Two of their texts changed since: sections 5 and 6 |
| G1-2 Tables, migrations, paths, settings | As specified, no fourth migration |
| G1-3 Periods by case start only | Yes |
| G1-4 Budgets | All met, none changed |
| G1-5 Design direction | Applied with Unslop to the three groups of pages |
| G1-6 Models | Opus for the three engines and the final review, Sonnet for the other tasks |
| G1-7 Safeguards for the local database | Backup made and restored, migrations tried up and down on the copy, your data unchanged ([record](evidence/orchestration.md)). No volume was removed |
| G1-8 Common variants | Certain and unsure ones are two numbers, with the cases of each side. Totals and denominators are tested, also with coarse clocks and events at the same instant |
| G1-9 Benchmarks | Run through the project's API container. You did not have to run anything, but each run asked for your permission |
| G1-10 Codebase map | Updated for `61b0cd8` |

## 5. The correction of ADR-0041 (findings R-1 and R-2)

**What was wrong.** ADR-0041 said that a row's number of cases can be wrong by at most the *order-dependent* cases of its side. That leaves out
the *borderline* cases: those for which the unrecorded order of simultaneous events decides whether the filter selects them. An example
from the review: 3 selected cases, 1 borderline, none order-dependent. The page would have said that no error is possible, but one row can be
wrong by 1. For the same reason, "No variant is new" was sometimes more than the log proves.

**What changed.**

- The record, the threat model and the page now give the sum of both.
- "No variant is new" is said only where it is certain. Otherwise the page says "No variant can be called new".
- A new test tries every possible true order on random logs. The old bound cannot pass it.

**What did not change:** the classes, counts, stored results, API and migrations.

**Why the work continued without asking you.** The decision itself, how variants are compared and classified, is as approved. The correction
makes the text claim less. It is the kind of point you should see before you accept the record, so it stands first here. The G0 brief (FR-7)
keeps its old sentence, with a pointer.

## 6. Other changes to approved texts

| Text | Change | Commit |
| --- | --- | --- |
| ADR-0042 | The method for distances. The approved one needed up to 59 of the allowed 60 s for similar sequences. The new one takes 2 to 4 s and gives the same groups | `7c4cbb3` |
| ADR-0041 | G1-8 entered as your decision; a paragraph on what "none" may claim | `f794b3c`, `e679a4f` and the closing commit |
| `interface.md` | The words for an empty side, for "none", and ">99.9%" | `89cbdfd`, `8408d9d` |
| Plan | T18 and T19 as subagents, T20 by the coordinator, benchmarks without the owner | |

## 7. Benchmarks

One million events, three runs each, median time. [Full report](../../../benchmarks/phase-05-variants.md).

| Measure | Budget | Measured |
| --- | ---: | ---: |
| Grouping, ITSM | 6 s | 2.70 s |
| Grouping, nearly every case different | 14 s | 2.64 s |
| Comparison of two halves, ITSM | 3 s | 0.50 s |
| Comparison, nearly every case different | 8 s | 4.74 s |
| Comparison, dates without times | 20 s | 1.44 s |
| Comparison that uses up its limit | 20 s | 1.34 s |
| Similar variants, 1,000 variants of 200 steps | 60 s | 2.59 s |
| Highest memory of an attempt; with long names | 1,024; 1,434 MiB | 631; 727 MiB |
| Slowest stored page; slowest filtered page | 100; 300 ms | 20.7; 79.3 ms |
| Largest stored grouping; comparison; clustering | 60; 20; 1 MB | 43.1; 17.65; 0.49 MB |

- **Nearest to a budget:** the stored comparison, 17.65 of 20 MB, when nearly every case is its own variant.
- **Every checksum repeats** between runs.
- **Not measured or explained:** a full page of a group's members, and why one grouping took 5.30 s in the second benchmark (TB-24).

## 8. Quality and security

| Gate | Commit | Result |
| --- | --- | --- |
| `make check` | `61b0cd8` | Passed: 1,146 API tests, 370 web tests, 14 import contracts, types, contracts, notices |
| `make e2e` | `c44519d` | 44 of 44, no accessibility violation found by axe |
| Production build | `c44519d` | Passed |
| Secret scan, whole history | up to `61b0cd8` | No leaks in 299 commits, no new exception |
| Deliberate breaks | T17 and the engine checks | All caught. One was missed at first, and its check was extended |
| Security audit (T18) | `f921aee` | Approve with findings: no blocker, no major |
| Final review (T19) | `f921aee`, `c44519d` | Request changes (two majors), then approve with findings |

At the start of the phase there were 438 API, 159 web and 33 end-to-end tests. The findings and their triage are in the
[reviews](evidence/reviews.md): every one is fixed, in the backlog, or rejected with a reason.

**Accessibility** evidence is automated: axe at 1440, 390 and 320 px, and the keyboard alone. It is not a claim of conformance (RB-9). Three page
states have no such audit, because the running stack does not reach them on demand (TB-26).

## 9. Decisions for the owner at G2

1. **Accept the phase**, or ask for changes.
2. **Accept ADR-0039 to ADR-0042**, with the correction of section 5 and the method of section 6.
3. **Push the branch and open the pull request**, then merge it with a merge commit. The secret-scan exceptions of Phase 04.1 name commits, so
   the history must not be squashed or rebased.
4. **Confirm the backlog entries** TB-22 to TB-27 and their gates.
5. **Decide on fewer permission prompts** for later phases: three exact commands that no longer ask, and two that ask once instead of
   many times ([analysis and proposal](evidence/permission-prompts.md)). Nothing of it is applied.

TB-13, the fourth copy of the job code, is due **before Phase 06**, as you decided at G0. Phase 06 has not started.

## 10. Risks and debt

| Risk | State |
| --- | --- |
| Large answers for unusual logs | TB-22; before the public demo, with RB-8 |
| Old results stay until their dataset is deleted | TB-06 |
| Four copies of the job code | TB-13, before Phase 06 |
| Long case IDs in cursors, in all modules | TB-23 |
| A comparison has to finish within its lease; it does not renew it | The slowest measured takes 4.74 s; the lease is 600 s. TB-25 |
| Slow gates | TB-27 |
| Many permission prompts for routine work, which invite approval without reading | Section 9, point 5 |
| A database migrated by this phase does not work with older code | The three migrations can be reversed; that removes only the results of this phase |
| No CI since the billing lock | EX-1 |

## 11. What was left behind

Nothing was deleted that the phase did not create.

| What | Where |
| --- | --- |
| Worktrees and branches of the tasks | Orca; to remove after the merge. **The disk is nearly full** (about 4 GiB free), and each worktree with its packages takes about 1 GB |
| `ep001-commit-validation` and the worktrees of Phase 04.1 | Unchanged, as you asked |
| Databases `pulse_test_*` of interrupted runs, about 9 MB each | Local PostgreSQL |
| `pulse_p05_restore_check`, the restored copy of your local database (517 MB) | Local PostgreSQL. Not needed any more; yours to remove |
| The backup made before the migration | Git-ignored folder of the coordinator's worktree |
