# Phase 07: Organizational and SLA intelligence, closure report

**Phase 07 is accepted** (owner, G2, 2026-12-31: a conditional go, with the results of the last gate preserved as they
are). It is merged into `main` as pull request #22. This is the entry point to its evidence; the details are in the
linked records.

## 1. The merge

Checked by the coordinator on 2026-12-31, after `git fetch`.

| Check | Result |
| --- | --- |
| Merge commit | `193dbd1c022532e339fa30fe92cd5e7f4da72102`, 2026-12-31 15:24:26 UTC, pull request #22 |
| Parents | `81bfa9b` (the phase base) and `9b7485d` (the accepted commit), so a merge commit with the history kept: 102 commits of the phase and the merge |
| Contents | The tree of `main` is the tree of `9b7485d`: `git diff 9b7485d origin/main` is empty |
| Secret-scan exceptions | Unchanged: none was added in this phase. The history was not rewritten |
| Remote CI | **Did not run,** on the pull request (run 52989981443) and on `main` after the merge (run 52990127663): four jobs ended after 2 to 4 s with the annotation "The job was not started because your account is locked due to a billing issue", and the end-to-end job was skipped. That is EX-1, not a result of the code |

## 2. What was delivered

| Item | Result |
| --- | --- |
| Organisational analysis of a dataset: steps and cases per resource, neighbouring pairs in four classes, handovers with a lower and an upper bound, returns, resources with a common case | Delivered. A handover is counted only where the log fixes both resources |
| SLA rules that a person declares and imports as a document, with a verdict per case | Delivered: met, breached, open, undetermined; not applicable and applicability not recorded are kept apart and outside the figures of the rule |
| Pseudonymised resource views | Delivered as a setting of the deployment, applied by the API, off by default. Pseudonymisation, not anonymisation |
| Stored, immutable results that open onto cases and events | Delivered, with one named exception: the steps of one resource open the cases of that resource |
| Fixtures and hand-written expectations before the engine, and a reference by another author | Delivered: 138 fixture files; the engines match them |
| ADR-0047 to ADR-0050 | **Accepted** at G2 |
| Workload over time, a drawing of a network, returns over chosen activities, business calendars | Not built (owner, design gate): TB-48 to TB-51 |

One new module (`organization`) and `pulse.pseudonyms`, nine tables in one additive migration, sixteen API operations
and one operation of the platform, eight settings, ten pages and two sections of the dataset page, no new
dependency. No count of this phase is a measure of productivity, utilisation or individual performance, and a
recorded return is by itself neither rework nor inefficiency.

## 3. Evidence

| Record | What it holds |
| --- | --- |
| [Design gate](g1-decision.md) and [G2](g2-decision.md) decisions | The owner's decisions, the guardrails, the benchmark exception, the roadmap, the eight conditions of G2 and how they were met |
| [Acceptance report](acceptance-report.md) | Criteria, guardrails, targets against results, the pseudonymised run, departures, what did not run, open risks |
| [Gate table](evidence/gate-table.md) | The four gates, the end-to-end runs and the test of each criterion |
| [Security audit](evidence/security-audit.md), [independent review](evidence/independent-review.md), [triage](evidence/triage.md) | The final review and the end of every finding |
| [Benchmark](../../../benchmarks/phase-07-organization.md) | One million events; no failure of execution; one target missed |
| [Budgets](budgets.md), section 4, and [EX-3](../../exceptions-and-release-blockers.md) | The miss as the owner accepted it, with the target unchanged |

**Final gates before the merge**

| Gate | Commit | Result |
| --- | --- | --- |
| `make check` | `74ea838` | Passed, exit 0: 3,318 API tests, 704 web tests, 21 import contracts kept, mypy clean |
| `make e2e`, recorded names | `74ea838` | Passed: 73 of 73 |
| `make e2e`, pseudonymised names | the code of `74ea838` | **Failed:** 70 passed, 1 failed, 2 did not run; one run, not repeated. The failed test is of Phase 04, at an accessibility check of the executions table (TB-20). The specs of this phase passed |
| Benchmark, the owner's full run | the code of `74ea838` | Exit status 2: 42 of 43 judged values met; the first page of an older list missed 100 ms (212.8 ms), and a second older page measured 202.8 ms (EX-3) |
| `npm run build`, `actionlint` | `74ea838` | Compiled; no finding |
| gitleaks 8.30.1, full history | `9b7485d` | No leaks in 583 commits |

After `74ea838` only documents changed: files under `docs/`, the status paragraph of `README.md` and the overview of
`CLAUDE.md`. Gate D is not reported as passed, by the owner's first condition: its run and checks passed, and the two
results in bold above stay on record as they are. No CI has run (EX-1).

**What the evidence does not show.** Every review of the phase was made by Claude agents, and the independent
reviewer's session held an excerpt of one handoff. The benchmark script was reviewed line by line by no one. The
cause of the benchmark's miss is a reading of the order of its timings and was not confirmed. On a pseudonymised
deployment the suite ran once, two tests of `analytics.spec.ts` have no result, and the widths behind the failed
check were not measured. No manual accessibility evaluation was made (RB-9).

## 4. Exceptions and release blockers after this phase

Nothing was closed or removed. The full text is in the [register](../../exceptions-and-release-blockers.md).

| ID | What | State |
| --- | --- | --- |
| EX-1 | No remote CI since the billing lock | Open; seen again on pull request #22 and on `main` |
| EX-2 | Three performance targets of Phase 06 are missed | Accepted for v1.0 on 2026-12-28; unchanged |
| EX-3 | The first page of two older lists is over 100 ms right after a fresh import (212.8 and 202.8 ms) | **New.** Accepted by the owner on 2026-12-31 with the target unchanged; the cause is investigated in Phase 09 (TB-56) |
| RB-8 | Request rate limits in front of the public demo | Open; its scope now includes the paths of this phase |
| RB-10 | Database error texts in the log can quote row data (the rest of TB-39) | Open; its scope now includes the tables of this phase; Phase 09 |
| RB-11 | The end-to-end suite passes in each mode of resource names | **New** (owner, G2). Open: with pseudonyms 70 passed, 1 failed, 2 did not run |
| RB-1 to RB-7, RB-9 | As before the phase | Unchanged: RB-6 implemented since Phase 01, RB-1 partly addressed, the others open |

TB-22 stays mandatory before a public demo. The lists of this phase do not repeat it: they are bounded in bytes.

## 5. Backlog entries of this phase

The full text is in the [technical backlog](../../technical-backlog.md). No earlier entry was removed.

| ID | What | Severity | Target |
| --- | --- | --- | --- |
| TB-48 | Workload over time and resource-activity profiles are not built | Not a defect | Deferred (owner, design gate) |
| TB-49 | No drawing of a network: the networks are tables | Not a defect | Deferred (owner, design gate) |
| TB-50 | Returns over chosen activities are not built | Not a defect | Deferred (owner, design gate) |
| TB-51 | An SLA rule counts wall-clock time only: no calendar, working hours or pauses | Not a defect | Deferred (owner, design gate) |
| TB-52 | The refusal of the summed-pairs limit does not say which bound refused, and names a number that is no setting | Minor | Reworded in the fix round; the rest stays in the backlog (owner, G2) |
| TB-53 | No gate looks at what a page looks like | Minor | **Phase 08, visual acceptance** (owner, G2) |
| TB-54 | Thin evidence of some page tests; two lists opened by no browser test | Minor | Backlog (QA engineer) |
| TB-55 | `duration` writes a time just under one second as "1000 ms" (older than this phase) | Minor | Backlog (frontend engineer) |
| TB-56 | Two older pages over 200 ms right after a fresh import; cause not confirmed | Minor | **Phase 09** (owner, 2026-12-31) |
| TB-57 | The fixture walk of Phase 06 stops on a stray folder | Minor | Backlog |

Earlier entries that this phase extended: **TB-20** (tables that scroll sideways cannot be reached by keyboard; it
fails an end-to-end test on a pseudonymised deployment; **mandatory within Phase 08**, owner, G2), TB-06 (result
sizes measured), TB-22, TB-23 (cursors of up to 70,000 characters on three case lists), TB-27, TB-28 (tests that
failed once and passed when run again; Phase 09) and TB-31 (narrowings without an index of their own, measured).

## 6. Remaining risks

| Risk | Severity | Where |
| --- | --- | --- |
| On a pseudonymised deployment an older table can need sideways scrolling that the keyboard cannot do | Accessibility defect; release blocker | TB-20, RB-11 |
| Two older pages are slow right after a large import, for a cause that is not confirmed | Material miss, accepted | EX-3, TB-56 |
| Database error texts in the log can quote row data, now also resource names and rule documents | Major | RB-10 |
| A pseudonym hides a name in what the API sends, not in the database, its log or other fields of a log, and it is not anonymity | By design; stated | [Threat model](../../../security/threat-model.md), B13 |
| Nothing caps imports of rules or requests at the same time; two jobs at once were not measured | Minor for one local user | RB-8 |
| Thin margins: 45 MiB under the memory target on one log, 2,337 bytes under the bound on the largest answer | Info | [Acceptance report](acceptance-report.md), section 9 |
| The `api` service has no memory limit in `compose.yaml` | Info | Acceptance report, section 9 |
| Tests that failed once under load or after a wake; the causes are not known | Minor | TB-28 |
| A database migrated by this phase does not work with older code | Info | The migration can be reversed; that removes only the rules and results of this phase |
| No CI since the billing lock, so every gate is local | Release blocker | EX-1, RB-5 |

## 7. Temporary resources

Inventory of 2026-12-31. **Nothing was deleted,** and the owner has deferred the cleanup. The data volume had 14 GiB
free of 460 GiB.

| What | State |
| --- | --- |
| Three task worktrees used by this phase (`p05-t02-fixtures`, `p05-t08-comparison`, `p05-t13-ranking`, reused from Phase 05) | They hold the branches `p07-t6-stage-b`, `p07-fix-api` and `p07-fix-web`, each contained in `main`. Uncommitted and untracked files were not checked: the coordinator's sandbox cannot read these folders, which is also why git lists them as "prunable" from here. They must not be pruned on that word |
| The other task worktrees (`p05-*`, `p05-check-*`, `p041-*`) and `ep001-commit-validation` | As in the [closure report of Phase 06](../phase-06/closure-report.md); `ep001-commit-validation` is kept by the owner |
| Ten local `p07-*` task branches | Nine are contained in `main`. `p07-t6-reconciliation` is not: it holds one commit, `fae3ba2`, whose one file is in `main` unchanged as commit `1dd40ae` under the same subject |
| Delivery branch `phase-07/organizational-sla-intelligence`, local and remote | Contained in `main`; kept, like those of the earlier phases |
| Database `pulse` | 1,072 MB, schema `c9b4e2d7a1f5`, 28 datasets, 1,344,069 events (`make db-report`), with recorded names. **Kept** |
| Databases `pulse_test_60a386332f9b`, `pulse_test_58b10776845e`, `pulse_test_9cf27409dbec` | 8 to 10 MB each, no connection; left by stopped or void gate runs, two of them in this phase |
| `dist/p07/backup/pulse-before-phase07.dump` | 59,652,290 bytes, the state before the migration of this phase. **Kept** |
| `dist/bench/organization/` | 1.2 MB: the original reports of the trial and of the full run, and the ledger. **Kept.** The published files are copies; the SHA-256 of the originals is in the preface of the benchmark report |
| `dist/p07/` without the backup | About 5 MB: dispatch texts, saved run outputs, screenshots, the files of the failed end-to-end run, the pull request texts |
| The benchmark's throwaway databases | None left: 20 names in the ledger of the full run, none in `make db-report` |

## 8. Lessons for the next phase

These are observations. The engineering framework stays frozen.

- Seven larger tasks and four integration gates did what nineteen tasks did in Phase 06, with the complete gate run
  at the gates and not after every task. The cost moved to the whole-suite runs, which need the machine awake: four
  were lost to a sleep or to load.
- A second mode of a deployment needs the whole end-to-end suite early, not once at the end. The pseudonymised run
  was planned for the last sitting and found, there, an old defect that the longer labels bring back.
- A known open row can be made worse by new work without touching its code. Before a phase adds text to an older
  page, read the open rows on that page.
- A benchmark that times older pages finds what the older benchmarks measured once and reported. Record a slow
  single measurement as a row when it is seen.
- The component tests see words and roles, not layout: two layout defects passed them and one complete gate.
- A start line with a secret in it stays inside the coordinator's sandbox. Plan such steps as the owner's from the
  start.
- A missed target or a failed run is reported as it is, with the decision left to the owner; both decisions of this
  phase took the owner one message.

## 9. After this phase

Phase 08 is Product Design & UX (owner, 2026-12-31). It does not start before its design brief is approved; no work
on it has begun. TB-20 is mandatory within it, and TB-53 is part of its visual acceptance. Phase 09 is Security,
Performance & Accessibility and Phase 10 Deployment & Public Release; process simulation stays deferred to v1.1. The
exceptions, the release blockers and every backlog entry above stay as they are.
