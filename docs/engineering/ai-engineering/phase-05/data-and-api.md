# Phase 05: data model and API contracts

- Status: **Approved** at G1, part of the [plan](plan.md).
- Why each table, index and relationship exists: [ADR-0040](../../../adr/0040-variant-results-three-stored-computations.md).
  This document gives the columns, the migrations and the contracts.

## 1. Tables

Conventions, as in the analytics tables: UUID keys; `*_us` is whole microseconds since the Unix
epoch, UTC, as `bigint`; text that is sorted or compared has collation `"C"`; counts are `bigint`
where they can count events, `integer` otherwise. Every column is `NOT NULL` unless marked *null*.

### Migration 1: `variant_grouping` (revises `aea8ee9ab06e`)

**`variant_job`.** One request for a computation.

| Column | Type | Note |
| --- | --- | --- |
| `id` | uuid, primary key | |
| `dataset_id` | uuid, foreign key to `dataset`, cascade | |
| `kind` | varchar(16), check | `grouping`, `comparison`, `clustering`. All three from the start, so later migrations do not alter this table |
| `grouping_id` | uuid, *null* | The input of a comparison or clustering. No foreign key (ADR-0040) |
| `status` | varchar(16), check | `pending`, `running`, `completed`, `failed` |
| `cache_key`, `dataset_fingerprint` | varchar(64) | |
| `algorithm`, `algorithm_version` | varchar(32) | What was requested. Another version in the worker fails the job |
| `config` | jsonb | The normalised input: configuration, filters, limits |
| `attempts`, `lease_owner`, `lease_expires_at`, `error_code`, `error_detail`, `timings`, `created_at`, `enqueued_at`, `updated_at`, `started_at`, `finished_at` | as `analytics_job` | What `pulse.leasing` expects |

Unique on `cache_key` where `status <> 'failed'`. Index on `(dataset_id, created_at)`. The job has no
column for its outcome: its ID is the UUIDv5 of the cache key.

**`variant_grouping`.** One result.

| Column | Type | Note |
| --- | --- | --- |
| `id` | uuid, primary key | UUIDv5 of `cache_key` |
| `dataset_id` | uuid, foreign key to `dataset`, cascade | |
| `cache_key` | varchar(64), unique | |
| `dataset_fingerprint`, `checksum` | varchar(64) | |
| `algorithm`, `algorithm_version` | varchar(32) | `variant-grouping` |
| `schema_version` | integer | |
| `config` | jsonb | `{"same_instant":"source_order","step_rule":"completed"}` |
| `events`, `steps` | bigint | |
| `other_events` | jsonb | Count by lifecycle value, for example `{"start": 120}` |
| `cases`, `cases_with_steps`, `cases_with_other_events`, `order_dependent_cases` | integer | |
| `variants`, `activities` | integer | |
| `library_versions` | jsonb | Pulse, Python, Polars. Not in the checksum |
| `created_at` | timestamptz | Not in the checksum |

Index on `(dataset_id, created_at, id)`.

**`variant_activity`.** Primary key `(grouping_id, number)`.

| Column | Type | Note |
| --- | --- | --- |
| `grouping_id` | uuid, foreign key to `variant_grouping`, cascade | |
| `number` | integer | Place among all activity names of the log, in UTF-8 byte order, from 1 |
| `activity` | text `"C"` | Unique with `grouping_id` |
| `steps`, `other_events` | bigint | An activity with `steps = 0` never completes |

**`variant`.** Primary key `(grouping_id, number)`, unique `(grouping_id, position)`.

| Column | Type | Note |
| --- | --- | --- |
| `grouping_id` | uuid, foreign key to `variant_grouping`, cascade | |
| `number` | integer | Place among all sequences in sorted order, from 1 |
| `position`, `rank` | integer | ADR-0039 |
| `tied` | boolean | |
| `cases`, `order_dependent_cases` | integer | |
| `step_count` | integer | |
| `first_activity`, `last_activity` | integer | For filters. They repeat the ends of `steps`, so that a filter does not have to read a long array |
| `steps` | integer[] | Activity numbers, in order |

**`variant_case`.** Primary key `(grouping_id, case_id)`, index `(grouping_id, variant_number, case_id)`.

| Column | Type | Note |
| --- | --- | --- |
| `grouping_id` | uuid, foreign key to `variant_grouping`, cascade | |
| `case_id` | text `"C"` | |
| `variant_number` | integer, *null* | Null for a case without a step. Foreign key with `grouping_id` to `variant`, cascade |
| `started_us`, `ended_us` | bigint | Earliest and latest event of any lifecycle. The end is only shown, so that a reader can find the case |
| `other_events` | integer | |
| `instants` | integer[], *null* | Sizes of the case's instants in order, whose sum is the step count. Set only for an order-dependent case, and therefore also its flag |

Triggers `<table>_immutable` refuse every `UPDATE` of the four result tables, through one function,
`pulse_reject_variant_update()`.

### Migration 2: `variant_comparison`

**`variant_comparison`.** `id`, `cache_key` (unique), `checksum`, `algorithm`, `algorithm_version`,
`schema_version`, `library_versions`, `created_at` as above, and:

| Column | Type | Note |
| --- | --- | --- |
| `grouping_id` | uuid, foreign key to `variant_grouping`, cascade | Index `(grouping_id, created_at, id)` |
| `filter_a`, `filter_b` | jsonb | The canonical filters of ADR-0041 |
| `max_steps`, `compared_steps` | bigint | The limit, and how much of it was used |
| `limit_reached` | boolean | |
| `totals` | jsonb | Per side: selected, borderline, without steps, out, order-dependent. Then both, neither, the variants and cases per class, and `common_unsure` |

**`variant_comparison_item`.** Primary key `(comparison_id, place)`, unique `(comparison_id, variant_number)`.

| Column | Type | Note |
| --- | --- | --- |
| `comparison_id` | uuid, foreign key to `variant_comparison`, cascade | |
| `place` | integer | The display order of ADR-0041, from 1 |
| `variant_number` | integer | No foreign key (ADR-0040) |
| `change` | varchar(16), check | `common`, `only_in_a`, `only_in_b`, `undetermined`, `not_checked` |
| `a_cases`, `b_cases`, `a_order_dependent`, `b_order_dependent` | integer | |
| `could_be` | integer, *null* | A variant number, set exactly when `change` is `undetermined` (check) |
| `unsure` | boolean | True only when `change` is `common` (check): common through unrecorded order alone |

### Migration 3: `variant_clustering`

**`variant_clustering`.** The common columns, `grouping_id` with its index as above, and:

| Column | Type | Note |
| --- | --- | --- |
| `max_variants`, `max_steps` | integer | The budgets |
| `min_cases` | integer | *m* of ADR-0042 |
| `unavailable` | varchar(32), *null*, check | `too_few_variants` or `too_many_distinct` |
| `scope` | jsonb | Variants and cases that take part, are too long, are too rare, or are left alone |

**`variant_cluster_member`.** Primary key `(clustering_id, max_edits, variant_number)`.

| Column | Type | Note |
| --- | --- | --- |
| `clustering_id` | uuid, foreign key to `variant_clustering`, cascade | |
| `max_edits` | smallint, check 1 to 3 | |
| `variant_number`, `representative` | integer | A representative names itself |
| `distance` | smallint, check `distance <= max_edits` | 0 exactly for a representative (check) |

### Migration rules

- **Additive only.** The three migrations create tables, indexes, one function and triggers. They alter and drop
  nothing that exists, and need no backfill. A foreign key to `dataset` takes a short lock on that table while it is
  created. Each `downgrade` drops exactly what it created.
- One head at all times: 2 revises 1, and 3 revises 2. They are written in that order by T6, T10 and T11, which never
  run at the same time.
- `test_migrations.py` already checks the head, drift between models and migrations, and a full downgrade and
  re-upgrade. **The drift check does not see everything:** as configured, it compares neither check constraints, nor the
  condition of a partial index, nor triggers. So each task tests those directly: every check refuses a wrong value, a
  request after a failed job creates a new job, and every trigger refuses an update. Each task also adds an upgrade from the previous head **with data in it**, and checks that the existing rows are
  unchanged.
- **Going back to older code needs a downgrade first.** An older build refuses to be ready on a newer schema
  (ADR-0011), and its own migration step stops at a revision that it does not know. With the newer build still in
  place: `docker compose run --rm migrate alembic downgrade aea8ee9ab06e`. This removes the variant tables and
  their results, and nothing else.
- Order of an upgrade: the migration first, then the API and the worker, as Compose already does. A job of a version the
  worker does not run fails with `algorithm_version_mismatch` and can be requested again.

## 2. How the pieces read the data

- **One definition of a filter's outcome.** The outcomes of ADR-0041 are one SQL expression over `variant_case` and
  `variant`. The ranking, every case list *and the worker's comparison* use it. The engine receives the outcomes; it
  does not decide them again.

  ```text
  start   = started_us in [from, to)
  first   = instants is null: first_activity in allowed           -> all or none
            otherwise: steps[1 : instants[1]] against allowed      -> all, some or none
  last    = the same with last_activity and the last instants[] steps
  outcome = out, without_steps, out, borderline, selected          (the order of ADR-0041)
  ```

- **A filtered ranking** groups the selected cases by variant and ranks them with window functions, per request.
  It is not stored. The unfiltered ranking reads `variant` by `position`.
- **Form of a case:** `steps` cut by `instants`; without `instants`, one step per instant (ADR-0039).
- **Comparison and clustering** read stored rows in a `REPEATABLE READ` snapshot, never events.

## 3. API

Paths are under `/api/v1`. All are new, and no existing path, schema or field changes.

### Shared shapes

| Schema | Content |
| --- | --- |
| `VariantStep` | `number`, `activity` |
| `VariantRef` | `number`, `position`, `cases` (of the whole grouping), `step_count`, `first_steps` (up to 30 activity names) |
| `CaseFilterInput` | `period` (`from`, `to`: RFC 3339 **with an offset**, either may be null), `starts_with`, `ends_with` (1 to 50 names each, or absent). Unknown members are refused |
| `CaseFilterView` | The normalised filter with times in ISO 8601 UTC, and `version` |
| `SideTotals` | `selected`, `borderline`, `without_steps`, `out`, `order_dependent` |

**Fields of the answers.** These names are the contract. T6, T10 and T11 add descriptions and types, not names.

| Schema | Fields |
| --- | --- |
| `VariantJob` | `id`, `kind`, `status`, `dataset_id`, `grouping_id`, `outcome_id`, `input` (`a` and `b` for a comparison, both budgets for a clustering, otherwise null), `algorithm`, `algorithm_version`, `attempts`, `error` (`code`, `detail`), `timings`, `created_at`, `started_at`, `finished_at` |
| `VariantGroupingSummary` | `id`, `dataset_id`, `algorithm`, `algorithm_version`, `current`, `variants`, `cases`, `cases_with_steps`, `created_at` |
| `VariantGrouping` | the summary, and `schema_version`, `config` (`step_rule`, `same_instant`), `events`, `steps`, `other_events` (`lifecycle`, `events`), `cases_with_other_events`, `order_dependent_cases`, `activities`, `activities_never_completed`, `dataset_fingerprint`, `checksum`, `library_versions` |
| `VariantActivity` | `number`, `activity`, `steps`, `other_events` |
| `VariantRankingPage` | `filter`, `totals` (`SideTotals`), `variants`, `variants_for_80_percent`, `items`, `next_cursor`. Each item: `variant` (`VariantRef`), `position`, `rank`, `tied`, `cases`, `order_dependent_cases`, all of the selection |
| `Variant` | `VariantRef`, and `rank`, `tied`, `order_dependent_cases`, `repeated` (`activity`, `times`), `cases_with_steps` (the denominator) |
| `VariantCase` | `case_id`, `variant_number`, `started_at`, `ended_at`, `other_events`, `order_dependent`, and `outcome` when a filter is given |
| `VariantComparisonSummary` | `id`, `grouping_id`, `a`, `b` (`CaseFilterView`), `created_at` |
| `VariantComparison` | the summary, and `totals_a`, `totals_b`, `both`, `neither`, `classes` (`change`, `variants`, `a_cases`, `b_cases`), `common_unsure` (`variants`, `a_cases`, `b_cases`: the part of `common` that is unsure), `reads_as_change`, `largest_share` (`cases`, `selected`), `max_steps`, `compared_steps`, `limit_reached`, `algorithm`, `algorithm_version`, `current`, `checksum`, `library_versions` |
| `VariantComparisonItem` | `place`, `variant` (`VariantRef`), `change`, `a_cases`, `b_cases`, `a_order_dependent`, `b_order_dependent`, `unsure`, `could_be` (`VariantRef` or null) |
| `VariantClusteringSummary` | `id`, `grouping_id`, `max_variants`, `max_steps`, `unavailable`, `created_at` |
| `VariantClustering` | the summary, and `min_cases`, `scope` (`taking_part`, `too_long`, `too_rare`, `alone`, each `variants` and `cases`), `algorithm`, `algorithm_version`, `current`, `checksum`, `library_versions` |
| `VariantCluster` | `representative` (`VariantRef`), `variants`, `cases`. The page: `max_edits`, `max_edits_between_members`, `clusters`, `items`, `next_cursor` |
| `VariantClusterMember` | `variant` (`VariantRef`), `representative` (number), `distance` |
| `VariantDifference` | `from`, `to` (`VariantRef`), `distance`, `changes` (`op`, `from_step`, `from_activity`, `to_step`, `to_activity`) |

Three details that the records leave to this contract (asked by T3):

- **`largest_share`:** the largest of all shares on either side of any row, compared as whole-number products. Among equal shares
  it is the first row in display order, and in that row side A.
- **`from_step` and `to_step`** count from 1. A step that is missing on one side is null there.
- **`scope` of an unavailable clustering:** nothing takes part, so `taking_part` is zero. A single variant that was left is counted under
  `alone` only.

Every other list is `items` and `next_cursor`. `current` says whether the result comes from the version that this
code computes. Filter parameters of a `GET`: `from`, `to` once each; `starts_with` and `ends_with` repeated, once per name.

- **Shares are never sent as percentages.** A row has its count, and the page has the total it belongs to.
- **Lists are cut openly.** `first_steps` always comes with `step_count`; the steps of one variant are paged.
- **Paging** is by cursor, scoped to the list and all of its parameters (`pulse.pagination`). Variant lists return 50 by
  default and at most 100, because a row can carry 30 names of 4,096 characters; case lists 100 and at most 500, like
  the lists of analytics.
- **Configuration is typed** in these schemas. This phase does not repeat TB-11.

### Grouping (T6; filters come with T10)

| Method and path | Answer |
| --- | --- |
| `POST /datasets/{id}/variants` | 202 with `VariantJob` and `Location`, or 200 when the result exists. No body: there is one configuration |
| `GET /datasets/{id}/variants` | `VariantGroupingSummary`, newest first, paged |
| `GET /variant-jobs/{id}` | `VariantJob`: kind, status, input, attempts, error, timings, `grouping_id`, and `outcome_id` once completed |
| `GET /variant-groupings/{id}` | `VariantGrouping`: identity, typed configuration, totals, other events by lifecycle value, library versions, checksum, and whether it is of the current version |
| `GET /variant-groupings/{id}/activities` | Every activity with its steps and other events, paged. `steps=0` is marked. The filter form uses it |
| `GET /variant-groupings/{id}/variants` | The ranking. T10 adds `from`, `to`, `starts_with`, `ends_with`. The answer repeats the normalised filter, and gives `SideTotals`, the number of variants, and the number that together cover 80% of the selected cases |
| `GET /variant-groupings/{id}/variants/{number}` | One variant, its counts, and its activities that repeat |
| `GET /variant-groupings/{id}/variants/{number}/steps` | Its steps, paged |
| `GET /variant-groupings/{id}/cases` | `case_id`, variant number, start, end, other events, `order_dependent`. Parameters combine with *and*: `variant`, `order_dependent`, `without_steps`, `with_other_events`; T10 adds the filter and `outcome` |

The events of a case come from the existing `GET /datasets/{id}/events?case_id=`.

### Comparison (T10)

| Method and path | Answer |
| --- | --- |
| `POST /variant-groupings/{id}/comparisons` | Body `{"a": CaseFilterInput, "b": CaseFilterInput}`. 202 with the job, or 200 |
| `GET /variant-groupings/{id}/comparisons` | Stored comparisons with both definitions, newest first, paged |
| `GET /variant-comparisons/{id}` | Definitions, totals of both sides, both, neither, variants per class, limit and use, identity and checksum; `reads_as_change`: whether "new" and "disappeared" are allowed (ADR-0041); and `largest_share`, the two whole numbers of the largest share on any row, for one scale of the bars |
| `GET /variant-comparisons/{id}/variants` | Items in display order, or of one `change`, or by `unsure` (`true` or `false`). Each has a `VariantRef`, the four counts, and `could_be` as a `VariantRef` |
| `GET /variant-comparisons/{id}/cases` | `side` = `a`, `b`, `both`, `neither`, or one of `borderline`, `without_steps`, `out` followed by `_a` or `_b`; with `variant` and `order_dependent` |

### Clusters (T11)

| Method and path | Answer |
| --- | --- |
| `POST /variant-groupings/{id}/clusterings` | No body: the budgets come from the settings. 202 with the job, or 200 |
| `GET /variant-groupings/{id}/clusterings` | Stored clusterings, newest first, paged |
| `GET /variant-clusterings/{id}` | Budgets, *m*, scope, or `unavailable` with its reason; identity and checksum |
| `GET /variant-clusterings/{id}/clusters?max_edits=1` | Representatives in ranking order with their numbers of variants and cases, and two fields for the guarantee: `max_edits` and `max_edits_between_members` (twice as many) |
| `GET /variant-clusterings/{id}/members?max_edits=1&representative=` | Members by distance, then position |
| `GET /variant-clusterings/{id}/excluded?reason=too_long` | The variants left out, for `too_long`, `too_rare` or `alone` |
| `GET /variant-groupings/{id}/variants/{number}/difference?from={number}` | The changes from one variant to another, in order: `op` (`keep`, `replace`, `remove`, `add`), the activity on each side, and its step number |

### Errors

RFC 9457 problems from the existing handlers (ADR-0009). A detail holds counts and limits, never a submitted
value. One known exception stays as it is: the location of a framework validation error names an unknown member of a
request body (TB-19).

| Status, code | When |
| --- | --- |
| 404 `variant-job-not-found`, `variant-grouping-not-found`, `variant-not-found`, `variant-comparison-not-found`, `variant-clustering-not-found`; existing `dataset-not-found` | |
| 422 existing `dataset-too-large` | Over the event limit, with the limit |
| 422 existing `unknown-activity` | A filter names activities without a step: their number |
| 422 `invalid-case-filter` | `from` is not before `to`; a time without an offset, with more than six fractional digits, or that does not exist (also second 60, 24:00, and a year outside 1 to 9999 in UTC); `outcome` without a filter |
| 422 `difference-too-long` | A variant has more steps than the clustering budget, with the limit |
| 409 `grouping-not-supported` | A comparison or clustering of a version this code does not read: request the grouping again |
| 503 existing `provenance-timeout` | Every read above runs under `PULSE_PROVENANCE_TIMEOUT_MS` |
| 400 existing `invalid-cursor`, `cursor-mismatch` | |
| 403 existing `demo-read-only` | Every `POST` in demo mode, by the central write guard |

Job failures use stable codes: `dataset_not_found`, `dataset_changed`, `too_many_events`, `grouping_not_found`,
`grouping_changed`, `algorithm_version_mismatch`, `attempts_exhausted`, `invariant_violation`, `internal_error`.

## 4. Settings

| Setting | Default | Task |
| --- | --- | --- |
| `PULSE_VARIANTS_MAX_EVENTS` | 1,000,000 | T6 |
| `PULSE_VARIANTS_LEASE_SECONDS`, `PULSE_VARIANTS_MAX_ATTEMPTS` | 600, 3 | T6 |
| `PULSE_VARIANTS_COMPARISON_MAX_STEPS` | 5,000,000 | T10 |
| `PULSE_VARIANTS_CLUSTER_MAX_VARIANTS`, `PULSE_VARIANTS_CLUSTER_MAX_STEPS` | 1,000, 200; not above 10,000 and 1,000 (added by T11) | T11 |

Each is added in the same commit to `config.py`, `.env.example` and `compose.yaml`. The last three are part of an
identity: changing one gives new results and leaves the old ones as they are.

## 5. Updating the generated contracts

`packages/contracts/openapi.json` and `packages/contracts/src/schema.d.ts` are generated, never edited.

1. **One owner at a time.** Only T6, T10 and T11 may change them, and they run one after another.
2. `make check` regenerates both files and stops if they differ from the commit. So a task runs it after its last API
   change, commits the regenerated files in a commit of their own, and runs it again. The second run must pass.
3. **Additions only.** The handoff shows `git diff --numstat` of `openapi.json` against the base, with an
   explanation of every removed line. A removed or changed existing member stops the task (GX).
4. The interface uses the generated types only. T13 to T15 change no contract; a missing field goes back to the
   coordinator.
5. **Tests of displayed fields read real API responses,** so that a field the API never fills is caught (TB-21). The integration
   tests of T6, T10 and T11 request the fixtures and compare each named answer with a committed file in
   `apps/web/src/test/variants/`, with everything that changes from run to run replaced by fixed values:
   IDs, the dataset's fingerprint, cursors, timings, the times of creation, start and finish, and library versions. On a difference the test fails and writes
   the new answer to `dist/variant-responses/`, for the engineer to review and copy. The component tests of T13 to T15 read
   these files and nothing made up.
