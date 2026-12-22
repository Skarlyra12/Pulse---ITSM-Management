# Phase 05: reviews and their triage

Recorded by the coordinator from the reviewers' reports, for the [acceptance report](../acceptance-report.md). Every reviewer
was a read-only Claude subagent that started from the task spec, the decision records and the diff, not from the
implementer's conversation. None could run a test, a type check or the stack. Codex is deferred, so no review came from another
vendor's model.

## 1. Reviews of the tasks

Every task that changed product code had one, and so did the second benchmark. Checks of the three engines against the independent
reference are in [orchestration.md](orchestration.md).

| Task | Verdict | What it found, and what happened |
| --- | --- | --- |
| T5 shared fixes | Approve with findings | F2, F3, F4 fixed in `be23573`; F1 and F5 accepted |
| T4 grouping engine | Approve with findings | R1 and R2 (order-dependence needs an instant that shows it) fixed in `1170502`; R3 given to T7, R4 and R5 to T6 |
| T8 comparison engine | Approve with findings | F1 to F3 fixed before the first gate run |
| T9 cluster engine | Approve with findings | F1 documented in `fbc3d81`; F2 to F4 accepted |
| T6 grouping service | **Request changes** | **Blocker B1:** the case list called the service with wrong arguments, so every call would have been a 500. Found before any test ran; fixed in `13f613a` with m3 |
| T10 comparison service | Approve with findings | F2 (a lone surrogate in a cursor gave a 500) and F3 (two reads outside the timeout) fixed, F2 after it was reproduced |
| T11 cluster service | Approve with findings | F1 to F5 (upper bounds for both budgets, timeout tests) handled in the task |
| T13 ranking pages | **Request changes** | **Major R1:** nothing was announced after filtering. R1 to R11 fixed in one round |
| T14 comparison pages | Approve with findings, then one major in the recheck | Nine points sent. The closing sentence for an empty side, which the coordinator had asked for, denied what the "undetermined" sentence said; fixed in `89cbdfd` |
| T15 similar variants page | Approve with findings | Seven of nine points fixed; two accepted (one label for the whole grouping; numbers without a list in the API) |
| T12 benchmark report | Approve with findings | Every number in the tables equals the raw data. Four statements were too strong; corrected in `74c4975` |

## 2. Security audit (T18)

Security auditor, Sonnet, on `f921aee`. **Approve with findings: no blocker and no major.** It did not check the conformance to
the decision records or the gate table.

| ID | Finding | Triage |
| --- | --- | --- |
| S-1 | The repeated activities of a variant are answered whole, without pages | **Backlog**, TB-22 |
| S-2 | The web app loads every activity of a grouping for its filters | **Backlog**, TB-22 |
| S-3 | Pages are bounded in rows, not in bytes | **Backlog**, TB-22, with the release blocker RB-8 |
| S-4 | A long case ID of non-ASCII characters makes a cursor longer than the 8,192 characters a list accepts. The same in the lists of three older modules | **Backlog**, TB-23 |
| S-5 | The limit of 50 names in a filter had no test of its own | **Fixed**: `1b51a5f` |
| S-6 | The threat model said that every job renews its lease; a comparison does not | **Fixed**: `e679a4f` |
| Two rows of B11 | Partly true: the size of an answer, and where a lone surrogate is refused | **Fixed**: `e679a4f` |
| A suspected 500 | An unknown body member named with a lone surrogate | **Refuted** by a test: it answers 422 (`1b51a5f`) |

## 3. Final independent review (T19)

Independent reviewer, **Opus at high effort**, on `f921aee`. **First verdict: request changes**, for two majors. Its examples worked by
hand all matched the code. It judged D1 and G1-8 "partly met" only because of these two.

| ID | Severity | Finding | Triage |
| --- | --- | --- | --- |
| R-1 | **Major** | The largest possible error of a row was wrong. ADR-0041, the page and the reference's test said "the order-dependent cases of that side". A *borderline* case, which the filter may or may not select because of unrecorded order, can add to a row as well | **Fixed.** The bound is the order-dependent *and* the borderline cases. ADR and threat model `e679a4f`, page `8408d9d`, and a check against every true order `1b51a5f` |
| R-2 | **Major** | "No variant is new" was said flatly although such a case may have run in a way the other side does not have | **Fixed**, `8408d9d`: decided for each side; otherwise the page says "can be called new" |
| R-3 | Nit | A share just under the whole read "100%" | **Fixed**, `8408d9d`: ">99.9%" |
| N-1 | Note | ADR-0042's method and cost changed after G1 (`7c4cbb3`); tell the owner | In the acceptance report, section 6 |
| N-2 | Note | The ceilings of two settings were in no document | **Fixed**, `e679a4f` |
| N-3 | Note | The final gates have to run on the final commit | Section 7 of the acceptance report and the G2 report |

**What R-1 and R-2 did not touch.** No engine, SQL, migration, contract or stored result changed. The classes and counts were right. What
was wrong was what the text claimed about them. **Why nobody saw it earlier:** the specification, the check at G1 and the
reference's test all asked whether two *written* orders can differ by more. They cannot, because writing the same events in another
order never changes a filter's outcome. None asked about the *true* order.

### Recheck

The same reviewer, on `c44519d`: **approve with findings.** R-1, R-2 and R-3 are fixed.

- It tried to break the new bound by hand and could not. One example reaches it exactly (1 order-dependent + 1 borderline = 2).
- It found no combination in which a flat sentence still claims too much, with empty sides and the step limit included.
- The new check would have caught the old bound twice. Its limit: it checks the reference; the engine is tied to it by the
  comparison of both.

| ID | Severity | Finding | Triage |
| --- | --- | --- | --- |
| R-4 | Minor | The new paragraph of ADR-0041 on "none" left out half of the condition (undetermined, not checked, unsure). The page was right | **Fixed** with this file |
| R-5 | Minor | The threat model linked to TB-22 before that row existed | **Fixed** with this file |
| R-6 | Nit | The old bound survived in the evidence README, a comment and the G0 brief | **Fixed** with this file: short pointers to the corrected record |
| R-7 | Nit | 9,999 of 10,000 against 0 reads ">99.9%" beside "+100 pp" | **Rejected**: the exact counts are in the same row, and the difference is rounded like every other |

The text fixes R-4 to R-6 were not reviewed again.

## 4. What QA found

T17 found no defect in the product. It closed a gap in the evidence: AC-11 had a test only for a log with nothing left out. Eleven
deliberate breaks were all caught ([gate table](gate-table.md)).

## 5. Limits of these reviews

- All were made by Claude, as the implementation was.
- They read code; they did not run it. Runs are in the gate table.
- Severities are the reviewers' own.
