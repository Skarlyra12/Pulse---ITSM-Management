# Phase 05: gate table

Written by T17 and completed by the coordinator after the final fix round. Read by T18 (security audit) and T19 (review). Base of T17: `c8c61f8` (T12 and T15 merged). T17 adds tests only:
`91236e8` (reconciliation) and `2f20fa2` (AC-11). `git diff c8c61f8..2f20fa2` touches no product code, migration, contract
or lockfile. The gates below ran on `2f20fa2` unless another commit is named. Date: 2026-12-22.

## Gates

| Gate | Command | Commit | Result | Evidence line, time |
| --- | --- | --- | --- | --- |
| make check | `make check`, alone | `2f20fa2` | passed (exit 0) | API `1142 passed in 420.38s`; web `360 passed` in 31 files; import contracts `14 kept, 0 broken`; mypy clean (136 and 12 files) |
| make check | `make check`, alone | tree of `91236e8` | passed (exit 0) | API `1142 passed in 416.77s`; web `359 passed` |
| Agent configuration | in `make check` | `2f20fa2` | passed | `Agent configuration: consistent.` |
| Contracts | `contracts-check`, in `make check` | `2f20fa2` | passed | regenerated, no difference |
| Notices | `notices-check`, in `make check` | `2f20fa2` | passed | exit 0 |
| Migrations | `test_migrations.py`, in `make check`, on throwaway databases | `2f20fa2` | passed | no drift from the models; full downgrade and upgrade; the variant migration keeps existing data and reverses |
| Earlier phases | the whole suites, in `make check` | `2f20fa2` | passed | no existing assertion changed |
| End to end | `make e2e` (coordinator) | `1cd8871` | passed (exit 0), reported by the coordinator | 40 passed, axe clean |
| End to end, with T17's tests | `make e2e` (coordinator) | `242b9a8`, the merge of T17 | passed (exit 0) | `41 passed (24.0s)`, axe clean; includes the new test `what was left out is said with its numbers...` |
| make check, earlier | coordinator | `81fbbba` | passed (exit 0), reported by the coordinator | API 1,136, web 359, contracts 14 |
| make check, end to end | coordinator | `f921aee`, `2833ea7` | passed (exit 0) | API 1,142, web 360; `44 passed (34.1s)`, axe clean |
| make check, after the final fix round | coordinator | `c44519d` | **failed** | two type errors in a new test; fixed in `61b0cd8`, one line |
| **make check, last code commit** | coordinator, alone | `61b0cd8` | passed (exit 0) | API `1146 passed in 411.95s`; web `370 passed` in 31 files; import contracts `14 kept, 0 broken`; types, contracts and notices clean |
| **End to end, last product change** | `make e2e` (coordinator) | `c44519d` | passed (exit 0) | `44 passed (35.9s)`, axe clean. `61b0cd8` changes one line of an API test |
| Production build | `docker compose build web` (coordinator) | `c44519d` | passed | `next build` with its type check |
| Secret scan | gitleaks 8.30.1, every ref with its history, values hidden (coordinator) | 299 commits, up to `61b0cd8` | passed | `no leaks found`; no new exception |

The gates of the final commit, which adds documents only, are in the G2 report.

## Acceptance criteria

API tests are in `apps/api/tests/`, web tests in `apps/web/src/components/variants/`.

| Criterion | Test | Result |
| --- | --- | --- |
| AC-1 `itsm-tiny` gives the hand-written variants | `unit/test_variants_grouping.py::test_itsm_tiny_gives_the_three_variants_of_the_roadmap` | passed |
| AC-2 Fixtures agree with engine and reference | the fixture tests of `test_variants_{grouping,comparison,clustering}.py`, `test_variants_*_reference.py`, `test_variants_reference.py::test_reference_agrees_with_the_hand_calculated_fixture` | passed |
| AC-3 One checksum, also from CSV, JSON and XES | `integration/test_variants.py::test_the_same_log_in_three_formats_gives_one_checksum` | passed |
| AC-4 A stored comparison opens unchanged beside newer versions | `...::test_a_stored_comparison_opens_unchanged_beside_newer_versions` | passed |
| AC-5 Every number equals its list | `integration/test_variants_reconciliation.py` (new, six logs) and the reconciliations in `test_variants.py`; link targets on the pages in `Comparison.test.tsx`, `recorded.test.tsx`, `SimilarVariants.test.tsx` | passed; see the limit below |
| AC-6, AC-7 "Undetermined" is exact, both directions, independent of the written order | `test_variants_comparison.py::test_random_logs_follow_the_record`, `::test_the_same_process_exported_in_another_order_has_nothing_new`, `::test_where_the_limit_is_reached`, `test_variants_comparison_reference.py` | passed |
| AC-8 Clusters keep their guarantee, scope adds up | `test_variants_clustering.py::test_random_groupings_follow_the_record`, `test_variants_clusters_reference.py`, `reconcile_clustering` | passed |
| AC-9 Limits refuse or state their scope | `...::test_the_event_limit_is_refused_at_the_request_and_in_the_worker`, `::test_where_the_limit_is_reached`, `::test_one_variant_more_than_a_thousand_leaves_the_rare_one_out`, `::test_a_thousand_and_one_variants_with_equal_counts_are_too_many`, `::test_a_difference_is_computed_off_the_loop_up_to_the_budget_and_refused_above_it` | passed |
| AC-10 Nothing says all pairs of a cluster are within the threshold | `...::test_the_contract_states_the_guarantee_and_claims_no_more`; `SimilarVariants.test.tsx` (words that would claim more; members twice the threshold apart) | passed |
| AC-11 Exclusions and both totals are shown when not zero | `recorded.test.tsx` "says what was left out, with both totals of cases" (new); `tests/e2e/specs/variants.spec.ts` "what was left out..." (new) | passed |

Before T17, AC-11 had a test only for a log with nothing left out, and the end-to-end log (`itsm-tiny`) has no excluded event
or case. The new tests use `variant-fixtures/filters`, counted by hand: 7 cases, 6 with a completed activity, 2 events that
are not steps in 2 cases, one activity never completed. The plan says "a log with lifecycle gaps";
`analytics-fixtures/lifecycle-gaps` has no case without a step, so it would not show both totals. It is in the
reconciliation.

## Reconciliation (AC-5)

`test_variants_reconciliation.py`, over every page: `itsm-small` with its own times, cut to the hour and to the day,
`o2c-small`, `onboarding-small` and `lifecycle-gaps`. For each log:

- the grouping, ranking and case lists (`reconcile`);
- each case's events exist, carry its case ID, and add up to the dataset's events, steps and other events by lifecycle value;
- three filtered rankings and their comparisons: two adjoining periods, the same with a last step, a first step against a
  last step;
- the clustering at 1, 2 and 3 steps, its lists, and for every member that is not first, a difference with as many changes
  as its distance.

Limit: a list is compared with the number beside it. Whether both are *right* rests on the hand-calculated fixtures and the
reference. The deliberate breaks show this: a tied last step decided by source order leaves every number equal to its list.

## Deliberate breaks

One edit in the tracked file, `make test` (API) or `make test-web` (web) alone, then the edit reversed and `git status`
clean. API runs on the tree of `91236e8`; web runs on the same commit (359 web tests then). None was committed. A run held at
most one break per engine; a break is attributed by the failing tests in its own engine's unit files, and integration
failures of the run are shared.

| Run | Break | Edit | Caught by (examples) |
| --- | --- | --- | --- |
| A | Ranking tie | `engine/grouping.py`: equal counts ordered by number, descending | `test_variants_grouping.py::test_names_are_ordered_by_their_utf8_bytes`, `::test_a_sequence_comes_before_the_longer_ones_that_begin_with_it`, `::test_the_checksum_is_pinned`; `test_variants_grouping_reference.py` |
| A | "Undetermined", direction 1: an explained variant called new | `engine/comparison.py`: no candidate is compatible | `test_variants_comparison.py::test_the_engine_gives_the_comparison_of_the_fixture`, `::test_the_same_process_exported_in_another_order_has_nothing_new`; `test_variants_comparison_reference.py` |
| A | Nearest representative | `engine/clustering.py`: the first representative in reach instead of the nearest | `test_variants_clustering.py::test_the_nearest_representative_is_chosen_before_the_first`; `test_variants_clusters_reference.py` |
| B | "Undetermined", direction 2: a new variant called undetermined | `engine/comparison.py`: every candidate is compatible | `test_variants_comparison.py::test_the_engine_gives_the_comparison_of_the_fixture`, `::test_random_logs_follow_the_record`; `test_variants_comparison_reference.py` |
| B | Limit on variants | `engine/clustering.py`: `+ 1` dropped from the smallest count | `test_variants_clustering.py::test_one_variant_more_than_a_thousand_leaves_the_rare_one_out`, `::test_the_smallest_count_that_meets_the_budget_is_used`; `test_variants_clusters_reference.py` |
| C | A tied last step | `filters.py`: only the last written step is read | `integration/test_variants.py::test_the_filter_fixture_gives_the_outcomes_worked_out_by_hand` and three comparison tests |
| D | Period boundary | `filters.py`: a case starting at `to` is inside (`>` for `>=`) | `...::test_the_filter_fixture_gives_the_outcomes_worked_out_by_hand`, `...::test_periods_are_exact_to_the_microsecond_and_two_spellings_share_one_result` |
| W1 | `common_unsure` counted in "occurs in both" | `ComparisonSentences.tsx` | `ComparisonStates.test.tsx`, 2 failed ("only unsure common variants") |
| W2 | "new" and "disappeared" although `reads_as_change` is false | `ComparisonSentences.tsx` | `ComparisonStates.test.tsx`, 6 failed ("says only in A and only in B") |
| W3 | Closing sentence of an empty side removed | `ComparisonSentences.tsx` | `ComparisonStates.test.tsx`, 4 failed ("A empty") |
| W4 | Step number after an addition, off by one | `clusters.ts` | `clusters.test.ts` ("numbers an addition ... by the first variant's steps") and `SimilarVariants.test.tsx`, 11 failed or more |

All caught. C and D are not in the pure engine: outcomes are decided by one SQL expression in `filters.py`, so only the
integration tests reach it.

## Accessibility

Evidence is the end-to-end suite (axe with WCAG 2.0, 2.1 and 2.2 A and AA, and no sideways scroll, at 1440, 390 and 320 px;
controls reached with Tab and activated with Enter or Space). Last passing run: the coordinator's on `c44519d`, 0 violations.

| Page | States audited |
| --- | --- |
| Dataset, variants section | none yet; with variants; refused request |
| Variant job | completed |
| Ranking | plain; step lists open; filtered; empty selection; unreadable address; load failed; deleted (404); left out (new) |
| Cases | borderline; load failed; of a comparison side; without a step (new) |
| One variant, case events | plain |
| Compare form, comparison | empty list; result; narrowed to New; unreadable address |
| Similar variants | at 1 step; at 2 steps with a group open; unreadable address |

**Added in T17's second round.** These states, on real data through the real API, are audited in `variants.spec.ts` as well. They
passed on `2833ea7` and on `c44519d`.

| State | Log | Asserted before the audit |
| --- | --- | --- |
| Comparison with undetermined variants | `variant-fixtures/comparisons`, 2 against 3 March | selected 5 and 6; 1 new (2 cases), 1 disappeared, 1 in both, 5 undetermined (5 cases) |
| Comparison with an empty side | the same, 3 against 4 March | selected 6 and 0; 5 variants (6 cases) only in A; the closing sentence |
| Comparison with unsure common variants | `variant-fixtures/common-by-order` | selected 3 and 3; 1 in both, 1 more unsure (1 case each) |
| Comparison with a 180-character activity name | written in the test | selected 2 and 2; 1 new, 1 disappeared, 1 in both |
| Clustering with a variant left out as long | the same log, one case of 201 steps | 2 of 3 take part; the link opens the list |
| Clustering with no groups, `too_few_variants` (one variant left alone) | written in the test, one variant | the reason; no Groups section |
| Clustering with no groups, `too_many_distinct` (all left out as rare) | written in the test, 1,001 distinct variants | 1,001 left out; the link opens the list, 50 shown |

The counts of the two fixtures are those of their `expected.json`; those of the written logs were counted by hand.

**Still not audited by axe** (component tests cover their words and roles only), because a real stack does not reach them on
demand:

| State | Why |
| --- | --- |
| A queued, running or failed variant job | the worker finishes these small jobs at once, and nothing in the API makes one fail |
| A comparison with variants not checked, at its step limit | needs 5,000,000 compared steps, or the stack restarted with another limit |
| The notices about a result of an earlier version | needs a second version of the code on one database |

So "every page and state" is proved for every page and for the states above that are listed as audited, not for these three.

## Findings

No product defect found.

| # | Class | Finding |
| --- | --- | --- |
| 1 | missing test | AC-11 (above). Fixed by `2f20fa2`; both halves passed on `242b9a8` |
| 2 | missing evidence | Some states had no axe audit. Seven more now have one and pass; three stay out (above, TB-26) |

## After the final review

The review (T19) found that the stated bound of a row was too small and that "No variant is new" could claim too much
([reviews](reviews.md), R-1 and R-2). `1b51a5f` adds the check that was missing:

| Test | What it proves | Shown to work |
| --- | --- | --- |
| `test_variants_reference.py::test_the_order_bound_holds_against_every_true_order` | On random logs with last-step and first-step filters, every order of every case is tried. No row is wrong by more than the side's order-dependent and borderline cases | It fails if no log needs the borderline cases, so the old bound cannot pass |
| `...::test_a_borderline_case_can_move_a_row_although_nothing_is_order_dependent` | The reviewer's example, by hand: 3 selected, 1 borderline, 0 order-dependent, and an error of 1 | The old bound says 0 |
| `test_variants.py`, the limit of 50 names | Refused as too long, in the address and in the body | Audit finding S-5 |
| `...::test_an_unknown_member_named_with_a_lone_surrogate_is_refused` | 422, not a 500 | The audit had suspected a 500 |
| `ComparisonStates.test.tsx`, "the largest error from order" and six rows of sentences | The page states the sum, links both parts, and softens "none" for the right side only | Written first, and failed before the fix |

QA tried two more deliberate breaks in this round. Both were caught and reversed.
