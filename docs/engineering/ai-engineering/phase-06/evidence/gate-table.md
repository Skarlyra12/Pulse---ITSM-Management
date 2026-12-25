# Phase 06: gate table

Written by T14, part A, on 2026-12-24. Part B completes it after the owner has migrated the shared stack and the benchmark
has run. Base of T14: `2044ee7` (branch `phase-06/conformance-checking`). T14 adds tests and this file only; it changes no
product code.

## Gates

| Gate | Command | Commit | Result | Evidence line, time |
| --- | --- | --- | --- | --- |
| make check | `make check`, alone | | not run yet | waits for the gate turn |
| Web tests | `make test-web`, alone | `40b6e4e` | passed (exit 0) | `551 passed (551)` in 35 files; 21:13:38, 7.25 s |
| Unit tests, lint, types on their own | `make test-unit`, `make lint`, `make typecheck` | `2044ee7` | not run | in this worktree the sandbox cannot read the virtualenv's interpreter; `make check` covers the same steps |
| Contracts, notices, migrations on throwaway databases | in `make check` | | not run yet | waits for the gate turn |
| Migration rehearsals | `make migration-rehearsal` | | not run by T14 | asks the owner; it belongs to T9 and T10a, see their handoffs |
| End to end | `make e2e` | | not run | part B: the shared database has no tables of this phase |
| Benchmark (AC-16) | the benchmark script, in the owner's terminal | | not run | the owner has not run it |
| Secret scan of the history | run by the coordinator | | one finding, not by T14 | a false positive in the benchmark script's self-test (an invented token), in commit `3160c8b` and in a local Orca checkpoint; an exemption is with the owner |

## Acceptance criteria

API tests are in `apps/api/tests/`, web tests in `apps/web/src/`. "In `make check`" means the result is that of the gate
above, which has not run yet on T14's commit.

| Criterion | Test | Result |
| --- | --- | --- |
| AC-1 The noisy logs give the hand verdicts | `unit/test_conformance_checks.py::test_the_noisy_logs_get_the_hand_verdicts`, `integration/test_conformance.py::test_a_noisy_log_has_the_counts_of_its_hand_verdicts`, `integration/test_conformance_lists.py::test_the_listed_cases_of_a_noisy_log_are_those_of_its_hand_verdicts` | in `make check` |
| AC-2 The clean logs | `unit/test_conformance_checks.py::test_the_clean_logs`, `integration/test_conformance.py::test_a_clean_log_has_no_deviating_case` | in `make check` |
| AC-3 Fixtures agree with engine and reference | `unit/test_conformance_{model,engine,checks,reference}.py`, `integration/test_conformance.py::test_a_fixture_is_stored_and_answered_as_it_was_computed_by_hand` | in `make check` |
| AC-4 One checksum; another written order | `integration/test_conformance.py::test_one_log_in_three_formats_gives_one_checksum`, `integration/test_conformance_lists.py::test_another_order_of_same_instant_events_changes_only_the_records_and_the_checksum`, `integration/test_conformance_reconciliation.py::test_the_noisy_log_by_the_hour_gives_the_same_result_in_either_written_order` (new) | in `make check` |
| AC-5 Every number equals its list | `integration/test_conformance_reconciliation.py` (new, nine logs and one small budget), `integration/test_conformance_lists.py::test_every_number_of_a_result_is_the_length_of_its_list`, `recount` in `test_conformance.py` | in `make check`; the pages: part B |
| AC-6 Budgets | `unit/test_conformance_engine.py::test_a_check_is_completed_at_its_pairs_and_not_one_below`, `unit/test_conformance_checks.py::test_a_limit_gives_neither_a_verdict_nor_an_explanation`, the budget fixtures | in `make check` |
| AC-7 Refusals of a model | `unit/test_conformance_model.py`, `integration/test_conformance_models.py` | in `make check` |
| AC-8 The fifth leased job | `integration/test_job_runner_parity.py`, `test_job_runner_limits.py`, the lease and publication tests of `test_conformance.py` | in `make check` |
| AC-9 Immutable results, deletion | `integration/test_conformance.py::test_a_result_and_its_tables_cannot_be_changed`, `::test_a_result_of_an_older_version_stays_beside_the_new_one`, `::test_results_and_jobs_leave_with_their_dataset_and_then_the_model_can`, `test_conformance_models.py::test_a_model_that_a_result_or_a_live_job_names_is_not_deleted` | in `make check` |
| AC-10 Against the reference, every order | `unit/test_conformance_engine.py::test_verdicts_and_alignments_agree_with_every_order_tried_one_by_one`, `::test_each_invariant_fails_on_a_corrupted_result`, `unit/test_conformance_checks.py::test_random_logs_get_the_answers_of_the_reference` | in `make check` |
| AC-11 The words of the pages | `lib/conformance.test.ts`, `components/conformance/behind.test.tsx`, `pages.test.tsx`, `app/conformance/[id]/page.test.tsx` | component half passed (`40b6e4e`); end-to-end half: part B |
| AC-12 Demo mode | `unit/test_http_guards.py`, `test_demo_mode_refuses_both_writes_and_serves_the_reads`, `test_demo_mode_refuses_the_request_and_serves_what_is_stored`, `test_demo_mode_serves_the_seven_reads` | in `make check` |
| AC-13 Migrations | `integration/test_migrations.py` | in `make check`; rehearsals: not run by T14 |
| AC-14 Datasets | `unit/test_synthetic.py` | in `make check` |
| AC-15 Accessibility and widths | `tests/e2e/specs/conformance.spec.ts`, `conformance-forms.spec.ts` | not run: part B; neither spec has ever run |
| AC-16 Targets measured | the benchmark report | not run: the benchmark has not run, so there is no evidence |

## Suites of the earlier phases

`git diff 43b7359` (main) over the test files that existed before this phase: additions only, except these lines.

- `test_job_runner_parity.py` and `test_job_runner_limits.py`: the fifth pipeline joins the parameters; two sentences of
  the docstrings now say five.
- `test_synthetic.py`: the test of the three formats also runs over the three noisy folders.
- `test_migrations.py`, `test_worker.py`, `test_config.py`, `test_http_guards.py`: added lines only.

No existing assertion was removed or weakened.

## Deliberate breaks

One edit in the tracked file, one suite alone, the file restored with `git checkout`, `git status` clean. None was
committed.

### Web (`make test-web`, on `40b6e4e`), all caught

| Break | Edit | Result, time | Caught by (examples) |
| --- | --- | --- | --- |
| The rate and the range merged | `Fitness.tsx`: the rate is over the cases with a completed activity | `5 failed / 546 passed`, 21:13:54 | `page.test.tsx`, "states the rate over the decided cases and the range as two statements" |
| A shortened line splits an instant | `FormLine.tsx`, `firstInstants`: cut at the limit | `4 failed / 547 passed`, 21:14:07 | `behind.test.tsx`, "ends a shortened line before an instant that does not fit whole" |
| A paged alignment splits an instant | `FormAlignment.tsx`: nothing is held back | `1 failed / 550 passed`, 21:14:17 | `behind.test.tsx`, "holds back an instant of moves that holds a missing step across two pages" |
| A sentence names one step of an instant as a neighbour | `lib/conformance.ts`, `named` | `3 failed / 548 passed`, 21:14:29 | `behind.test.tsx`, "names a neighbour as its whole instant, in name order" |
| The sentence under the deviations of a form dropped | `FormAlignment.tsx` | `7 failed / 544 passed` | `behind.test.tsx`, "says the verdict, the cases, the steps and one alignment of a deviating form" |
| The sentence under the deviations of a case dropped | `CaseDeviations.tsx` | `6 failed / 545 passed`, 21:14:54 | `behind.test.tsx`, "gives the verdict, its sentence, the form and each deviation with its records" |

### Engine, store, job and API

Not run yet: they wait for the gate turn.

## Accessibility

Not run: part B.

## Findings

No product defect found so far.
