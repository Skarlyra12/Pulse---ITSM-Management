# Phase 06: data model and API contracts

- Status: **Approved at G1** (owner, 2026-12-24, [record](g1-decision.md)), part of the [plan](plan.md).
- Why each table exists, and every rule behind a column:
  [ADR-0044](../../../adr/0044-reference-models-are-declared-block-models.md),
  [ADR-0045](../../../adr/0045-conformance-verdicts-over-admissible-orders.md) and
  [ADR-0046](../../../adr/0046-conformance-results-per-form-with-budgets.md), all proposed. This document gives the
  columns, the migrations and the contracts. Where it and a record differ, the record wins and the difference is a
  question for the architect.
- Values of limits and budgets: [budgets](budgets.md).

## 1. Tables

Conventions, as in the variant tables: UUID keys; text that is sorted or compared has collation `"C"`; counts are
`bigint` where they can count events and `integer` otherwise. Every column is `NOT NULL` unless marked *null*. A
*source position* is an event's `source_sequence`, an `integer`, which with the dataset identifies the event
(ADR-0014).

### Migration 1: reference models (revises `b7d3f9a2c6e1`)

**`reference_model`.** One imported model. It belongs to no dataset.

| Column | Type | Note |
| --- | --- | --- |
| `id` | uuid, primary key | UUIDv5 of `checksum`, in a namespace of its own |
| `name` | text | 1 to 200 characters. A label: not in the checksum, and fixed by the first import |
| `format_version` | integer, check `= 1` | |
| `document` | text | The canonical document of ADR-0044, byte for byte. Text and not `jsonb`, because `jsonb` does not keep the bytes that the checksum is taken of |
| `checksum` | varchar(64), unique | SHA-256 of `document` |
| `submitted_sha256` | varchar(64) | Of the body of the first import, as it was sent |
| `blocks`, `activities`, `states`, `shortest_run` | integer | Counts of ADR-0044; `activities` are distinct names |
| `created_at` | timestamptz | |

- Index `(created_at, id)`: the paged list, newest first.
- Trigger `reference_model_immutable` refuses every `UPDATE`, through one function for all tables of this phase.
- A row leaves only by the API's `DELETE`, in local mode, and only while no result and no live job names it. The
  foreign key of migration 2 makes the first half true in the database.

### Migration 2: conformance results (revises migration 1)

**`conformance_job`.** One request for a check.

| Column | Type | Note |
| --- | --- | --- |
| `id` | uuid, primary key | |
| `dataset_id` | uuid, foreign key to `dataset`, cascade | |
| `model_id` | uuid | No foreign key: a failed job must not keep a model from being deleted. The service refuses a deletion while a job that is `pending` or `running` names the model |
| `model_checksum` | varchar(64) | What was requested |
| `status` | varchar(16), check | `pending`, `running`, `completed`, `failed` |
| `cache_key`, `dataset_fingerprint` | varchar(64) | |
| `algorithm`, `algorithm_version` | varchar(32) | What was requested. Another version in the worker fails the job |
| `config` | jsonb | The normalised configuration of ADR-0046, the four budgets included |
| `attempts`, `lease_owner`, `lease_expires_at`, `error_code`, `error_detail`, `timings`, `created_at`, `enqueued_at`, `updated_at`, `started_at`, `finished_at` | as `variant_job` | What `pulse.leasing` expects |

Unique on `cache_key` where `status <> 'failed'`. Index `(dataset_id, created_at)`. The job has no column for its
outcome: the result's ID is the UUIDv5 of the cache key.

**`conformance_result`.** One result.

| Column | Type | Note |
| --- | --- | --- |
| `id` | uuid, primary key | UUIDv5 of `cache_key` |
| `dataset_id` | uuid, foreign key to `dataset`, cascade | |
| `model_id` | uuid, foreign key to `reference_model`, **restrict** | A model with a result cannot be deleted |
| `cache_key` | varchar(64), unique | |
| `dataset_fingerprint`, `model_checksum`, `checksum` | varchar(64) | |
| `algorithm`, `algorithm_version` | varchar(32) | `conformance`, `1.0.0` |
| `schema_version` | integer | 1 |
| `config` | jsonb | Step rule, order rule, cost rule, rule among equal alignments, the four budgets |
| `events`, `steps` | bigint | |
| `other_events` | jsonb | Count by lifecycle value, as in a variant grouping |
| `cases`, `cases_without_steps`, `cases_with_other_events` | integer | The third: cases with at least one event that is not a step |
| `activities`, `activities_not_in_model`, `activities_not_in_log` | integer | All activities of the result; those of the log that the model does not name; those of the model without a step in the log |
| `forms` | integer | |
| `model_states`, `shortest_run` | integer | Copied from the model, so that a figure can be read without it |
| `conforming`, `deviating`, `deviating_may_be_incomplete` | integer | Cases. The third is part of the second |
| `undetermined_order`, `undetermined_limit_form`, `undetermined_limit_result` | integer | Cases, by reason and scope |
| `forms_conforming`, `forms_deviating`, `forms_deviating_may_be_incomplete`, `forms_undetermined_order`, `forms_undetermined_limit_form`, `forms_undetermined_limit_result` | integer | The same six counts for forms: what the links above the forms table show, and what a check budget left out |
| `check_pairs_used` | bigint | What the checks took from the result's budget |
| `not_listed_form`, `not_listed_result` | integer | Deviating cases whose deviations a budget left unlisted, by scope |
| `forms_not_listed_form`, `forms_not_listed_result` | integer | The same two counts for forms |
| `alignment_size_used` | bigint | What the alignments took from the result's budget |
| `aligned_cases` | integer | The population of alignment fitness: conforming cases plus deviating cases whose form was aligned |
| `alignment_cost`, `alignment_worst` | bigint | The two sums of alignment fitness over that population |
| `library_versions` | jsonb | Pulse, Python, Polars. Not in the checksum |
| `created_at` | timestamptz | Not in the checksum |

- Check: `conforming + deviating + undetermined_order + undetermined_limit_form + undetermined_limit_result +
  cases_without_steps = cases`; `deviating_may_be_incomplete <= deviating`; `not_listed_form + not_listed_result <=
  deviating`; the five form counts of the verdicts add up to `forms`, and the two other form counts stay within
  `forms_deviating` in the same way; `alignment_cost <= alignment_worst`.
- **Every number that a page shows is a column here, a sum or difference of two or three of these columns, or the
  length of a list.** The API counts no rows per request. Each count is checked against its rows before publication (ADR-0046) and by the reconciliation of AC-5.
- Indexes `(dataset_id, created_at, id)`, the dataset's list, and `(model_id)`, the foreign key and the model's count
  of results.
- Case fitness needs no column of its own: it is `conforming` over `conforming + deviating`.

**`conformance_activity`.** Primary key `(result_id, number)`; unique `(result_id, activity)`.

| Column | Type | Note |
| --- | --- | --- |
| `result_id` | uuid, foreign key to `conformance_result`, cascade | |
| `number` | integer | Place among the names of the log's steps and of the model, together, in UTF-8 byte order, from 1 |
| `activity` | text `"C"` | |
| `in_model` | boolean | |
| `steps` | bigint | Steps of this activity in the log. 0: only the model names it |
| `extra`, `missing` | bigint | Deviations of each kind that name it |
| `extra_cases`, `missing_cases` | integer | Cases with at least one such deviation |

**`conformance_form`.** Primary key `(result_id, number)`.

| Column | Type | Note |
| --- | --- | --- |
| `result_id` | uuid, foreign key to `conformance_result`, cascade | |
| `number` | integer | Place in form order (ADR-0046), from 1 |
| `steps` | integer[] | Activity numbers, instant by instant, and inside an instant in ascending number |
| `instants` | integer[] | The size of each instant, in order. Their sum is `step_count` |
| `step_count`, `cases` | integer | |
| `order_dependent` | boolean | More than one admissible order: some instant holds two different activities |
| `verdict` | varchar(16), check | `conforming`, `deviating`, `undetermined` |
| `reason` | varchar(8), *null*, check | `order` or `limit`. Set exactly when `verdict` is `undetermined` |
| `limit_scope` | varchar(8), *null*, check | `form` or `result`. Set exactly when `reason` is `limit` |
| `may_be_incomplete` | boolean, *null* | Set exactly when `verdict` is `deviating` |
| `pairs` | bigint, *null* | The reachable pairs of its check, the first one included. Set exactly when `order_dependent` and the check was completed; null for a form with one admissible order and for a form that a budget left unchecked (ADR-0046) |
| `cost` | integer, *null* | Set exactly when the form is deviating and was aligned. At least 1 |
| `move_kinds` | smallint[], *null* | The canonical alignment: 0 synchronous, 1 extra, 2 missing. Set with `cost` |
| `move_activities` | integer[], *null* | The activity number of each move. Same length as `move_kinds` |
| `not_listed` | varchar(8), *null*, check | `form` or `result`: the scope that left a deviating form without an alignment. Set exactly when it is deviating and `cost` is null |

Each "set exactly when" is a check constraint. No index beyond the key: a result has at most as many forms as cases,
its list is read in budget order (cases, most first, then number), and Phase 05 measured 2.3 ms for a read of
comparison rows by class without an index (ADR-0040). Nothing was measured on this table: the benchmark task times
its list, and an index is added only if the page target is missed, which is an owner decision.

**`conformance_case`.** Primary key `(result_id, case_id)`.

| Column | Type | Note |
| --- | --- | --- |
| `result_id` | uuid, foreign key to `conformance_result`, cascade | |
| `case_id` | text `"C"` | |
| `form_number` | integer, *null* | Null for a case without a step. Foreign key with `result_id` to `conformance_form`, cascade |
| `verdict` | varchar(16), *null* | A copy of the form's. Null exactly when `form_number` is null (check) |
| `reason`, `limit_scope` | varchar(8), *null* | Copies |
| `may_be_incomplete` | boolean, *null* | A copy |
| `other_events` | integer | The case's events that are not steps. The list behind "events that are not steps" is the cases with more than 0, as in a variant grouping |

- Index `(result_id, form_number, case_id)`: the cases of a form, and the foreign key.
- Index `(result_id, verdict, case_id)`: the lists by verdict. A list by reason or mark reads the rows of its
  verdict. The nearest measurement is Phase 05's: a filtered ranking page, which reads every case row of a grouping
  of 98,040 cases, took at most 79.3 ms at the median. Both indexes follow the pattern of `variant_case`; neither
  was measured on these tables, and the benchmark times both lists.
- The copies are checked against the form before publication. No row changes afterwards.
- A case's first and last time are not stored: the page reaches the case's events by its ID.

**`conformance_deviation`.** Primary key `(result_id, case_id, place)`.

| Column | Type | Note |
| --- | --- | --- |
| `result_id`, `case_id` | foreign key to `conformance_case`, cascade | |
| `place` | integer | The move's place among all moves of the canonical alignment of the case's form, synchronous ones included, from 1 (ADR-0046). It is the `place` of the same move in the form's alignment |
| `kind` | varchar(8), check | `extra` or `missing` |
| `activity_number` | integer | No foreign key, as in ADR-0040: the publishing transaction checks it |
| `event` | integer, *null* | The source position of the extra step. Set exactly when `kind` is `extra` (check) |
| `before_event`, `after_event` | integer, *null* | For a missing step: the source positions of the nearest moves before and after it that read a step. Null where there is none, and for an extra step |

Index `(result_id, activity_number, kind, case_id, place)`: the cases behind an activity's count.

Triggers `<table>_immutable` refuse every `UPDATE` of the five result tables. Everything hangs from the dataset by
`ON DELETE CASCADE`; each of those foreign keys is the start of an index, so a deletion never scans.

### Migration rules

- **Additive only.** The two migrations create tables, indexes, one function and triggers. They alter and drop
  nothing that exists and need no backfill. A foreign key to `dataset` takes a short lock on that table while it is
  created. Each `downgrade` drops exactly what it created.
- One head at all times: 2 revises 1. They are written by T9 and T10a, which never run at the same time.
- Each is rehearsed with `make migration-rehearsal` before its task is handed over: one approval, on a database of
  its own, up, back and up, with the earlier tables compared after each step.
- `test_migrations.py` checks the head, drift and a full downgrade and upgrade. As Phase 05 found, the drift check
  sees neither check constraints, nor the condition of a partial index, nor triggers. Each task tests those
  directly, and adds an upgrade from the previous head **with data in it**.
- **Going back to older code needs a downgrade first** (ADR-0011): with the newer build in place, a downgrade to
  `b7d3f9a2c6e1` removes the conformance tables, the models and their results, and nothing else.
- The development database gets both migrations at once, when the owner runs `make up` after T10a is merged
  (plan, section 10).

## 2. How the pieces read the data

- **The worker** reads the dataset's identity, the model row and `read_trace_events` in one `REPEATABLE READ`
  snapshot, builds the states from `document`, and stores everything in one transaction that renews the lease, locks
  the dataset and the model row `FOR KEY SHARE`, inserts the result, copies the five tables and completes the job.
- **A form** is `steps` cut by `instants`. **An alignment** is `move_kinds` with `move_activities`.
- **A case's deviations** are its rows of `conformance_deviation`. The form's alignment shows where they stand.
- **An event** is named by its source position. The pages show it as the "Record" that the events table already
  shows, and link to the case's events with the existing `GET /datasets/{id}/events?case_id=`. No event ID is
  computed or stored, and Event Log Management does not change.
- **Lists** are keyset pages under `PULSE_PROVENANCE_TIMEOUT_MS`. Nothing is computed per request except the
  outline of a model, which is its stored document.

## 3. Identity

| Thing | Rule |
| --- | --- |
| Model checksum | SHA-256 of the canonical document: `{"format":…,"model":…,"version":1}`, keys sorted, no whitespace, UTF-8, the name left out, and strings escaped exactly as ADR-0044 lists |
| Model ID | UUIDv5 of the checksum, namespace of reference models |
| Cache key of a result | SHA-256 of the canonical JSON of `dataset` (fingerprint), `model` (checksum), `algorithm`, `algorithm_version`, `schema_version` and `config` |
| `config` | `{"alignment":{"cost":"unit","order":"synchronous_extra_missing_then_bytes","per_form":1000000,"per_result":20000000},"check":{"per_form":100000,"per_result":10000000},"orders":"all_admissible_orders","steps":"completed_activities"}` with the values in force at the request |
| Result ID | UUIDv5 of the cache key, namespace of conformance results |
| Result checksum | SHA-256 of the canonical JSON of: the model's checksum, `config`, algorithm and versions, every count column of `conformance_result`, and a digest of each of the four tables below it by the method of ADR-0040 (column names, then every row in primary-key order). Events appear as source positions. Left out: the three IDs, `cache_key`, `dataset_fingerprint`, `created_at`, `library_versions` |

The budgets in a job's `config` are the requested ones: a worker with other settings computes what was asked.

**What is equal when, and what is not** (ADR-0046):

| Compared | Equal |
| --- | --- |
| Two computations of one dataset and model | Everything, and the checksum |
| One log imported as CSV, JSON and XES | Everything but the IDs and the fingerprint, and the checksum: the three files hold the same records in the same order |
| The same log written with another order of its same-instant events | Every count of `conformance_result`, and the tables of activities, forms and cases, row for row; of each deviation row its case, `place`, `kind` and activity. **Not** `event`, `before_event` and `after_event`, which are positions in the source file, and so not the checksum |

## 4. API

Paths are under `/api/v1`. All are new, and no existing path, schema or field changes.

### Shapes

| Schema | Fields |
| --- | --- |
| `ReferenceModelSummary` | `id`, `name`, `format_version`, `blocks`, `activities`, `states`, `shortest_run`, `checksum`, `created_at` |
| `ReferenceModel` | the summary, and `model` (the block of the canonical document, as JSON), `submitted_sha256`, `results` (how many stored results name it), `live_jobs`, `deletable` |
| `ConformanceJob` | `id`, `status`, `dataset_id`, `model_id`, `outcome_id`, `config`, `algorithm`, `algorithm_version`, `attempts`, `error` (`code`, `detail`), `timings`, `created_at`, `started_at`, `finished_at` |
| `ConformanceResultSummary` | `id`, `dataset_id`, `model` (`id`, `name`), `algorithm`, `algorithm_version`, `current`, `cases`, `cases_with_steps`, `conforming`, `deviating`, `deviating_may_be_incomplete`, `undetermined`, `undetermined_order`, `undetermined_limit`, `created_at`. The three numbers after `deviating` and `undetermined` were added on 2026-12-25 (review of the whole branch, R-1): the mark and the two reasons are counted wherever the cases are (ADR-0045). `deviating_may_be_incomplete` and `undetermined_order` are stored columns; `undetermined_limit` is the sum of the two limit columns; the cases that cannot be completed are `deviating` less `deviating_may_be_incomplete` |
| `ConformanceResult` | the summary, and `schema_version`, `config` (typed), `model_checksum`, `events`, `steps`, `other_events` (`lifecycle`, `events`), `cases_without_steps`, `cases_with_other_events`, `activities`, `activities_not_in_model`, `activities_not_in_log`, `forms`, `model_states`, `shortest_run`, `verdicts`, `case_fitness`, `alignment_fitness`, `budgets`, `dataset_fingerprint`, `checksum`, `library_versions` |
| `Count` | `cases`, `forms`: one stored number of each. Every count below has this shape |
| `verdicts` | `conforming`; `deviating`, with `may_be_incomplete` and `cannot_be_completed`; `undetermined`, with `order`, `limit_form` and `limit_result`. Each of the eight is a `Count`. Six are columns; `undetermined` is the sum of its three, and `cannot_be_completed` the difference of `deviating` and `may_be_incomplete` |
| `case_fitness` | `conforming`, `decided` (conforming plus deviating), `with_steps`, `at_least`, `at_most` (the range: conforming, and conforming plus undetermined), all cases. No ratio is sent. `decided` 0 means that there is no figure |
| `alignment_fitness` | `cost`, `worst`, `cases` (its population), `left_out` (`undetermined`, `not_listed`, both cases). No ratio is sent. `cases` 0 means that there is no figure |
| `budgets` | for `check`: `per_form`, `per_result`, `used`, and `left_out_form` and `left_out_result`, each a `Count`: the two `limit` counts of `verdicts`. For `alignment`: the same members, with the counts of deviating forms and cases that were not listed, by scope |
| `FormRef` | `number`, `step_count`, `instants`, `first_steps` (up to 30 activity names, in the order of `steps`), `cases` |
| `ConformanceForm` | `FormRef`, and `order_dependent`, `verdict`, `reason`, `limit_scope`, `may_be_incomplete`, `pairs`, `cost`, `not_listed` |
| `FormStep` | `place`, `instant` (its number in the form, from 1), `activity` |
| `AlignmentMove` | `place`, `kind` (`synchronous`, `extra`, `missing`), `activity`, `instant` (of the step it reads; null for a missing move) |
| `ConformanceActivity` | `number`, `activity`, `in_model`, `steps`, `extra`, `extra_cases`, `missing`, `missing_cases` |
| `ConformanceCase` | `case_id`, `form` (`FormRef` or null), `verdict`, `reason`, `limit_scope`, `may_be_incomplete`, `cost`, `not_listed`, `other_events` |
| `Deviation` | `place`, `kind`, `activity`, `record` (the source position of an extra step, else null), `before_record`, `after_record` |

Every list is `items` and `next_cursor`. `current` says whether the result comes from the version that this code
computes. A figure is always two whole numbers; the API sends no share, ratio or percentage.

### Reference models (T9)

| Method and path | Answer |
| --- | --- |
| `POST /reference-models` | The body is the document. 201 with `ReferenceModel` and `Location`; 200 with the stored model when the same content exists, under the name it was first given |
| `GET /reference-models` | `ReferenceModelSummary`, newest first, paged |
| `GET /reference-models/{id}` | `ReferenceModel` |
| `DELETE /reference-models/{id}` | 204. 409 while a result or a live job names the model |

### Checks and results (T10a)

| Method and path | Answer |
| --- | --- |
| `POST /datasets/{id}/conformance` | Body `{"model_id": uuid}`; unknown members are refused. 202 with `ConformanceJob` and `Location`, or 200 with the job of the stored result |
| `GET /datasets/{id}/conformance` | `ConformanceResultSummary`, newest first, paged |
| `GET /reference-models/{id}/conformance` | The same list, for a model |
| `GET /conformance-jobs/{id}` | `ConformanceJob`, with `outcome_id` once completed |
| `GET /conformance-results/{id}` | `ConformanceResult` |

### Lists and drill-downs (T10b)

| Method and path | Answer |
| --- | --- |
| `GET /conformance-results/{id}/activities` | `ConformanceActivity`, by number, paged. `deviating=true` keeps those with a deviation; `in_model=false` those of the log that the model does not name; `in_log=false` those of the model without a step |
| `GET /conformance-results/{id}/forms` | `ConformanceForm` in budget order, paged. Parameters, combined with *and*: `verdict`, `reason`, `limit_scope`, `may_be_incomplete`, `not_listed`, `order_dependent` |
| `GET /conformance-results/{id}/forms/{number}` | One `ConformanceForm` |
| `GET /conformance-results/{id}/forms/{number}/steps` | `FormStep`, paged |
| `GET /conformance-results/{id}/forms/{number}/alignment` | `AlignmentMove`, paged. 404 `alignment-not-available` when the form has none; the form says why |
| `GET /conformance-results/{id}/cases` | `ConformanceCase`, by case ID, paged. Parameters, combined with *and*: `case_id` (exactly that case: one row, or none), `verdict` (also `without_steps`), `reason`, `limit_scope`, `may_be_incomplete`, `not_listed`, `with_other_events`, `form`, and `activity` with `kind` (`extra` or `missing`), which reads the deviation rows |
| `GET /conformance-results/{id}/deviations?case_id=` | The `Deviation` rows of one case, by place, paged. Empty for a case that is not deviating or whose form was not aligned |

The events of a case come from the existing `GET /datasets/{id}/events?case_id=`.

### Every number of the interface, and where it comes from

Checked against the [interface](interface.md), page by page. "List" is what the number opens; its length is the
number.

| Page | Shown | Member | List |
| --- | --- | --- | --- |
| Dataset, and one model | Per stored result: conforming; deviating, with those that may be incomplete and those that cannot be completed; undetermined, with those whose order is not recorded and those not checked; of the cases with a completed activity | `ConformanceResultSummary` | The result |
| Models | Activities, blocks, states per model | `ReferenceModelSummary` | The model |
| One model | Activities, blocks, states, shortest run; results that use it | `ReferenceModel`: the four counts, `results` | The outline (`model`); `reference-models/{id}/conformance` |
| Result | Cases; with and without a completed activity | `cases`, `cases_with_steps`, `cases_without_steps` | `cases`; `cases?verdict=without_steps` |
| Result | Conforming; deviating and its two marks; undetermined and its reasons | `verdicts.*.cases` | `cases` with `verdict`, `may_be_incomplete`, `reason`, `limit_scope` |
| Result | Case fitness and its range; alignment fitness; what each leaves out | `case_fitness`, `alignment_fitness` | The lists of the row above; `cases?not_listed=` |
| Result | Events that are not steps, by lifecycle value, and the cases that have them | `other_events`, `cases_with_other_events` | `cases?with_other_events=true`, then the case's events |
| Result | Activities the model does not name; activities the log never has | `activities_not_in_model`, `activities_not_in_log` | `activities?in_model=false`; `activities?in_log=false` |
| Result | A budget that was reached: its value, forms and cases left out, by scope | `budgets` | `forms` and `cases` with `reason=limit` and `limit_scope`, or with `not_listed` |
| Result | The number of forms on each link above the forms table | `verdicts.*.forms`, `forms` | `forms` with the same parameters |
| Result, forms table | Per form: cases, deviations | `ConformanceForm.cases`, `cost` | `cases?form=`; the form's alignment |
| One form | Cases; pairs of its check; changes; the budget in a sentence | `cases`, `pairs`, `cost`; `budgets` of the result | `cases?form=`; `forms/{number}/alignment` |
| Activities | Steps; extra and missing deviations and their cases | `ConformanceActivity` | `cases?activity=&kind=`, then each case's deviations |
| Cases | Per case: deviations | `ConformanceCase.cost` | `deviations?case_id=` |
| One case | Verdict, form, events that are not steps; each deviation with its records | `cases?case_id=`; `Deviation` | The form; the case's events |
| Job | Attempts, timings | `ConformanceJob` | |

Two numbers are shown without a list of their own and are not counts of cases or forms: the steps of an activity
(its events are reached through the cases) and the sums behind alignment fitness (each case's cost is on its row).

- **Paging** is by cursor, scoped to the list and all of its parameters (`pulse.pagination`), with the range and
  surrogate checks of the variant lists. Lists of forms return 50 by default and at most 100, because a row can carry
  30 names; lists of cases, activities, steps, moves and deviations 100 and at most 500.
- **Lists are cut openly.** `first_steps` always comes with `step_count`.
- Pages are bounded in rows and time, not in bytes: these lists join the scope of TB-22.

### Errors

RFC 9457 problems from the existing handlers (ADR-0009). A detail holds rules, counts and limits, never a submitted
value.

| Status, code | When |
| --- | --- |
| 413 existing `body-too-large` | Rule 1 of ADR-0044: the route's body limit is `PULSE_REFERENCE_MODEL_MAX_BYTES`, enforced by the platform before the body is read. This answer is the platform's and has no `rule` member |
| 422 `reference-model-not-valid` | Rules 2 to 11, in the order and with the one early check that ADR-0044 fixes. Extensions: `rule` (the rule's name); `limit` for rules 6, 7, 8 and 11; `exceeded` for rule 11, `state_size`, `built_states` or `transitions`, which says whose limit `limit` is (`state_size` since ADR-0044's amendment of 2026-12-25; its limit is twice the block limit and has no setting); `count` for rule 7; and `position` for rules 3, 4, 5, 6, 9 and 10, and for rule 8 when a block is too deep: a JSON Pointer to the value that breaks the rule, the first in document order, **cut back to the last value reached through the format's own members**. So for a repeated, missing or unknown member it is the object that holds it, and for anything inside an unknown member it is the object that holds that member: no submitted member name is ever in it. An extension that a rule does not have is null |
| 404 `reference-model-not-found`, `conformance-job-not-found`, `conformance-result-not-found`, `conformance-form-not-found`, `alignment-not-available`; existing `dataset-not-found` | |
| 409 `reference-model-in-use` | A deletion while a result or a live job names the model, with both counts |
| 422 existing `dataset-too-large` | Over the event limit, with the limit |
| 422 `invalid-conformance-request` | A body that is not `{"model_id": uuid}`; parameters that cannot be combined (`kind` without `activity`; `reason` with a verdict other than `undetermined`; `may_be_incomplete` or `not_listed` with a verdict other than `deviating`). The message names the rule and no value |
| 422 existing `unknown-activity` | `activity` names no activity of the result: the number of unknown names, as today |
| 503 existing `provenance-timeout` | Every read above runs under `PULSE_PROVENANCE_TIMEOUT_MS` |
| 400 existing `invalid-cursor`, `cursor-mismatch` | |
| 403 existing `demo-read-only`, `cross-origin-write` | The three writes, by the central write guard |

Job failures use stable codes: `dataset_not_found`, `dataset_changed`, `too_many_events`, `too_many_deviations` ("the
result would have more deviations than the limit of a check"), `model_not_found`, `algorithm_version_mismatch`,
`invariant_violation`, `checksum_mismatch` (a recomputed result differs from the stored one), `attempts_exhausted`,
`internal_error`. A failure text is fixed and holds no name and no case.

Stage names stored in a job's `timings`, pinned by the parity test: `retrieval_ms`, `model_ms`, `forms_ms`,
`checks_ms`, `alignments_ms`, `verification_ms`, `serialization_ms`, `persistence_ms`, `end_to_end_ms`. The tasks are
`pulse.conformance.run` and `pulse.conformance.reconcile`; the logger is `pulse.conformance`.

### What demo mode refuses

`POST /reference-models`, `DELETE /reference-models/{id}` and `POST /datasets/{id}/conformance` are writes. The
central write guard refuses each with 403 `demo-read-only` before the body is read, and the test that enumerates
every state-changing operation of the contract covers them. Every `GET` above is served. Seeding the demo with
models and results is Phase 10.

## 5. Settings

| Setting | Default; ceiling | Part of a result's identity | Task |
| --- | --- | --- | --- |
| `PULSE_REFERENCE_MODEL_MAX_BYTES` | 262,144; 1,048,576 | No | T9 |
| `PULSE_REFERENCE_MODEL_MAX_BLOCKS` | 1,000; 10,000 | No | T9 |
| `PULSE_REFERENCE_MODEL_MAX_DEPTH` | 32; 64 | No | T9 |
| `PULSE_REFERENCE_MODEL_MAX_STATES` | 10,000; 100,000 | No | T9 |
| `PULSE_CONFORMANCE_MAX_EVENTS` | 1,000,000 | No | T10a |
| `PULSE_CONFORMANCE_MAX_DEVIATION_ROWS` | 1,000,000; 10,000,000 | No | F4 of T17 |
| `PULSE_CONFORMANCE_LEASE_SECONDS`, `PULSE_CONFORMANCE_MAX_ATTEMPTS` | 600, 3; attempts at most 10 | No | T10a |
| `PULSE_CONFORMANCE_CHECK_PAIRS_PER_FORM` | 100,000; 10,000,000 | **Yes** | T10a |
| `PULSE_CONFORMANCE_CHECK_PAIRS_PER_RESULT` | 10,000,000; 100,000,000 | **Yes** | T10a |
| `PULSE_CONFORMANCE_ALIGNMENT_SIZE_PER_FORM` | 1,000,000; 100,000,000 | **Yes** | T10a |
| `PULSE_CONFORMANCE_ALIGNMENT_SIZE_PER_RESULT` | 20,000,000; 1,000,000,000 | **Yes** | T10a |

- `…_MAX_STATES` limits the built states of ADR-0044's construction. The limit on transitions, twenty times that
  value, is derived from it and is not a
  setting; nor is the limit on the size of one expression, twice `…_MAX_BLOCKS` (ADR-0044, amendment of
  2026-12-25). The length of a model's name (200) is a constant of the format; the length of an activity name is the
  existing `PULSE_MAX_FIELD_LENGTH`.
- A per-form budget above its per-result budget is refused when the settings are loaded.
- Each setting is added in the same commit to `config.py`, `.env.example` and `compose.yaml`.

## 6. Updating the generated contracts

`packages/contracts/openapi.json` and `packages/contracts/src/schema.d.ts` are generated, never edited.

1. **One owner at a time.** Only T9, T10a and T10b change them, one after the other.
2. `make check` regenerates both and stops if they differ from the commit. A task runs it after its last API
   change, commits the regenerated files in a commit of their own, and runs it again; the second run must pass.
3. **Additions only.** The handoff shows `git diff --numstat` of `openapi.json` against the base and explains every
   removed line. A removed or changed existing member stops the task.
4. The interface uses the generated types only. T12a and T12b change no contract; a missing field goes back to the
   coordinator.
5. **Tests of displayed fields read real API responses**, as in Phase 05: the integration tests of T9, T10a and T10b
   request the fixtures and compare each named answer with a committed file in a new folder for conformance beside
   `apps/web/src/test/variants/`, with everything that changes from run to run replaced by fixed values. On a
   difference the test fails and writes the new answer to a folder under `dist/`, for the engineer to review and
   copy. The component tests of T12a and T12b read these files and nothing made up.
