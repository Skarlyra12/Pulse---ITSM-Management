# Phase 06: triage of the review findings

Written by the closing task (T17) on 2026-12-25, at head `33490dc`, and completed on 2026-12-28, at head `9251a82`. The
findings are in [reviews.md](reviews.md), the two fix rounds in [t17-closing.md](../tasks/t17-closing.md), and the backlog
rows in the [technical backlog](../../../technical-backlog.md). The benchmark's figures are those of its
[report](../../../../benchmarks/phase-06-conformance.md), the owner's full run of 2026-12-28 at `9251a82`.

Every end below names code or records that exist. A test named here ran in the gate named for its fix. It has not necessarily
run on the final commit (see the [acceptance report](../acceptance-report.md), section 7).

| Fix | Commits | Merge | Gate recorded for it |
| --- | --- | --- | --- |
| F1, the summary line | `83b34a9`, `8bb9b2d`, `021bf4d`, `f788327`, `b17a792` | `d0e6b5e` | `make check` passed on `b17a792` (2,357 API, 556 web), same tree as `d0e6b5e` |
| F2, benchmark imports | `43790d3` | `870978b` | None of its own. F1's gate was its first lint |
| F3, documents | `ca6e45d` | `ddb61d8` | None; documents only |
| F4, limit on deviation rows | `56fe0b4`, `3fcf2fd`, `eac72ef` | `94f7365` | `make check` passed on `58733a6` (2,415 API, 556 web), by the worker |
| F5, tracebacks | `cd564aa`, `466814c` | `24f7778` | None of its own. F4's gate was its first run |
| F6, benchmark at the limit | `343c585`, `34e5fe2`, `8aacf37` | `d50846c`, `33490dc` | `make check` passed on the integrated head `33490dc` with this script (2,415 API, 556 web), run by the coordinator. The run on `d50846c` had failed at `ruff format` on one signature of the script, which `8aacf37` corrected |
| The benchmark script after the first trial | `b34db40` | `9251a82` | None of its own before the final gate. `ruff check`, `ruff format` and the script's self-test passed on the merged head; mypy did not run |

## Security audit (T15), on `f22b6ae`: approve with findings

| # | Finding | Severity | End | Commit and test | Evidence |
| --- | --- | --- | --- | --- | --- |
| S-1 | Deviation rows multiply by cases, which no budget counts | Major | **Fixed** by the owner's decision of 2026-12-25, as a limit of 500,000 rows. The budget that would keep the verdicts is TB-44. TB-38 is closed | `56fe0b4`, `eac72ef`. `test_one_row_above_the_limit_is_refused_before_the_rows_of_that_form`, `test_a_check_with_exactly_the_limit_of_deviation_rows_is_published`, `test_a_check_with_one_deviation_row_above_the_limit_ends_at_its_first_attempt` | reviews.md, the check of the owner's fix round; [ADR-0046](../../../../adr/0046-conformance-results-per-form-with-budgets.md), amendment. The benchmark measured both shapes in the container: at the limit 765.2 and 720.3 MiB against 1.0 GiB, both checks completed; one deviating case past it refused at the first attempt in every run, with 607.5 and 617.2 MiB at most and no row left. The value stands ([budgets](../budgets.md), section 9) |
| S-2 | Logged tracebacks carry credentials and values (older than this phase) | Major | **Fixed in part** by the same decision: no local variables in a traceback, and statement parameters hidden. **Backlog, TB-39** (open, Major): the text of a database error is still logged, and the Alembic engine does not hide parameters | `cd564aa`, `466814c`. `apps/api/tests/unit/test_log_redaction.py` | reviews.md; TB-39 |
| S-3 | An accepted document can probably take much longer to import than measured | Minor | **Fixed in the benchmark:** the two slowest accepted documents are in its import section. The estimate of about 10 s was not confirmed: 1.65 s and 1.88 s on the bare machine, and 2.177 s through the API in the container. That is over the import's target of 2 s: a miss, **accepted by the owner as an exception** on 2026-12-28 (EX-2), with TB-47 in the backlog | `43790d3`. No test; the script is the check | reviews.md, the coordinator's measurements. The benchmark's import section: the slowest accepted document took 2.209, 2.177 and 2.152 s in its three runs, the engine alone 2.09 to 2.17 s ([budgets](../budgets.md), section 9) |
| S-4 | A long activity name that only the model has would break every check against it (inferred) | Minor | **Backlog, TB-40** | `ca6e45d` (the row) | Not reproduced |
| S-5 | No `Host` validation, so DNS rebinding passes the Origin guard (older than this phase) | Minor | **Backlog, TB-41** | `ca6e45d` (the row) | Read from the code |
| S-6 | A case-list cursor can exceed the length the API accepts | Nit | **Backlog, TB-42.** It is the finding of TB-23 met again | `ca6e45d` (the row) | Read from the code |

### The audit's notes, which it did not rate as defects

The last three had no recorded end. Their ends here are **the closing task's judgement**, and the owner may overrule them.

| Note | End | Reason |
| --- | --- | --- |
| Lock order between publication and dataset deletion can deadlock (inferred) | **Backlog, TB-43** | `ca6e45d` |
| `forms`, `assemble`, `violations` and publication preparation do not renew the lease | **Rejected** as a separate defect | The audit says it matters only at the sizes of S-1, and the limit on deviation rows now bounds those. The benchmark measured it over the 22 attempts that it ran as built, those of the two logs at the row limit among them: the longest time between two renewals was 4.3 s, against a lease of 600 s |
| The check and alignment budgets still allow one job to hold a worker slot for many minutes | **Rejected** as a defect | The budgets bound the work by design (ADR-0046). In the benchmark a check of a million events took at most 7.01 s at the median and 7.24 s in its slowest run. Its four scenario logs of a million events used at most 4,086 of the 10,000,000 pairs and 1,200,108 of the 20,000,000 of alignment size that a result may spend, and no run was made at a ceiling. So a check that spends its budgets was not timed |
| Names with bidirectional or control characters can visually mislead | **Rejected** | ADR-0044 requires the exact name. React escapes the text |

The audit's "Partly true" rows of B12 are rows 7 and 8 (S-1) and row 22 (S-5). The threat model was corrected in `ca6e45d` and `f46229a`.

## Review of the whole branch (T16), on `f22b6ae`: approve with findings

| # | Finding | Severity | End | Commit and test | Evidence |
| --- | --- | --- | --- | --- | --- |
| R-1 | Two pages count deviating cases without the mark, and undetermined cases without the reason | Major | **Fixed.** It changes a sentence approved at G1 | `83b34a9`, `8bb9b2d`, `b17a792`. `test_the_line_of_a_result_counts_the_mark_and_the_reasons_as_its_lists_do`, `test_the_line_of_a_result_without_such_cases_counts_zero`, `lib/conformance.test.ts` | reviews.md, check of the fixes: closed. The changed end-to-end assertion, in `tests/e2e/specs/conformance.spec.ts`, ran in `make e2e` on `57ca4c0`: 57 passed ([gate table](gate-table.md)) |
| R-2 | The deviation rows are unbounded in practice, and TB-38 understated by how much | Major | **Fixed**, with S-1 | As S-1 | As S-1 |
| R-3 | The stated reason for "twice the block limit" is false as written | Minor | **Fixed** in ADR-0044, the budgets and the code comment | `bcaf0b9`, `021bf4d`. Wording only; the counterexample was run once by the coordinator | reviews.md: closed |
| R-4 | An accepted family close to both older limits is not measured and not in the benchmark | Minor | **Fixed in the benchmark**, with S-3 | `43790d3`. No test | reviews.md: 0.59 s on the bare machine. The benchmark's import section: 0.70 s through the API in the container for that document (8,193 built states, 163,860 transitions), within the 2 s |
| R-5 | Texts that the amendment left behind | Minor | **Fixed** | `bcaf0b9`, `ca6e45d`. Documents | reviews.md: closed |
| R-6 | ADR-0046 "Made exact" records two departures as if no rule changed | Minor | **Fixed** in the record. The two departures go to the owner | `bcaf0b9`. Record only | reviews.md: closed |
| R-7 | The page of one case can state an order that the log does not record | Minor | **Fixed** by the owner's decision at G2 (2026-12-28), in the wording only: a case with steps that share an instant gets "next to record a and record b". TB-36 is closed. It was first sent to the backlog and named to the owner, because it touches the G1 clarification on unrecorded order | The G2 round. `lib/conformance.test.ts`, "a deviation of one case"; two expectations of `behind.test.tsx` | reviews.md; [G2 decision](../g2-decision.md) |
| R-8 | Alignment lines and form lines sort names differently | Nit | **Fixed** | `8bb9b2d`, `lib/conformance.test.ts` | reviews.md: closed |

**A note of the reviewer's check, not counted as R-1:** two sentences of the result page (`Fitness.tsx`, `LimitsReached.tsx`)
count deviating cases without the mark. **Rejected** by the reviewer: the verdict paragraph on the same page gives both marks,
and each number opens a list whose rows carry them.

## The reviewer's check of the first fix round

All three were corrected by the coordinator in `a8644d6`. They are records, and have no test.

| # | Finding | Severity | End | Commit | Evidence |
| --- | --- | --- | --- | --- | --- |
| N-1 | ADR-0044 credited the audit with a document the coordinator had widened, and gave a range of times the table does not hold | Nit | **Fixed** | `a8644d6` | reviews.md |
| N-2 | ADR-0046 pointed to a section "Storage" that is "Tables", and the sentence there stood uncorrected | Nit | **Fixed** | `a8644d6` | reviews.md |
| N-3 | The budgets still said that nothing had searched for a slower accepted document | Nit | **Fixed** | `a8644d6` | reviews.md |

## The reviewer's check of the owner's fix round at G2 (`70208b0..bbf9e5b`): approve with findings

| # | Finding | Severity | End | Commit and test | Evidence |
| --- | --- | --- | --- | --- | --- |
| G-1 | "Upper estimate" leaves out the invariants, so the sum is not shown to be a bound | Minor | **Fixed** in ADR-0046 and the budgets, after a new measurement: the sum is not a bound | `f46229a`. Records and evidence | [g2-deviation-attempt.txt](g2-deviation-attempt.txt). The benchmark's whole attempts in the container, invariants included: 720.3 MiB at most for the log of many forms at the limit and 765.2 MiB for the log of few forms, both under 1.0 GiB |
| G-2 | A probably worse shape, as many forms as cases, is not measured and not in the benchmark | Minor | Measured (656 MiB, 16 s, bare machine). **Rejected** for the benchmark: its cost is in the forms, which the event limit bounds | `f46229a` | g2-deviation-attempt.txt. Named to the owner |
| G-3 | No test varies the setting and compares the cache key or the configuration | Nit | **Rejected:** the identity functions take the four budgets only, by their signature, and the test at the limit compares checksums | None | reviews.md. Named to the owner |
| G-4 | The route's list for F4 does not hold its two evidence files | Nit | **Fixed** | `f46229a` | t17-closing.md, the F4 row |

## Findings outside these four reports

- The findings of the reviews of the single tasks were settled during the phase. Their leftovers are TB-31 to TB-37 and TB-23.
  The reports are not filed in the repository (see [orchestration.md](orchestration.md)).
- QA part A found no product defect. One web test failed once ([gate table](gate-table.md), "Findings"):
  `components/variants/Comparison.test.tsx`, "reports rows that did not load as a failure, never as an empty list", in one
  run of 551 tests. It passed in the other runs. Its end: recorded as part (c) of the TB-28 row of the
  [backlog](../../../technical-backlog.md), open; the cause was not looked for.

## QA part B and the benchmark

QA part B was merged as `69823d3` and changed no product code. Its `make e2e` passed on `57ca4c0` (57 passed in 59.0 s).
The benchmark was run by the owner on 2026-12-28: a first trial at `04906f5`, then a second trial and the full run at
`9251a82`.

| Finding | Severity | End | Commit and test | Evidence |
| --- | --- | --- | --- | --- |
| Deleting a model while a check against it is being published answers 503 `provenance-timeout` after 5 s, not the documented 409 | Minor | **Backlog, TB-45** | `04906f5` (the row). Reproduced by QA part B with a check of 100,000 events; no test | gate table, "Findings"; TB-45 |
| Names break inside a word at 390 and 320 pixels in three tables | Minor, cosmetic | **Backlog, TB-46** | `04906f5` (the row). No test | gate table, "Findings"; seen on screenshots |
| Defects of the end-to-end specs, not of the product. The deletion test took the name as part of a model's identity: the first run of part B, on `040ba5b`, ended with 50 passed, 1 failed and 2 not run. A later run failed on a typo in a new test of part B | Not rated | **Fixed** in the specs | Part B's commits `14e89b0` and `57ca4c0`. `make e2e` on `57ca4c0` | The gate table holds the passing run only |
| The first trial of the benchmark failed in every log section: a helper statement of the script used `generate_series` without a column name, which PostgreSQL refuses. A defect of the script, not of the product | Not rated | **Fixed** in the script | `b34db40`, merge `9251a82`. No test; the second trial ran every section with no failure of execution | The preface of the benchmark report |
| Another request during an import: 207.7 ms at most against 100 ms | Material (plan, section 9) | **Accepted by the owner as an exception** on 2026-12-28 (EX-2), as a known limitation of v1.0. **Backlog, TB-47.** RB-8 stays open | None; nothing was changed | The benchmark report; [budgets](../budgets.md), section 9; [exceptions](../../../exceptions-and-release-blockers.md) |
| Import of the slowest accepted document: 2.177 s against 2 s | Recorded | **Accepted by the owner as an exception** (EX-2). The budgets' rule to lower the states limit is waived | None; nothing was changed | As above |
| Stored result of the ITSM log of a million events: 65.3 MB against 60 MB | Recorded | **Accepted by the owner as an exception** (EX-2), without a change of the tables. No backlog row | None; nothing was changed | As above |

An accepted exception is not one of the three ends that the task's rule names (fixed, backlog, rejected). The three are the
owner's decision of 2026-12-28. The targets are unchanged, and the three stay misses. `make e2e` and the benchmark found no
other defect of the product.
