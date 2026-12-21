# Phase 04.1: Hardening, closure report (G3)

**Phase 04.1 is accepted** (owner, G3, 2026-12-21). It is merged into `main` as pull request #13.
This is the entry point to its evidence; the details are in the linked records.

## 1. The merge

| Check | Result |
| --- | --- |
| Merge commit | `4b3b55c59b38c1089508ca9fe178164caa1d216a`, 2026-12-21 18:01:43 UTC |
| Parents | `f31b7d3` (the phase base) and `a3dc753` (the validated commit), so a merge commit with the history kept |
| Contents | The tree of `main` is the tree of `a3dc753` (`a31878c`): what was validated is what was merged |
| Secret-scan exceptions | Commit `f1ee165`, which the six fingerprints name, is in the history of `main` |

## 2. What was delivered

| Item | Result |
| --- | --- |
| TB-02 completeness at a case's last instant | Corrected, algorithm version 1.1.0 ([ADR-0038](../../../adr/0038-completeness-tie-at-last-instant-follows-lifecycle-pairing.md)) |
| TB-03 unknown-activity error | Corrected: a count, never the submitted names |
| TB-05 drill-down timeout | Corrected on the cases, executions and rework lists |
| TB-07 crafted cursors | Corrected on the analytics and discovery lists |
| TB-08 source of a waiting time | **Partial, accepted by the owner:** when the earlier step completed, not which activity it was (TB-21) |
| TB-10 failed loads | Corrected, and results show their engine version |

There is no migration, API contract, dependency, CI or permission change.

## 3. Evidence

| Record | What it holds |
| --- | --- |
| [Decisions](g1-decision.md) | The owner's decisions at G1, GX-1, G2 and G3, and the one-time exception for the Orca gate |
| [Acceptance report](acceptance-report.md) | Exit criteria, commits, findings and their triage, gates by commit |
| [Reviews](evidence/reviews.md) | The security audit and both independent reviews, with every finding |
| [Gate table](evidence/gate-table.md) | Regression failures before each fix, the added tests, the mutants |
| [Orchestration](evidence/orchestration.md) | Agents, routes, gates run by the coordinator, interruptions, lessons |
| [Mutation script](evidence/mutation_check.py) | 17 deliberate breaks, each with the test that catches it |
| [1.0.0 recording](../../../../apps/api/tests/fixtures/analytics-1.0.0/README.md) | Results and 245 responses of the real 1.0.0 code |

**Final gates before the merge**

| Gate | Commit | Result |
| --- | --- | --- |
| `make check` | `a3dc753` | Passed: 438 API tests, 159 web tests, 11 import contracts |
| gitleaks 8.30.1, full history | `a3dc753` | No findings; the scanner reported 158 commits scanned, over every branch |
| `npm run build` | `beafa96` | Passed |
| `make e2e` | `beafa96` | 33 of 33, no accessibility violations |

Only documents and `.gitleaksignore` differ between the two commits. The gates of the closure
documents themselves are in their pull request.

**Not measured:** the analytics [benchmark](../../../benchmarks/phase-04-analytics.md) was not rerun.
Its times and memory are those of algorithm 1.0.0. The new rule adds grouped counts over the
execution rows; its cost at 1,000,000 events is unknown (TB-04).

## 4. Remaining risks

| Risk | Severity | Where |
| --- | --- | --- |
| Pairing, processing and waiting times, transitions and the displayed first and last event follow the source order of same-instant events. A case can be `undetermined` beside a paired execution | Minor | TB-17 |
| A crafted cursor on the event or rejection list can end in a 500. Read from the code, not reproduced | Low | TB-18 |
| A validation error repeats the name of an unknown field | Low | TB-19 |
| Tables that scroll sideways are not reachable by keyboard on narrow screens, at high zoom or with long identifiers | Minor | TB-20 |
| The API never sends the earlier step's activity or resource, and its description reads as if an empty value meant "the same activity" | Minor | TB-21 |
| Memory and time at the event limit are not measured on 1.1.0, nor on lifecycle-dense logs | Minor | TB-04 |
| CI was blocked by the account billing lock when last checked, on 2026-12-18 (EX-1), so every gate here is local. Its state after the merge was not checked | Release blocker | [Exceptions](../../exceptions-and-release-blockers.md) |
| No rate limits, now also on the analytics lists | Release blocker | RB-8 |
| Demo write protection is implemented and has to be verified again at the public release | Release check | RB-6 |
| Case status can differ between the two resource policies for the same events. This is intended, and each result states its policy | Info | ADR-0038 (E5) |
| The six secret-scan exceptions name commit `f1ee165`. Rewriting that commit, or moving a line of the recording, brings the findings back | Info | `.gitleaksignore` |
| Every review of the phase was by Claude agents; Codex is deferred | Info | [Acceptance report](acceptance-report.md), section 10 |

Every other item of the [technical backlog](../../technical-backlog.md) stays open. ADR-0029 also
mentions the correction as pending (its review 04 notes); it was left as written, and ADR-0028
and ADR-0038 hold the current state.

## 5. Compatibility limits

- Results computed by 1.0.0 stay as they were. **Comparing a 1.0.0 result with a 1.1.0 result
  can show different case statuses and throughput for the same log.** The results list shows the
  engine version.
- The compatibility test uses real 1.0.0 results on synthetic data (10 cases, two resource
  policies). It compares parsed JSON. It does not cover an in-place upgrade of a real 1.0.0
  database, how the web pages show such a result, policies with start activities, or larger
  data.
- A 1.0.0 job still running at the upgrade fails with `algorithm_version_mismatch` and has to be
  requested again.
- The unknown-activity error no longer has `unknown_activities`; it has `unknown_activity_count`.
- The recorded fixture is tied to today's schema. When a migration adds a column, list it in
  the test as a legitimate difference; never edit the recording.

## 6. Temporary resources

Inventory of 2026-12-21, read-only. **Nothing was deleted.**

### Databases (PostgreSQL of the `pulse` stack)

No temporary database has an open connection. Each API test session creates one and drops it at
the end; these are from sessions that were stopped.

| Database | Created (UTC) | Content |
| --- | --- | --- |
| `pulse_test_fd5d2902c050` | 2026-12-18 15:33 | Synthetic `itsm`: 1 dataset, 571 events, 1 result |
| `pulse_test_b579ad5dd761` | 2026-12-20 08:24 | No tables |
| `pulse_test_8f973052cc73` | 2026-12-20 08:42 | Schema only, no data |
| `pulse_test_10f334b47138` | 2026-12-20 10:06 | Synthetic `four-incidents`: 1 dataset, 15 events |
| `pulse_test_01a50a4d8f2a` | 2026-12-20 12:27 | No tables |
| `pulse_test_0893caa1968a` | 2026-12-20 12:55 | No tables |
| `pulse_test_28bd8ddb0cd1` | 2026-12-21 15:16 | Synthetic `itsm`: 1 dataset, 571 events, 1 result |

All seven are verified as leftovers of test sessions and hold synthetic data only (about 60 MB
together). They can be dropped when the owner agrees.

**The development database `pulse`** (800 MB, 28 datasets) is not temporary. It holds, among
others, four datasets named `e2e-xes-*` from this phase's end-to-end runs, 3,248 synthetic
events in total: the XES import test does not delete what it imports (TB-16).

### Worktrees and branches

| Worktrees | State |
| --- | --- |
| 15 of this phase: `p041-t1-adr`, `-t1b-adr`, `-t2-engine`, `-t2b-engine`, `-t3-error`, `-t4-web`, `-t4b-fix`, `-t5-bounds`, `-t6-threats`, `-t6b-threat`, `-t7-qa`, `-t7b-compat`, `-t7c-tests`, `-t10-report`, `-t10b-docs` | Every branch is fully contained in `main`. **Uncommitted files were not checked:** the coordinator's sandbox cannot read these folders |
| `ep001-commit-validation` | Its branch has one commit that is not in `main`, and an uncommitted change. Kept by the owner's decision |
| The main checkout | On `phase-04/performance-analytics`, contained in `main`. Its local `main` still points at PR #8 (`8709b0d`) |

- `git worktree list` shows the phase worktrees as "prunable" **from the sandbox only**, because
  it cannot see their folders. Do not run `git worktree prune` from there.
- To check a worktree before removing it: `git -C <folder> status --short --ignored`.
- Eleven older experiment branches (`ep001`, `ep01`, `ep03`, `ep05`), `ep001-commit-validation`
  among them, have commits that are not in `main`. Only that one has a worktree.
- `dist/` in the coordinator's worktree (git-ignored, about 230 MB) holds working papers, logs
  and the verified gitleaks binary.

## 7. Lessons for later phases

These are observations. Any change to the framework is a separate decision.

- Run the end-to-end suite when a user-interface change merges, not at the end of the phase.
- Test a displayed field against the real API response, not against a hand-made one.
- A test that searches a whole response for a short value can match a random ID.
- Run one API test session at a time: they share a Redis database.
- The owner cannot resolve an Orca gate of a run that belongs to the coordinator's chat.
- Scan new fixtures for secrets before they are merged: a scanner keeps reporting them from the
  history.

## 8. After this phase

Phase 05 has not started. Its scope is in the [roadmap](../../../roadmap.md), and it begins with a
brief that the owner approves (G0).
