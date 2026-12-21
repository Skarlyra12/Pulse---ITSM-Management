# Phase 04.1: T7 gate table

Read by T8 (security audit) and T9 (review). Phase base `f31b7d3`; integrated branch head
before T7 `9a25a79d52c08c60e726fa8a50a01a2ece33d8c2`. T7's test commits: `0c71e00`,
`e2f9eb6`. Every gate in the first table ran on `e2f9eb6` unless another SHA is named.
The sections up to "Findings" describe that commit. The code changed after it in the fix
rounds, whose gates are in the later sections, and those supersede two statements here: the
re-keyed 1.0.0 test was replaced by one with results of the real 1.0.0 code, and the owner's
question on same-instant completes was decided (ADR-0038, option C). The coordinator
corrected T7's statements that the reviews disproved (R-8); each correction
says so.

## Gates

| Gate | Command | Result | Evidence line |
| --- | --- | --- | --- |
| Agent configuration | `python3 -I scripts/check_agent_config.py` | passed | `Agent configuration: consistent.` |
| make check | `make check` (alone, not piped) | passed (exit 0) | Ruff `All checks passed!`; import contracts `11 kept, 0 broken`; mypy `no issues found in 103 source files` and `11 source files`; web `Tests 158 passed (158)`; API `414 passed in 168.77s`; contracts check and notices check exit 0 |
| make test | `make test` (alone) | passed | `414 passed in 167.13s`; web `158 passed (158)` |
| Web build | `npm run build` | passed | build output lists the routes (static and dynamic); no error |
| End to end | `make e2e` | not run by T7; **failed** on `a33501a` when the coordinator ran it | 30 passed, 1 failed, 2 not run: axe `scrollable-region-focusable` on the executions table at 1440 px. Passed after the fix round (last section) |
| Migration head | `uv run alembic heads` in `apps/api` | not run (uv leaves the sandbox only for `make` targets); derived by reading | one head, `aea8ee9ab06e` (`process_analytics`, 20261215): the only revision no other revision names as `down_revision`; chain `933697ab63fd` to `23ed9b22cdab` to `fa6d03a21330` to `aea8ee9ab06e`; no migration file changed since the base (next row) |
| Frozen paths | `git diff --stat f31b7d3..HEAD -- packages/contracts apps/api/src/pulse/migrations apps/api/uv.lock package-lock.json THIRD_PARTY_NOTICES.md` | passed | empty output |
| Mutation checks | see below | all caught | 11 mutants at T7 (12 after the fix round), tracked tree clean afterwards (`git status --short` showed only the untracked evidence folder) |

`make check` and `make test` were run twice at the end because the first full runs overlapped
with the coordinator's, and both sessions use Redis database 15 as the test queue (the
reliability tests then wait for each other's messages). The numbers above are from runs with
no overlap. A web run on a loaded machine also timed out three layout tests
(`layout-budget` and `layout.worker`, 5 s budgets, none of them code of this phase); they
passed on the next run. Class: flaky under load (environment).

## Mutation results

Method of `benchmarks/ep04/mutants.py`: one change in the tracked file, run, restore. The
script `mutation_check.py` in this folder holds all twelve (the R-1 row came with the fix
round). The web mutants ran through the
script (`--web-only`, each exited non-zero). The API mutants were run by hand, one edit per
run followed by `make test` alone (the only form of uv that runs here), and the run was
stopped once the failing tests in `test_analytics.py` or `test_discovery.py` had been
reported; the position in the progress line names the test.

| Mutant | Guarded by | Result |
| --- | --- | --- |
| TB-02: `at_last = ts == ts.last()` (paired same-instant starts are candidates again) | `test_stored_results_reproduce_the_hand_calculated_fixtures` (the new tie-at-end rows), four tests in `test_analytics_engine.py` | caught |
| TB-03: detail lists `sorted(unknown)` | `test_requests_are_validated_before_any_job_exists` | caught |
| TB-05: `SET LOCAL statement_timeout` replaced by `SELECT 1` | `test_a_drill_down_that_outlasts_the_provenance_timeout_is_a_problem` | caught |
| TB-07: analytics `_int_key` bound dropped | `test_a_forged_integer_cursor_is_refused_not_a_server_error[2**31]` | caught |
| TB-07: discovery `_rank` bound dropped | `test_a_forged_rank_cursor_is_refused_not_a_server_error` | caught |
| TB-07: 64-bit check in `decode_cursor` dropped | `test_a_forged_integer_cursor...[2**63]` and `[2**64]` | caught |
| TB-07: negative longest-first cursor accepted | `test_a_negative_longest_first_cursor_is_refused` (three values) | caught |
| TB-08: `{row.previous_completion ? (` replaced by `{false ? (` | `analytics.test.tsx` | caught |
| TB-10: failed list rendered as empty | `page.test.tsx` | caught |
| TB-10: submit not disabled while the end list is unreadable | `page.test.tsx` | caught |
| TB-10: engine version dropped from the results table | `page.test.tsx` | caught |
| R-1: the waiting cell falls back to the row's own activity again (`ExecutionTable.tsx` passes `previous_completion.activity ?? row.activity`) | `analytics.test.tsx` (`--web-only` run, exit non-zero) | caught |

## Tests added by T7 (all in `apps/api/tests/integration/test_analytics.py`)

- `test_stored_results_reproduce_the_hand_calculated_fixtures`: `tie-at-end` joins the list;
  for it every case's `status`, `status_reason`, span and `contributes_to_throughput` are
  read through the cases list and compared with the hand-calculated `expected.json`, under
  both resource policies and with start activities.
- `test_a_stored_1_0_0_result_is_still_served_and_a_new_request_computes_1_1_0`: a result is
  re-keyed as Phase 04 stored it (algorithm version 1.0.0, no `last_instant_tie` in its
  configuration, the cache key and result ID those name, rows copied), the 1.1.0 rows are
  removed; the 1.0.0 result is listed and served byte for byte as stored, a new request with
  the same policy answers 202, computes, and yields a 1.1.0 result listed beside it, and
  the 1.0.0 result is unchanged afterwards.
- `test_a_waiting_time_cites_the_event_the_engine_measured_it_from` (lifecycle-pairs):
  `previous_completion.event_id` equals the stored `previous_event_id` for every execution;
  that event is a finished event of the same case at the stated time; `waiting_us` equals
  start minus that time; it is the latest finished event up to the start other than the
  execution's own complete; P1's Pack cites P1's Pick complete at 09:30 and waits 15 minutes.
- `test_the_largest_32_bit_position_is_a_valid_cursor_on_every_integer_keyed_list`:
  2147483647 answers an empty page on analytics transitions, activities and executions, on
  the longest-first cases list, and on discovery's model activities and transitions.
- `test_a_negative_longest_first_cursor_is_refused`: -1, -2**31 and -2**63 answer 400
  `invalid-cursor` and are not echoed.

Not touched, by the coordinator's instruction: any assertion on the class "one instant holds
completes of one activity by different resources under `disambiguate`" (the owner's open
question; T2's pinning test stays as it is).

## Acceptance items by spec

Traceability: every new figure or label resolves to source events through the API.

- **T2 (TB-02).** Case statuses E1 to E10 follow the hand calculation through the real
  pipeline, under both policies (new test above). Version 1.1.0 is served on new results and
  1.0.0 results stay as computed (new test). Cache keys differ by version (T2's unit test,
  seen passing in `make test`). Existing fixtures pass unchanged: the diff against the base
  touches no existing fixture and the three older fixtures still pass in the same test.
  Reference independence and the property test: T2's unit tests pass (414 passed); T9
  reviews the independence.
- **T3 (TB-03).** Detail states a count; no submitted name (non-ASCII, quotes, 4096
  characters) occurs in the response body; the test fails under the mutant. Contracts check
  is clean. `unknown_activities` does not occur in `apps/web/src` or `tests/e2e`.
- **T5 (TB-05, TB-07).** Drill-downs answer 503 `provenance-timeout` under a held table lock
  (fails under the mutant); forged cursors 2**31, 2**63, 2**64 answer 400 on every analytics
  list and on discovery; 2147483647 is accepted; negative longest-first refused.
- **T4 (TB-08, TB-10, engine version).** *Corrected (R-1):* the waiting cell gives the time of
  the earlier completion, traced to its event through the API test above. It does not give
  the activity or resource, because the API never sends them; T7 stated that it did.
  a failed end list reports its own failure, disables submission and gives the reason; a
  failed results list raises no activities notice; the results table shows
  `{algorithm} {algorithm_version}`. All web mutants are caught. The end-to-end
  assertions on the o2c-small data are with the coordinator's `make e2e`.

## Findings

| # | Class | Finding |
| --- | --- | --- |
| 1 | environment | `uv` leaves the sandbox only when the command is exactly `make test` or `make check`; any chain, pipe or env prefix keeps it inside, where it cannot read its Python. `mutation_check.py` runs `uv` directly, so run it outside the sandbox, or use it for `--web-only`. |
| 2 | environment | Two sessions running the API tests at once stall each other through the shared Redis database 15. Run them one at a time. |
| 3 | flaky test | `layout-budget.test.ts` and `layout.worker.test.ts` time out (5 s) on a loaded machine; they pass on a quiet one. Not touched by this phase. |
| 4 | corrected | T7 reported no product defect. T9 then found R-1 (a false label in the waiting cell), and `make e2e` found the overflow; both came from TB-08 and are fixed below. |

## Fix round after the reviews (R-1, R-4 and the axe failure)

Commits `74b741c` (tests) and `f7e4526` (fix), merged as `a817e96`.

- **R-1:** the waiting cell names an activity or resource only when the API gives one; with
  none it reads `from the previous completion at <time>`.
- **R-4:** `timeout_ms` is a required keyword-only argument of `case_contributions`,
  `executions` and `rework_cases`; the benchmark passes `None` explicitly.
- **Layout:** the waiting source sits on its own wrapping line (`cellNote`) under the value.

| Gate | Command | Commit | Result |
| --- | --- | --- | --- |
| New waiting-cell test on the old code | Vitest, before the fix (engineer) | `74b741c` | 1 failed, 6 passed: it fails without the fix |
| Full gate | `make check` (coordinator) | `a817e96` | passed (exit 0): 414 API, 159 web, import contracts 11 kept, mypy clean, contracts and notices clean |
| Web build | `npm run build` (engineer) | `f7e4526` | passed |
| End to end | `make e2e` (coordinator) | `a817e96` | passed: 33 of 33, no axe violation |
| Web mutants | `mutation_check.py --web-only` (engineer) | `f7e4526` | five, all caught |

The table fits at 1440 px with the o2c-small data. By the reviewer's estimate about 20 px are
spare, so longer case IDs or resource names can still make it scroll (proposed TB-20).

## T2b: ADR-0038, option C (R-2)

Base `220991f`. Commits: `852b0bb` (fixture, reference, tests), `3a2f992` (engine), then the
direct check of the removed starts and the mutants, then this section. The API tests ran only
through `make test` and `make check`, one run at a time.

**Regression evidence.** `make test` on the tree of `852b0bb`, before the engine changed: 7
failed, 429 passed. Six fail because a case is `complete` where the rule says `undetermined`,
the seventh because `last_instant_tie` still had the old text:

| Failing test | What it computed |
| --- | --- |
| `test_stored_results_reproduce_the_hand_calculated_fixtures` | E12 `complete`, expected `undetermined` (through the real pipeline) |
| `test_the_engine_reproduces_the_hand_calculated_fixture[tie-order]` | 6 complete cases, expected 2 |
| `test_case_status_at_the_last_instant_is_the_same_in_any_source_order` | start by R1, completes by R2 and by none: `complete`, the reference says `undetermined` |
| `test_a_start_that_only_some_orders_pair_leaves_the_case_undetermined_in_each_order` | R1's complete written first: `complete` |
| `test_every_order_of_the_last_instant_gives_the_one_status_the_orders_agree_on[disambiguate-128]` | two statuses for one set of events |
| `test_no_committed_dataset_but_tie_order_has_a_status_that_one_order_decided[analytics-fixtures/tie-order]` | E12, E13, E16 and E17 decided by one order |
| `test_the_rule_names_a_new_result_and_old_configurations_still_read` | the old policy text |

**The exhaustive test.** 0 to 2 executions open from earlier, 0 to 2 starts and 0 to 3
completes at the last instant, each by R1, R2 or no resource: 1,990 combinations in 34,710
distinct orders (events of one kind and resource are interchangeable), under each policy. All
orders of a combination give one status, the reference's. The orders disagreed under the old
rule in 128 combinations under `disambiguate` (now `undetermined`) and in none under `ignore`;
in all the others the status is the one the orders agreed on.

**Status changes on committed data.** `test_no_committed_dataset_but_tie_order_...` compares
the engine with the rule of the written order on all 19 committed `events.csv`, for every
case, with each activity in turn as the end activity, under both policies. Changed: 4, all in
`tie-order` under `disambiguate` (E12, E13, E16, E17, from `complete` to `undetermined`); 0 in
the other 18. On `852b0bb` the same test found no difference anywhere, so the rule it
compares with is what the engine did before. `pair_executions` and `waiting_times` have no
diff, and the test checks that every executions row is theirs.

**Mutants.** One edit in `lifecycle.py` per run of `make test`, restored after each; all four are
in `mutation_check.py`, whose own `uv` commands do not run inside the sandbox (finding 1).

| Mutant | Result | Caught by |
| --- | --- | --- |
| (a) the written order alone decides again | caught, 6 failed | the six status tests above |
| (b) among several starts, a complete without a resource is ignored | **survived** the tests of `852b0bb` (436 passed); caught after the test was strengthened, 1 failed | the exhaustive test's check of the removed starts |
| (b) a complete without a resource is not counted at the instant | caught, 5 failed | E13, the reordering property, the exhaustive test, the committed datasets |
| (c) over-conservative: every start beside two completes or more stays a candidate | caught, 7 failed | E14 and E15, E9 of `tie-at-end`, the reordering property, the exhaustive test |

The survivor is worth knowing: with several starts and fewer completes left than starts, one
start stays open and the case is `undetermined` whatever the rule says of the other, so that
condition of ADR-0038's equivalent form never decides a status. It is implemented and tested
as written, because the removed starts are what the record defines.

| Gate | Command | Commit | Result |
| --- | --- | --- | --- |
| Full gate, engine change | `make check` | `3a2f992` | passed (exit 0): 436 API, 159 web, import contracts 11 kept, mypy clean, contracts and notices clean |
| Full gate, stronger test and mutants | `make check` | `082c141` plus this section | passed (exit 0): the same counts |
| Web build, end to end | `npm run build`, `make e2e` | | not run: no web change, and the stack needs the owner's approval |

## Compatibility with a result the real 1.0.0 code computed (G2 condition)

Task `p041-t7b-compat`, branch `Skarlyra12/p041-t7b-compat`, tested commit `0f0515d`. Fixture
and README: `apps/api/tests/fixtures/analytics-1.0.0/`. Test:
`test_a_result_computed_by_the_1_0_0_code_is_served_as_stored_and_never_recomputed`.

- **Generation.** `git switch --detach f31b7d3f65708e6d86003da6349376071232ab72`; the exporter
  as the only untracked file (`git status --short`); `ALGORITHM_VERSION = "1.0.0"` in
  `engine/config.py`; `make test` alone. The exporter asserts `ALGORITHM_VERSION == "1.0.0"`
  before writing, and every recorded job and result says `algorithm_version` `1.0.0`. It ran in
  the session's own `pulse_test_*` database; the whole 1.0.0 suite passed (391 passed).
- **Data.** Synthetic `tie-at-end` (10 cases, 39 events), two results (`resources`
  `disambiguate` and `ignore`, `end_activities: ["Close"]`): 14 tables, 245 recorded responses.
  No timestamp or ID was edited.
- **Insert.** One trigger refused the first attempt: events of a published dataset
  (`published datasets are immutable`). No trigger was disabled; the test inserts the dataset row
  as `staging`, then its events, then publishes it to the recorded row, the order the import
  uses. Afterwards every row equals its recorded form.
- **Responses.** All 245 recorded bodies equal the current API's, with no field normalised and
  no difference to list. That includes the cursors 1.0.0 issued.
- **Relabelled test removed.** `test_a_stored_1_0_0_result_is_still_served_and_a_new_request_computes_1_1_0`
  and its helper only re-keyed a 1.1.0 result; the new test covers all it proved (served as
  stored, same policy gives a new 1.1.0 ID beside it, identity deterministic) with real data.
- **1.1.0 statuses.** Only E1 is asserted (complete in the new results); the other statuses
  are not, because a parallel task changes that rule.

| Gate | Command | Commit | Result |
| --- | --- | --- | --- |
| 1.0.0 run | `make test` on `f31b7d3` with the exporter | `f31b7d3` | passed: 391 passed |
| New test | `make test` | `f1ee165` | passed: 414 passed |
| Mutant (a) | result route serves the model's newest result (`service.get_result`), `make test` | `f1ee165` + edit | caught: only the new test failed (`created_at` of the served result differs from the recorded body); source restored |
| Mutant (b) | `UPDATE analytics_case SET status = 'complete' WHERE case_id = 'E1'` before the reads, `make test` | `f1ee165` + edit | caught: the trigger refused it (`analytics results are immutable`), the new test errored; test restored |
| Full gate | `make check` | `0f0515d` | passed (exit 0): 414 API, 159 web, import contracts 11 kept, mypy clean, contracts and notices unchanged |

The fixture is 0.6 MB, mostly provenance pages (executions per status, pairs, cases); it can be
trimmed on a regeneration.

## An unreliable test, and the second review's test gap (S-3, S-4)

Task `p041-t7c-tests`, branch `Skarlyra12/p041-t7c-tests`, code commit `a09f41b`.

- **The failed run.** `make check` on `0f5b374`: 1 failed, 435 passed.
  `test_a_negative_longest_first_cursor_is_refused[-1]` asserted `"-1" not in response.text`.
  The body's `instance` is the request path, which holds the random result ID, and
  `request_id` is random too; the ID contains `-1` in about one run in eight. The product was right and the test was not.
- **The fix.** A helper `assert_not_echoed(problem, value, path)` in `test_discovery.py`
  asserts that `instance` equals the requested path and that the value is in no other field
  except `request_id`, field by field. It is used by the three cursor tests that had the
  weakness (`test_a_negative_longest_first_cursor_is_refused`,
  `test_a_forged_integer_cursor_is_refused_not_a_server_error`,
  `test_a_forged_rank_cursor_is_refused_not_a_server_error`). The `select` check on the
  graph filter now skips `instance` and `request_id` too. The other `not in response.text`
  assertions (`test_errors.py`, `test_health.py`, `test_ingestion_api.py`) look for fixed
  strings that no random ID can contain, and were left alone. Shown without a rerun:
  `test_the_echo_check_ignores_a_random_id_but_still_sees_an_echoed_value` builds an ID and a
  `request_id` that contain `-1` and `2147483648`, and shows the helper accepts them, rejects
  a value echoed in `detail` and rejects a different path.
- **S-3.** `test_two_end_activities_at_one_last_instant_are_settled_each_by_its_own_events`:
  end activities Close and Archive; at the last instant a Close start by R1, two Close
  completes by R1, an Archive start by R2 and an Archive complete by R2, after an Open complete.
  Complete under both policies in every written order (120 of 120); the second case, Archive
  also completed by R1, is undetermined under `disambiguate` and complete under `ignore`
  (120 of the 720 orders, spread out). Each equals the reference.
- **Mutant** (`mutation_check.py`, applied by hand, `make test` alone): `settled_starts`
  groups the starts by case and instant and forgets the activity. Result: caught. 2 failed,
  436 passed: the new test (the unsettled case) and `test_the_engine_agrees_with_the_reference_implementation`.
  Source restored (`git diff -- apps/api/src` empty).
- **S-4.** One line in the 1.0.0 fixture README: a column added by a later migration is listed
  in the test as a legitimate difference; `rows.json` and `responses.json` are never edited.

| Gate | Command | Commit | Result |
| --- | --- | --- | --- |
| Failed run | `make check` | `0f5b374` | failed: 1 failed, 435 passed (the echo check above) |
| New tests | `make test` | `a09f41b` before the commit | passed: 438 passed |
| Mutant | `make test`, source edited by hand | `a09f41b` before the commit | caught: 2 failed, 436 passed |
| Full gate, first run | `make check` | `a09f41b` | passed (exit 0): 438 API, 159 web, import contracts 11 kept, mypy clean, contracts and notices unchanged |
| Full gate, second run | `make check` | `a09f41b` plus this section | passed (exit 0): the same counts |
