# Phase 07: gate table

Written by T6, stage B, on 2026-12-30, after the run that counts for gate C; the lines of the coordinator were added
on 2026-12-31, the last after the owner's second sitting. No row is pending.

Criteria are those of [the plan](../plan.md), section 2. API tests are in `apps/api/tests/`, web tests in
`apps/web/src/`, end-to-end specs in `tests/e2e/specs/`.

## Gates

| Gate | Run of `make check` that counts | Commit of the run | Result lines | Beside it (coordinator) |
| --- | --- | --- | --- | --- |
| A | Run 3, T6 stage A | `e307d0f` | exit 0; 3,125 API tests, 571 web tests | `make app-refresh` and `make e2e` on `d7ed82a`: 57 passed |
| B | Run 6, T4 | `0928c75` | exit 0; 3,302 API tests, 571 web tests, 21 import contracts | `make migration-rehearsal` from `a3d8f1c6b2e9` to `c9b4e2d7a1f5`: PASS. Merge `54f0bf8` |
| C | Run 8, T6 stage B | `c204a4f` | exit 0; 3,316 API tests, 668 web tests, 21 import contracts | `make e2e` on `6698f8e`: 73 passed. `c204a4f` differs from it in this file only |
| D | The run of the fix round, fix task A (line of the coordinator, 2026-12-31) | `74ea838` | exit 0, 00:15 to 00:46, no sleep of the machine; 3,318 API tests, 704 web tests, 21 import contracts, lint, format and types clean, contracts and notices unchanged. Result lines read by the coordinator from the saved output | The head differs from `74ea838` only under `docs/`. `make app-refresh` and `make e2e` on `74ea838`: 73 passed (recorded names). `npm run build`: compiled. `actionlint`: no finding. `gitleaks` over the whole history: 578 commits, no leak. Codebase map: current at `74ea838`. Search for the word family of AC-21 in code, tests, data and contracts: negations only, and two older lines on the demo's visitors. The owner's second sitting (2026-12-31): the full benchmark ended with exit status 2, one target of an older page missed and accepted by the owner as EX-3 (AC-17, below); the end-to-end run on a pseudonymised deployment **failed one test** of an earlier phase, 70 passed, 1 failed, 2 did not run (AC-3, end to end, below). The owner decides on it at G2 |

The rows of gates A and B repeat what the routes of the specifications of T4 and T5 record.

### Run 8, as printed

`make check` alone on `c204a4f`, 2026-12-30, 23:09:28 to 23:40:47, exit 0:

```
Agent configuration: consistent.
All checks passed!
217 files already formatted
Contracts: 21 kept, 0 broken.
Success: no issues found in 200 source files
Success: no issues found in 15 source files
 Test Files  41 passed (41)
      Tests  668 passed (668)
====================== 3316 passed in 1854.52s (0:30:54) =======================
```

The lint and type checks of the web and end-to-end packages printed no error, the regenerated contracts left the tree
clean and the check of the notices printed nothing. The power log holds no sleep or wake entry in the window. Load
averages: 6.34 7.72 5.74 before, 11.08 8.63 6.11 when the web tests ended, 9.57 7.76 5.71 after.

An earlier complete run of T6 (run 7, for the handoff of the benchmark script) passed on `6d2fd37`: 3,312 API tests
and 654 web tests. It counts for no gate.

## End-to-end runs of this phase so far (coordinator)

`make e2e` on `37b7476`, the first run of the two specs of T5 and of the resource spec: exit 1, 58 passed, 3 failed,
7 did not run. The failures: the rules' attributes missing from the mapping of the specs; an expectation of the
resource spec on an activity page without executions; and the sideways scroll of the analysis page at 390, a defect of
the product. The first two are corrected in the specs, the third in the pages (`001e4b3`, `84ca640`).

`make e2e` on `6698f8e`, which holds the corrections: exit 0, `73 passed` in 1.6 minutes, with every test of
`organization.spec.ts`, `sla.spec.ts` and `resource-names.spec.ts`, on a deployment with recorded names. The shared
database held 28 datasets and 1,344,069 events again afterwards.

`make e2e` on `74ea838`, after the fix round, with recorded names: exit 0, `73 passed` in 1.5 minutes.

`make e2e` on a pseudonymised deployment, 2026-12-31, the owner's second sitting, on the fix-round code (the head
differed from `74ea838` under `docs/` only). The owner started the stack with `PULSE_RESOURCE_NAMES=pseudonymised`
and a key made in their shell for that one start; the presentation operation answered `pseudonymised` before the
run. Exit 1: `70 passed`, `1 failed`, `2 did not run`, in 1.6 minutes.

- Failed: `analytics.spec.ts`, "every figure leads to its observations: executions, pairs and cases" (a test of
  Phase 04), at its axe check of the activity page at 1440 px: `scrollable-region-focusable at
  section[aria-labelledby="executions"] > tableWrap: Element should have focusable content`.
- Did not run, as the tests of that file run in order: "the explorer measures time from the stored result" and
  "without start events, an activity has no processing time, and says why".
- Passed: every other test, among them all of `resource-names.spec.ts`, `organization.spec.ts` and `sla.spec.ts`.
- The matter is [TB-20](../../../technical-backlog.md), open since Phase 04.1 for the older tables: a code is
  longer than the resource names of the log, the executions table scrolls sideways at 1440 px, and its wrapper
  cannot be reached by keyboard. That the width is the cause is a reading of the code and of TB-20; the widths
  were not measured. No test was changed and the run was not repeated. The files of the failure are kept outside
  the repository (`dist/p07/evidence/e2e-pseudonymised-run1-failure`, git-ignored).

Afterwards the stack was put back to recorded names (`make app-refresh`; the presentation operation answered
`recorded`), and `make db-report` showed schema `c9b4e2d7a1f5`, 28 datasets and 1,344,069 events.

## Acceptance criteria

"Run 8" means passed in the run that counts for gate C, on `c204a4f`.

| Criterion | Test | Result |
| --- | --- | --- |
| AC-1 Handovers | `unit/test_organization_network.py::test_a_fixture_has_its_totals_and_bounds`, `::test_a_fixture_has_its_resources_pairs_and_handovers`, `::test_itsm_tiny_has_the_counts_of_the_record`; `integration/test_organization.py::test_a_fixture_is_stored_and_answered_as_it_was_written_by_hand` | run 8 |
| AC-2 SLA | `unit/test_sla_evaluation.py::test_a_fixture_has_its_expected_evaluation`; `integration/test_sla.py::test_a_fixture_is_stored_and_answered_as_it_was_written_by_hand`, `::test_a_case_of_unknown_applicability_is_in_no_count_of_the_rule`; `integration/test_organization_reconciliation.py::test_every_figure_opens_its_list_and_every_list_the_events_it_names` | run 8 |
| AC-3 Pseudonyms | `integration/test_resource_names.py::test_no_read_holds_a_resource_name_when_names_are_pseudonymised` (both settings); `components/PseudonymNotice.test.tsx`, `components/organization/analysis.test.tsx` | run 8 |
| AC-3, end to end | `resource-names.spec.ts`, once in each mode | recorded names: passed in `make e2e` on `6698f8e` and on `74ea838`. Pseudonymised (line of the coordinator, 2026-12-31, the owner's second sitting, one run on the fix-round code): `resource-names.spec.ts` **passed**, "every page with a resource shows it as the deployment says", and so did every test of `organization.spec.ts` and `sla.spec.ts`. **The suite did not pass:** 70 passed, 1 failed, 2 did not run (below). The criterion asks that the suite passes in either mode; in the pseudonymised mode it is not met |
| AC-4 Every order | `unit/test_organization_reference.py`, `unit/test_organization_reference_engine.py` | run 8 |
| AC-5 Clean logs | `unit/test_organization_reference.py::test_the_classes_of_the_clean_logs`; `unit/test_organization_reference_engine.py::test_a_clean_log_at_a_clock`, `::test_the_figures_of_a_clean_log`; `integration/test_organization.py::test_the_committed_logs_add_up_and_have_the_counts_of_the_record` | run 8 |
| AC-6 One checksum | `integration/test_organization.py::test_one_log_in_three_formats_gives_one_checksum`; `integration/test_sla.py::test_the_three_files_of_one_log_give_one_checksum`; `integration/test_organization_reconciliation.py::test_another_order_of_the_events_of_one_instant_changes_records_only` | run 8 |
| AC-7 Every figure opens | `integration/test_organization.py::test_each_figure_of_a_fixture_opens_onto_its_rows`; `integration/test_organization_reconciliation.py::test_every_figure_opens_its_list_and_every_list_the_events_it_names` | run 8 |
| AC-7, on the pages | `organization.spec.ts`, "every figure of the resources, pairs and matrix against the list it opens"; `sla.spec.ts`, "every figure of the verdicts opens a list of that length" | passed in `make e2e` on `6698f8e` |
| AC-8 Limits | `unit/test_organization_network.py::test_pairs_at_the_limit_and_one_above` and the two tests beside it; `integration/test_organization.py::test_a_limit_is_accepted_at_its_value_and_refused_one_above`; `integration/test_sla_rules.py::test_a_refused_document_is_answered_with_its_rule_and_nothing_is_stored` | run 8 |
| AC-8, summed pairs through the job | `integration/test_organization_reconciliation.py::test_the_job_bounds_the_pairs_summed_over_the_cases` | run 8 |
| AC-9 Sixth leased job | `integration/test_job_runner_parity.py`, `test_job_runner_limits.py`; the lease and publication tests of `test_organization.py` and `test_sla.py` | run 8 |
| AC-10 Immutable results | `integration/test_organization.py::test_a_result_and_its_tables_cannot_be_changed`, `::test_a_result_of_an_older_version_stays_beside_the_new_one`; `integration/test_sla_rules.py::test_a_rule_is_not_deleted_while_a_job_or_a_result_names_it`, `::test_a_deletion_that_meets_a_held_rule_is_refused_at_once` | run 8 |
| AC-11 Demo mode | `unit/test_http_guards.py::test_every_state_changing_route_is_refused_in_demo_mode`; `integration/test_sla.py::test_demo_mode_refuses_the_four_writes_and_serves_what_is_stored`; `unit/test_pseudonyms.py::test_the_presentation_operation_says_which_is_in_force` | run 8 |
| AC-11, the twelve reads of the module | `integration/test_organization_reconciliation.py::test_demo_mode_serves_every_read_of_the_module_as_the_local_mode_does` | run 8 |
| AC-12 Migration | `integration/test_migrations.py::test_the_organization_migration_leaves_existing_data_alone_and_reverses`; `make migration-rehearsal` at gate B | run 8; rehearsal PASS |
| AC-12, the shared database | `make db-report` before and after `make up` (owner's first sitting) | line of the coordinator: backup passed; schema `c9b4e2d7a1f5`, 28 datasets and 1,344,069 events unchanged |
| AC-13 Bounded lists | `integration/test_organization.py::test_a_page_ends_before_the_row_that_would_pass_its_bytes`, `::test_the_largest_row_fits_a_page_and_the_limit_is_a_mebibyte`, `::test_a_cursor_holds_only_for_its_list_and_parameters`, `::test_a_read_that_takes_too_long_is_stopped`; the last also in `integration/test_sla.py` | run 8 |
| AC-13, reads of the SLA rules | `integration/test_organization_reconciliation.py::test_a_read_of_the_sla_rules_that_takes_too_long_is_stopped` | run 8 |
| AC-14 Codes | `unit/test_pseudonyms.py`; `integration/test_resource_names.py::test_one_resource_has_one_code_in_a_dataset_and_another_in_the_next`; `integration/test_organization.py::test_a_resource_has_one_label_in_every_list_of_a_pseudonymised_deployment`, `::test_a_failure_text_and_a_log_line_hold_nothing_of_the_log` | run 8 |
| AC-15 The words of the pages | `components/organization/analysis.test.tsx`, `components/organization/sla.test.tsx`, `lib/organization.test.ts`; `organization.spec.ts`, `sla.spec.ts` | run 8; end to end passed on `6698f8e` |
| AC-16 Accessibility and widths | `organization.spec.ts`, `sla.spec.ts`: axe and no sideways scroll at 1440, 390 and 320; the tests "by keyboard alone" | passed in `make e2e` on `6698f8e`; failed on `37b7476` (the analysis page at 390, corrected) |
| AC-17 Targets measured | the report of `scripts/benchmark_organization.py`; the script itself: `integration/test_benchmark_organization.py` | script: run 8. Trial of the first sitting: ended 0 (line of the coordinator). Measurement (line of the coordinator, 2026-12-31): the owner's full run of the second sitting ended with exit status 2, verdict MATERIAL, on the fix-round code; no failure of execution; 42 of the 43 judged values met their target, and one was missed, material: the first page of the event pairs of a transition of a model, a list older than this phase, 212.8 ms against 100 ms on the order-to-cash log. A second older page, 202.8 ms, is over the target too and not judged by the script. Accepted by the owner on 2026-12-31 as an exception with the target unchanged: [EX-3](../../../exceptions-and-release-blockers.md), [TB-56](../../../technical-backlog.md). Report: [benchmark](../../../../benchmarks/phase-07-organization.md). The criterion asks that the targets are measured and the misses reported as misses; it is met in that sense, and the target of the page is not |
| AC-18 No test weakened | the diff of the test files of earlier phases from `81bfa9b` to `c204a4f` | checked: no assertion removed (below) |
| AC-19 Typed values | `integration/test_sla.py::test_a_number_and_a_boolean_are_compared_as_text_and_a_list_or_object_is_another_value` | run 8 |
| AC-20 Workload and returns | `components/organization/analysis.test.tsx`, "uses no word about merit or rework but in the two sentences" (both modes), "the analysis has the two sentences and the two orders" | run 8 |
| AC-21 Not called anonymisation | `components/PseudonymNotice.test.tsx`; the line of each handoff | notice and `.env.example`: say it. Threat model (line of the coordinator, 2026-12-31): boundary B13, written at the closing, says "This is pseudonymisation and not anonymisation" and holds the full list of what it does not protect against; the security audit of T7 found every use of the word family in the phase to be a negation |
| AC-22 The key | (a) reading of `.env.example`: the variable is empty; (b) `unit/test_pseudonyms.py::test_the_api_does_not_start_without_a_long_enough_key`; (c) the walk of AC-3; (d) the tests of the recorded answers; (e) `integration/test_benchmark_organization.py::test_the_trial_passes_prints_no_secret_and_leaves_no_database` | run 8 for (b) to (e). The output of run 8 holds neither `cache_key` nor the name of the key's variable. Lines of the coordinator (2026-12-31). (g): the line of `compose.yaml` reads `PULSE_RESOURCE_PSEUDONYM_KEY: ${PULSE_RESOURCE_PSEUDONYM_KEY:-}`, under the `api` service alone (`cbe87e6`, approved by the owner in the first sitting); it holds no value, and an unset variable gives an empty key, which the API refuses in pseudonymised mode. (h): `gitleaks` ran on the commits of every merge of the phase and found no leak; the scan of the whole history is a step of gate D. No agent read an environment file; in the second sitting the owner makes the key in their own shell |
| AC-23 Synthetic data | added `.csv`, `.json`, `.xes`, `.jsonl` and `.parquet` files outside `datasets/synthetic/` and `apps/web/src/test/`, from `81bfa9b` to `c204a4f` | checked: none |

## Suites of the earlier phases

The test files of earlier phases that the phase changes hold additions, and these changed lines: two docstrings of the
leased jobs now say six pipelines, the parameters of the parity test gain two subjects, and imports, mocks and two
helpers' signatures are widened. No assertion was removed or weakened. No end-to-end spec of an earlier
phase changed.

## Deliberate breaks

One edit by hand, one suite alone, undone before the next, `git status --short` empty after each. None was committed.

**The four breaks in the engines and the labels are targeted runs** of one unit test file each, from the virtual
environment of `apps/api`, not `make test`: the departure recorded in the route of [T6](../tasks/t6-verification.md).
On `482b8f8`. The report of each run is in the worker's worktree under `dist/p07-t6/break-runs/` (not committed).

| Break | Edit | With the break | Without it | Test of its own part that caught it |
| --- | --- | --- | --- | --- |
| "Recorded place" read as "any place" | `engine/network.py`: `== 1` becomes `>= 1` | 27 of 190 failed | 190 passed | `unit/test_organization_network.py::test_a_fixture_has_its_totals_and_bounds[one-instant]` |
| "Within" read as "less than" | `engine/sla.py`: `<= limit_us` becomes `< limit_us` | 5 of 117 failed | 117 passed | `unit/test_sla_evaluation.py::test_a_fixture_has_its_expected_evaluation[limit-boundary-rule.json]` |
| The label taken from the name with the setting on | `pseudonyms.py` returns the name | 4 of 18 failed | 18 passed | `unit/test_pseudonyms.py::test_a_code_is_the_first_60_bits_of_a_keyed_hash` |
| A step without a resource skipped | `engine/network.py`: the steps are filtered by a recorded resource | 106 of 190 failed | 190 passed | `unit/test_organization_network.py::test_a_fixture_has_its_totals_and_bounds[missing-resource]` |

No break of these four needs an integration test to be caught.

The two breaks in the pages are shown by `make test-web`, on `86d32df`.

| Break in the pages | Edit | With the break | Without it | Test of its own part that caught it |
| --- | --- | --- | --- | --- |
| The notice left out on a pseudonymised deployment | `components/PseudonymNotice.tsx` shows no notice in any mode | 10 of 666 failed | 666 passed | `components/PseudonymNotice.test.tsx`, "says that resources are pseudonyms, and that this does not hide who they are"; the five pseudonymised pages of `components/organization/analysis.test.tsx` |
| The least-numbers sentence left out when pairs have no recorded order | `lib/organization.ts`: `unordered` is never true | 4 of 666 failed | 666 passed | `components/organization/analysis.test.tsx`, "keeps the least numbers" for the analysis, one resource, the handovers and the cases |

The page of one case decides that sentence from its own case and was not edited. One of the ten failures of the first
break is not caused by it: `components/explorer/Explorer.test.tsx`, "draws the graph with an accessible name for every
activity", waited past its limit while the load was near 10, and passed in the three runs after it (the matter of
TB-28; no test was changed).

## Limits of this evidence

- The barred words of AC-20 are searched in the pages as rendered from the recorded answers of `itsm-tiny`.
- The walk of AC-3 compares whole text values, one request for each operation, on synthetic data (its own docstring).
- A targeted run is no evidence for a gate.
