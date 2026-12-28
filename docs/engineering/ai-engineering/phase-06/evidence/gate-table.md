# Phase 06: gate table

Written by T14: part A on 2026-12-24 and 25, part B on 2026-12-25, after the owner migrated the shared stack (schema
`a3d8f1c6b2e9`). Base of T14: `2044ee7` (branch `phase-06/conformance-checking`). T14 adds tests and this file only; it
changes no product code. The integrated head of part B is `040ba5b`; the end-to-end runs are on T14's `57ca4c0`, which
adds only the two e2e specs and this file to it. Rows say who ran them where it was not T14.

## Gates

| Gate | Command | Commit | Result | Evidence line, time |
| --- | --- | --- | --- | --- |
| Complete gate on the integrated head (run by the coordinator, 12-25) | `make check` | `33490dc`; `040ba5b` adds one line of `compose.yaml` and documents | passed (exit 0) | `2415` API tests passed in `1229.23 s`; web `556` in 35 files; 17 import contracts kept; mypy clean on 169 and 14 files; contracts and notices without a difference |
| make check of part A, before the breaks | `make check`, alone | `2840663` | passed (exit 0) | `Contracts: 17 kept, 0 broken`; mypy clean; web `551 passed (551)`; API `2315 passed in 1198.99s`; contracts without difference; notices passed; started 22:08:47. Two earlier runs failed on T14's own new test file (`a02380b`: lint; `e546689`: mypy), both fixed |
| Closing make check of part A | `make check`, alone, on the unmodified tree | `396ecaf` (with the phase branch merged, rule 11 amendment included) | passed (exit 0) | `Contracts: 17 kept, 0 broken`; mypy clean (168 and 14 files); web `552 passed (552)`; API `2355 passed in 1207.92s`; ended by 06:16:47 on 12-25 |
| Web tests | `make test-web`, alone | `40b6e4e` | passed (exit 0) | `551 passed (551)` in 35 files; 21:13:38, 7.25 s |
| Unit tests, lint, types on their own | `make test-unit`, `make lint`, `make typecheck` | `2044ee7` | not run | in this worktree the sandbox cannot read the virtualenv's interpreter; `make check` covers the same steps |
| Contracts, notices, migrations on throwaway databases | in `make check` | `2840663` | passed | as the row above |
| Migration rehearsals | `make migration-rehearsal` | | not run by T14 | asks the owner; it belongs to T9 and T10a, see their handoffs |
| End to end | `make e2e`, alone | `57ca4c0` | passed (exit 0) | `57 passed (59.0s)`; 12:55:45 to 12:56:45 on 12-25. The earlier runs of part B failed on defects of the specifications, corrected before this run ([triage](triage.md)) |
| Migrations applied to the shared database (the owner, 12-25) | `make up` after a backup; read with `make db-report` | | applied | schema `a3d8f1c6b2e9`; 28 datasets and 1,344,069 events before and after (coordinator), and the same after T14's last run |
| Benchmark (AC-16) (line of the coordinator) | the benchmark script, in the owner's terminal | `9251a82` | ran: exit status 2 (MATERIAL), no failure of execution | added by the coordinator on 2026-12-28. Three targets missed, one of them material; the owner accepted the three as exceptions the same day, with the targets unchanged ([report](../../../../benchmarks/phase-06-conformance.md); [budgets](../budgets.md), section 9). Two trials before it: the first, at `04906f5`, failed on a defect of the script |
| Secret scan of the history (run by the coordinator, 12-25) | gitleaks 8.30.1, whole history | `040ba5b` | no leaks found | 482 commits scanned |

## Acceptance criteria

API tests are in `apps/api/tests/`, web tests in `apps/web/src/`. "In `make check`" means the result is that of the gate
above: passed on `2840663`, on `396ecaf` and, run by the coordinator, on `33490dc`. "In `make e2e`" means the run on
`57ca4c0`.

| Criterion | Test | Result |
| --- | --- | --- |
| AC-1 The noisy logs give the hand verdicts | `unit/test_conformance_checks.py::test_the_noisy_logs_get_the_hand_verdicts`, `integration/test_conformance.py::test_a_noisy_log_has_the_counts_of_its_hand_verdicts`, `integration/test_conformance_lists.py::test_the_listed_cases_of_a_noisy_log_are_those_of_its_hand_verdicts` | in `make check` |
| AC-2 The clean logs | `unit/test_conformance_checks.py::test_the_clean_logs`, `integration/test_conformance.py::test_a_clean_log_has_no_deviating_case` | in `make check` |
| AC-3 Fixtures agree with engine and reference | `unit/test_conformance_{model,engine,checks,reference}.py`, `integration/test_conformance.py::test_a_fixture_is_stored_and_answered_as_it_was_computed_by_hand` | in `make check` |
| AC-4 One checksum; another written order | `integration/test_conformance.py::test_one_log_in_three_formats_gives_one_checksum`, `integration/test_conformance_lists.py::test_another_order_of_same_instant_events_changes_only_the_records_and_the_checksum`, `integration/test_conformance_reconciliation.py::test_the_noisy_log_by_the_hour_gives_the_same_result_in_either_written_order` (new) | in `make check` |
| AC-5 Every number equals its list | `integration/test_conformance_reconciliation.py` (new, nine logs and one small budget), `integration/test_conformance_lists.py::test_every_number_of_a_result_is_the_length_of_its_list`, `recount` in `test_conformance.py` | in `make check`; on the pages, in `make e2e` (`conformance-forms.spec.ts`, "every number on the pages of a result is the length of its list" and the three tests after it) |
| AC-6 Budgets | `unit/test_conformance_engine.py::test_a_check_is_completed_at_its_pairs_and_not_one_below`, `unit/test_conformance_checks.py::test_a_limit_gives_neither_a_verdict_nor_an_explanation`, the budget fixtures | in `make check` |
| AC-7 Refusals of a model | `unit/test_conformance_model.py`, `integration/test_conformance_models.py` | in `make check` |
| AC-8 The fifth leased job | `integration/test_job_runner_parity.py`, `test_job_runner_limits.py`, the lease and publication tests of `test_conformance.py` | in `make check` |
| AC-9 Immutable results, deletion | `integration/test_conformance.py::test_a_result_and_its_tables_cannot_be_changed`, `::test_a_result_of_an_older_version_stays_beside_the_new_one`, `::test_results_and_jobs_leave_with_their_dataset_and_then_the_model_can`, `test_conformance_models.py::test_a_model_that_a_result_or_a_live_job_names_is_not_deleted` | in `make check` |
| AC-10 Against the reference, every order | `unit/test_conformance_engine.py::test_verdicts_and_alignments_agree_with_every_order_tried_one_by_one`, `::test_each_invariant_fails_on_a_corrupted_result`, `unit/test_conformance_checks.py::test_random_logs_get_the_answers_of_the_reference` | in `make check` |
| AC-11 The words of the pages | `lib/conformance.test.ts`, `components/conformance/behind.test.tsx`, `pages.test.tsx`, `app/conformance/[id]/page.test.tsx` | passed: components in `make check`; end to end in `make e2e` (verdicts, range, explanation and mark sentences, the empty population, no "fits", "valid", "correct" or "violation" on result, form and case pages) |
| AC-12 Demo mode | `unit/test_http_guards.py`, `test_demo_mode_refuses_both_writes_and_serves_the_reads`, `test_demo_mode_refuses_the_request_and_serves_what_is_stored`, `test_demo_mode_serves_the_seven_reads` | in `make check` |
| AC-13 Migrations | `integration/test_migrations.py` | in `make check`; rehearsals: not run by T14 |
| AC-14 Datasets | `unit/test_synthetic.py` | in `make check` |
| AC-15 Accessibility and widths | `tests/e2e/specs/conformance.spec.ts`, `conformance-forms.spec.ts` | passed in `make e2e`: axe (WCAG 2.2 A and AA) with no violation and no sideways scroll at 1440, 390 and 320 on the states listed under "Accessibility", which also says what was not reached |
| AC-16 Targets measured | the benchmark report | measured on 2026-12-28 (line of the coordinator): every target has its figure; three are missed and accepted by the owner as exceptions, not met ([budgets](../budgets.md), section 9) |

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

One `make test` for each break, on `2840663`. The time is the start of the run. Each run ended with exit 2 and the line
below; "c." is `test_conformance.py`, "l." `test_conformance_lists.py`, "e." `unit/test_conformance_engine.py`, "k."
`unit/test_conformance_checks.py`, "m." `test_conformance_models.py`.

| Break | Edit | Result line, start | Caught by (examples) |
| --- | --- | --- | --- |
| "Every order" read as "some order" | `verdicts.py`: `if all(ends)` becomes `if any(ends)` | `79 failed, 2236 passed`, 22:29:24 | k. `test_a_wrong_reading_would_be_found[every order read as some order]`, c. `test_a_noisy_log_has_the_counts_of_its_hand_verdicts[itsm-noisy]` |
| The mark lost | `verdicts.py`: `may_be_incomplete=False` | `72 failed, 2243 passed`, 22:49:03 | k. `test_the_noisy_logs_get_the_hand_verdicts[itsm]`, l. `test_the_listed_cases_of_a_noisy_log_are_those_of_its_hand_verdicts[itsm-noisy]` |
| The order of kinds in the canonical alignment: missing before extra | `alignment.py`, `_onward`: the two loops swapped | `72 failed, 2243 passed`, 23:08:20 | k. `test_a_wrong_reading_would_be_found[missing before extra]` |
| Boundary of the pairs of a check | `verdicts.py`, `_Pairs.count`: `<=` becomes `<` | `32 failed, 2283 passed`, 23:27:54 | e. `test_a_check_is_completed_at_its_pairs_and_not_one_below` |
| Boundary of the scope of a limit | `result.py`: `check_per_form <= left` becomes `<` | `24 failed, 2291 passed`, 23:47:24 | c. `test_what_the_budgets_used_is_what_the_stored_forms_took`, reconciliation `test_every_number_holds_at_a_budget_that_leaves_forms_and_cases_out` |
| Boundary of the alignment budget of a form | `result.py`: `size > alignment_per_form` becomes `>=` | `35 failed, 2280 passed`, 00:06:18 (12-25) | k. `test_a_budget_one_pair_or_one_point_off_is_found`, c. fixture `deviating-unlisted` |
| Boundary of the alignment budget of a result | `result.py`: `size > left` becomes `>=` | `18 failed, 2297 passed`, 00:26:34 | k. `test_a_budget_one_pair_or_one_point_off_is_found`, c. fixture `budget-two-orders` |
| The stop at the result budget | `result.py`: `stopped = False` | `28 failed, 2287 passed`, 00:45:50 | e. `test_each_invariant_fails_on_a_corrupted_result[result early]`, c. fixture `budget-parallel` |
| Population of alignment fitness | `result.py`: conforming forms left out | `300 failed, 1995 passed, 20 errors`, 01:05:04 | e. `test_a_log_fixture_gives_every_expected_value`, reconciliation; the product's own invariant also refuses the result |
| Population of case fitness | `schemas.py`: undetermined cases counted as decided | `20 failed, 2295 passed`, 01:21:50 | c. fixtures and recorded answers, l. `test_every_number_of_a_result_is_the_length_of_its_list[noisy]` |
| A refusal rule | `model.py`: an optional block has no empty run | `18 failed, 2297 passed`, 01:41:07 | `unit/test_conformance_model.py::test_a_refused_fixture_is_refused_with_its_answer[refused-empty-repetition]` |
| An undetermined case counted as conforming in a total | `schemas.py`, the summary of a result | `17 failed, 2298 passed`, 02:01:24 | c. `test_a_fixture_is_stored_and_answered_as_it_was_computed_by_hand` |
| The mark taken from one order | `verdicts.py`: the mark of the sorted order alone (the engine reads forms, so it has no written order to take) | `19 failed, 2296 passed`, 02:20:48 | k. `test_the_noisy_logs_get_the_hand_verdicts[itsm]`, e. `test_the_checksums_are_pinned` |
| A limit that gives a verdict | `verdicts.py`: at the limit, the verdict of one order | `59 failed, 2256 passed`, 02:40:44 | k. `test_a_limit_gives_neither_a_verdict_nor_an_explanation`, l. `test_a_form_without_an_alignment_says_why[limit]` |
| A refusal that repeats a submitted value | `model.py`: the unknown kind of a block in the position | `10 failed, 2305 passed`, 02:59:36 | `unit/test_conformance_model.py::test_no_answer_holds_a_submitted_value`, m. `test_no_refusal_and_no_log_line_holds_a_submitted_value` |
| A cursor accepted with another parameter | `api.py`: `in_log` left out of the scope of the activities | `2 failed, 2313 passed`, 03:19:50 | l. `test_a_cursor_holds_only_for_the_value_of_every_parameter_it_was_issued_with` |
| A result deleted during a read answers 200 | `service.py`, `_reading`: the last look-up left out | `9 failed, 2306 passed`, 03:40:20 | l. `test_a_result_deleted_between_the_statements_of_a_read_is_not_found`, all nine lists |
| Extra and missing exchanged | `result.py`, `KIND_NAMES` swapped (on `a092202`, which adds only this table to `2840663`) | `175 failed, 2140 passed`, 05:18:10 (12-25) | c. `test_a_fixture_is_stored_and_answered_as_it_was_computed_by_hand`, `test_a_noisy_log_has_the_counts_of_its_hand_verdicts` |
| The collation of the canonical order | `alignment.py`, `_Points`: names compared in lower case (on `a092202`) | `2 failed, 2313 passed`, 05:36:16 | only k. `test_random_logs_get_the_answers_of_the_reference` and `test_a_limit_gives_neither_a_verdict_nor_an_explanation`, on their comparison with the reference; no fixture catches it |

All 19 breaks of the engine, store, job and API, and all 6 of the web, were caught. None was dropped, and no test had to
be added for one.

## Accessibility

### In `make e2e`: axe and no sideways scroll at 1440, 390 and 320, all passed

- Dataset section: empty, with a result, demo refusal, over the event limit.
- Models: list, list that did not load, refused document, demo refusal; one model, in use, results that did not load,
  delete confirmation.
- Job: progress page when the check had not ended yet, running, failed (the last two answered in the browser).
- Result: verdicts, with what is not assessed, with a limit reached, with empty populations, deleted.
- Forms: all, deviating, none, unreadable, not loaded; one form, several orders, not explained, not loaded, deleted.
- Activities: all, none, unreadable, not loaded. Cases: of a form, of an activity, unreadable, not loaded.
- One case: deviating, may be incomplete, not assessed, not listed, unknown, unreadable, not loaded; its events.

Keyboard alone: import, refusal, choice of a model, check, the way to the model, the deletion and its confirmation, and
from the result to forms, a form, its cases, one case, its events, the activities and the cases behind one.

### Observed on screenshots of a `make e2e` run

T14 looked at these, not at every image: result 1440 and 320 (with a limit), forms 320, activities 390 and 320, one form
390, one case 320, one model 390, models 320, cases 320, dataset 390 and 320. Nothing was cut off without a way to it
and no page scrolled sideways. Names break inside words in three tables (finding 2).

### Not reached

A job waiting for a worker or failed as the server first renders it; a result of an earlier version; a check that hit a
limit of pairs (the on-page limit is the limit of an explanation; the other is in the API and component tests); a second
page of any list; a line of more than 200 steps; "The model of this check no longer exists"; the loading state. The demo
refusal and lists that did not load are answered in the browser.

## The pages against the table of numbers

`conformance-forms.spec.ts` compares, for the noisy ITSM result (100 cases, 34 forms): every number of the verdict and
fitness sentences and of the links above the forms table, and each form's cases, with the rows of its list; each
deviating form's figure with its deviations and its "At least" sentence; each deviating case's figure with its
deviations; deviations and cases per activity and kind with the sums over the case pages; the line of the stored result
on the dataset and model pages; blocks and activities with the outline, and the results of the model with their list;
the list of models with the model page. For `steps-and-lifecycle`: cases without a step, events that are not steps and
their cases, and the sum of those events over the case pages. For a generated log with one instant of 17 activities the
model does not name: the forms and cases a budget left out. The states and the shortest run of a model and the pairs of a
check have no list. No number was found on a page without a row in the table, among the numbers these tests read.

## Findings

1. Minor, for the backlog (TB-45, decided by the coordinator): `DELETE /api/v1/reference-models/{id}` answers 503
   `provenance-timeout` while a check against that model is being published, where the retry answers 409
   `reference-model-in-use`. Nothing is lost.
2. Minor, cosmetic: at 320 and 390 CSS pixels, names break inside words ("Regist er incide nt") in the activities table
   (320, 390), the list of models (320) and the results table of the dataset page (320, 390).

One test that this phase did not touch failed once (TB-28): `components/variants/Comparison.test.tsx`, "reports rows that
did not load as a failure, never as an empty list" (`expected '' to be 'The variants could not be loaded: Query
timeout'`), in the web half of the `make test` started at 03:39:58 on 2026-12-25 with a break in `service.py`, which the
web tests do not read. `1 failed | 550 passed (551)`; it passed in the other runs. The whole output is in the worktree at
`dist/tb28-variants-comparison-0339.output` (not committed).
