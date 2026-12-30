# Phase 07: data model and API contracts

- Status: **Approved at the design gate** (owner, 2026-12-29, [record](g1-decision.md)), part of the
  [design package](design-package.md).
- The rules behind every column: [ADR-0047](../../../adr/0047-organisational-measures-over-steps-and-recorded-places.md),
  [ADR-0048](../../../adr/0048-resource-names-pseudonymised-by-the-api.md),
  [ADR-0049](../../../adr/0049-sla-rules-are-declared-documents-and-breaches-are-derived.md) and
  [ADR-0050](../../../adr/0050-organisation-and-sla-results-are-two-stored-computations.md), all proposed. Where
  this document and a record differ, the record wins and the difference is a question for the architect.
- Values of limits and targets: [budgets](budgets.md).

## 1. Tables

Conventions, as in the conformance tables: UUID keys; text that is sorted or compared has collation `"C"`; counts
are `bigint` where they can count events and `integer` otherwise; every column is `NOT NULL` unless marked *null*. A
*record* is an event's `source_sequence`, which with the dataset names the event (ADR-0014). A *resource number* is
the number of a resource in one result (ADR-0047).

### One migration (revises `a3d8f1c6b2e9`)

**`organization_job`.** One request, of either kind.

| Column | Type | Note |
| --- | --- | --- |
| `id` | uuid, primary key | |
| `dataset_id` | uuid, foreign key to `dataset`, cascade | |
| `kind` | varchar(16), check | `organization` or `sla` |
| `rule_id`, `rule_checksum` | uuid, varchar(64), *null* | Set exactly when `kind` is `sla` (check). No foreign key: a failed job must not keep a rule from being deleted |
| `status`, `cache_key`, `dataset_fingerprint`, `algorithm`, `algorithm_version`, `config` | as `conformance_job` | |
| `attempts`, `lease_owner`, `lease_expires_at`, `error_code`, `error_detail`, `timings`, `created_at`, `enqueued_at`, `updated_at`, `started_at`, `finished_at` | as `conformance_job` | What `pulse.leasing` expects |

Unique on `cache_key` where `status <> 'failed'`. Index `(dataset_id, created_at)`. The result's ID is the UUIDv5 of
the cache key, so the job has no column for its outcome.

**`organization_result`.** One organisational analysis.

| Column | Type | Note |
| --- | --- | --- |
| `id` | uuid, primary key | UUIDv5 of `cache_key` |
| `dataset_id` | uuid, foreign key to `dataset`, cascade | |
| `cache_key` | varchar(64), unique | |
| `dataset_fingerprint`, `checksum` | varchar(64) | |
| `algorithm`, `algorithm_version`, `schema_version`, `config` | | `organization`, `1.0.0`, 1, the configuration of section 3 |
| `events`, `steps`, `attributed_steps` | bigint | The third: steps that name a resource |
| `other_events` | jsonb | Events that are not steps, by lifecycle value |
| `cases`, `cases_without_steps` | integer | |
| `cases_with_other_events` | integer | Cases with at least one event that is not a step |
| `cases_without_resource` | integer | Cases with a step and no step that names a resource |
| `cases_with_unattributed_step` | integer | Cases with at least one step that names no resource |
| `resources`, `pairs`, `handover_pairs` | integer | Resources; pairs of resources with a common case; ordered pairs with at least one handover |
| `handovers`, `same_resource`, `resource_not_recorded`, `order_not_recorded` | bigint | The four classes of neighbouring pairs |
| `cases_with_handover`, `cases_with_same_resource`, `cases_with_resource_not_recorded`, `cases_with_order_not_recorded` | integer | Cases with at least one pair of each class: the length of the list that each class opens |
| `cases_returning`, `cases_return_order_not_recorded`, `cases_not_returning` | integer | The three return classes |
| `library_versions`, `created_at` | jsonb, timestamptz | Not in the checksum |

- Checks: the four classes add up to `steps - (cases - cases_without_steps)`; the three return classes and
  `cases_without_resource` add up to `cases - cases_without_steps`; `attributed_steps <= steps`; no count of cases
  with a pair of a class is above the cases with a step, and none is 0 while its class is not.
- Index `(dataset_id, created_at, id)`.

**`organization_resource`.** Primary key `(result_id, number)`.

| Column | Type | Note |
| --- | --- | --- |
| `result_id` | uuid, foreign key to `organization_result`, cascade | |
| `number` | integer | From 1, in the order of ADR-0047: first appearance by case and time, a tie by name |
| `name` | text | As imported. **No index and no constraint on it** (RB-10, TB-40); the engine's invariant keeps names distinct |
| `steps` | bigint | |
| `cases` | integer | Cases with a step by it |
| `handovers_out`, `handovers_in` | bigint | |
| `partners` | integer | Resources with a common case |
| `cases_returned_to`, `cases_may_return_to` | integer | Recorded returns to it; returns whose order is not recorded |

**`organization_pair`.** Primary key `(result_id, a, b)`, with `a < b` (check). One row per pair of resources with a
common case.

| Column | Type | Note |
| --- | --- | --- |
| `a`, `b` | integer | Resource numbers |
| `handovers_ab`, `handovers_ba` | bigint | Handovers from `a` to `b`, and back |
| `handovers` | bigint | The sum of both directions, stored for the list's order |
| `cases` | integer | Cases in which both have a step; at least 1 |

Index `(result_id, handovers DESC, cases DESC, a, b)`: the list.

**`organization_case`.** Primary key `(result_id, case_id)`.

| Column | Type | Note |
| --- | --- | --- |
| `case_id` | text `"C"` | |
| `steps`, `attributed_steps` | integer | |
| `other_events` | integer | The case's events that are not steps |
| `resources` | integer[] | The numbers of the resources with a step in the case, ascending |
| `handovers`, `same_resource`, `resource_not_recorded`, `order_not_recorded` | integer | The case's neighbouring pairs by class. They add up to `steps - 1`, or 0 for a case without a step (check) |
| `returns` | varchar(20), *null*, check | `returns`, `order_not_recorded`, `none` or `no_resource`. Null exactly when `steps` is 0 |
| `returned_to`, `may_return_to` | integer[] | Resource numbers, ascending. The first is not empty exactly when `returns` is `returns` |

No further index. A narrowing by resource, by a class of pairs or by another column of this table reads the rows of
the result in key order and filters, under the statement timeout, as the unindexed narrowings of the conformance
lists do (TB-31). The benchmark times each one, and the [budgets](budgets.md), section 4, say what follows a miss.

**`organization_handover`.** Primary key `(result_id, case_id, place)`. One row per handover.

| Column | Type | Note |
| --- | --- | --- |
| `result_id`, `case_id` | foreign key to `organization_case`, cascade | |
| `place` | integer | The place of the first of the two steps in the case, from 1 |
| `from_number`, `to_number` | integer | Resource numbers; different (check). No foreign key, as in ADR-0040: the publishing transaction checks them |
| `from_record`, `to_record` | integer | The records of the two steps |

Index `(result_id, from_number, to_number, case_id, place)`: the handovers of a pair, and those that one resource
gives. Those that one resource receives are read in key order with a filter, without an index.

**`sla_rule`.** One imported rule. It belongs to no dataset.

| Column | Type | Note |
| --- | --- | --- |
| `id` | uuid, primary key | UUIDv5 of `checksum`, in a namespace of its own |
| `name` | text | 1 to 200 characters. A label: not in the checksum, fixed by the first import |
| `format_version` | integer, check `= 1` | |
| `document` | text | The canonical document of ADR-0049, byte for byte |
| `checksum` | varchar(64), unique | SHA-256 of `document` |
| `submitted_sha256` | varchar(64) | Of the body of the first import |
| `conditions`, `within_seconds` | integer | Copied from the document, for the list |
| `created_at` | timestamptz | |

Index `(created_at, id)`.

**`sla_result`.** One evaluation of a dataset under a rule.

| Column | Type | Note |
| --- | --- | --- |
| `id`, `dataset_id`, `cache_key`, `dataset_fingerprint`, `checksum`, `algorithm`, `algorithm_version`, `schema_version`, `config`, `library_versions`, `created_at` | as `organization_result` | `sla`, `1.0.0`, 1 |
| `rule_id` | uuid, foreign key to `sla_rule`, **restrict** | A rule with a result cannot be deleted |
| `rule_checksum` | varchar(64) | |
| `events`, `steps` | bigint | |
| `cases` | integer | |
| `no_start` | integer | |
| `not_applicable_other_value`, `not_applicable_not_recorded` | integer | |
| `met` | integer | |
| `breached_end_recorded`, `breached_end_not_recorded` | integer | |
| `open` | integer | |
| `undetermined_order` | integer | Cases to which the rule applies and whose verdict depends on an order |
| `undetermined_attribute` | integer | Cases of which the log does not record whether the rule applies. In no other count but `cases` |
| `changed_applicable`, `changed_not_applicable` | integer | Cases in which an attribute of a condition changes after the start (ADR-0049), among those to which the rule applies and among those to which it does not. A later event that records the attribute as a list or an object is a change; one that does not record it is none |

- Check: the nine counts above the last row add up to `cases`. In words: `no_start`, the two of `not_applicable`,
  `undetermined_attribute`, and the **applicable** cases, which are `met`, the two of `breached`, `open` and
  `undetermined_order`. `changed_applicable` is at most the applicable cases, `changed_not_applicable` at most the
  two of `not_applicable`.
- Indexes `(dataset_id, created_at, id)` and `(rule_id)`.

**`sla_case`.** Primary key `(result_id, case_id)`.

| Column | Type | Note |
| --- | --- | --- |
| `case_id` | text `"C"` | |
| `verdict` | varchar(16), check | `met`, `breached`, `open`, `undetermined`, `not_applicable`, `no_start` |
| `detail` | varchar(24), *null*, check | `end_recorded` or `end_not_recorded` for `breached`; `order` or `attribute` for `undetermined`; `other_value` or `attribute_not_recorded` for `not_applicable`; null otherwise |
| `start_record`, `start_us` | integer, bigint, *null* | The first step of the start activity. Null exactly when `verdict` is `no_start` |
| `end_record`, `end_us`, `elapsed_us` | integer, bigint, bigint, *null* | Set together, exactly when a later end decided the verdict: `met` without an end at the start's instant, and `breached` with `end_recorded` |
| `last_record` | integer, *null* | The event with the case's latest timestamp, the one of lowest source position if several. Set exactly for `breached` with `end_not_recorded` |
| `end_at_start_instant` | boolean | A step of the end activity shares the instant of the start. The page of the case says so; no total counts it. **A fact of the events, set for every case with a start, whatever its verdict:** also true for `not_applicable` and for `undetermined` with `attribute`; false for `no_start`. So a constraint on the end columns reads this column and not the verdict alone: `end_record` is set exactly for `breached` with `end_recorded` and for `met` with this column false (ADR-0049, "Made exact after the design gate") |
| `attribute_changed` | boolean | True only for a case that is applicable or `not_applicable` (ADR-0049) |

Index `(result_id, verdict, case_id)`.

Triggers `<table>_immutable` refuse every `UPDATE` of the eight tables that are not the job, through one function.
Everything but a rule hangs from the dataset by `ON DELETE CASCADE`.

### Migration rules

- **Additive only, and one.** It creates nine tables, their indexes, one function and eight triggers. It alters and
  drops nothing that exists and needs no backfill. Its `downgrade` drops exactly what it created. A second migration
  is an owner decision.
- Written by hand by T4. **Rehearsed once,** by the coordinator at gate B with `make migration-rehearsal` (one
  approval): up, back and up on a database of its own.
- `test_migrations.py` checks the head, drift and a full downgrade and upgrade; T4 adds an upgrade from the previous
  head with data in it, and tests every check constraint and trigger directly, because the drift check sees neither.
- The shared development database gets it when the owner runs `make up` in their first sitting, after gate B and
  after a backup ([plan](plan.md), section 6). Going back to older code needs the downgrade first (ADR-0011).

## 2. What Event Log Management gains

Two functions in `apps/api/src/pulse/modules/event_logs/service.py`, both in `__all__`, both synchronous reads in the
caller's `REPEATABLE READ` snapshot, built like `read_trace_events`. Nothing else in that module changes.

| Function | Columns |
| --- | --- |
| `read_resource_events(connection, dataset_id)` | Those of `read_trace_events`, and `resource` (text or null) |
| `read_attribute_events(connection, dataset_id, attributes)` | Those of `read_trace_events`, and for each of at most four attribute names its text and whether the event records it. A text is itself; a number or a boolean is read in PostgreSQL's text form, so `1` is `1`, `1.0` is `1.0` and a boolean is `true` or `false`. **A list or an object is recorded and has no text** (null), so the engine reads it as another value; an absent attribute is not recorded. The names reach SQL as parameters. **The attributes are asked for in the order of the rule's conditions,** which is that of the canonical document (byte order of the attribute names), and the pipeline hands them to the engine as the columns `value_0` and `recorded_0` for the first condition, `value_1` and `recorded_1` for the second, and so on; the order of the submitted file plays no part. **This function is where the rule on typed values lives:** T4 tests it by name on T1's JSON fixture, through the import |

## 3. Identity

| Thing | Rule |
| --- | --- |
| Rule checksum | SHA-256 of the canonical document of ADR-0049: keys sorted, no whitespace, UTF-8, the name left out, conditions by attribute name and values in UTF-8 byte order |
| Rule ID | UUIDv5 of the checksum, namespace of SLA rules |
| Cache key of an analysis | SHA-256 of the canonical JSON of `dataset` (fingerprint), `algorithm` (`organization`), `algorithm_version`, `schema_version` and `config` |
| Its `config` | `{"missing_resource":"counted","numbering":"first_appearance","places":"recorded_in_every_order","returns":"three_instants","steps":"completed_activities"}` |
| Cache key of an evaluation | The same members, with `algorithm` `sla`, and `rule` (its checksum) |
| Its `config` | `{"applies":"attributes_of_the_start","clock":"wall_clock_utc","end":"first_after_start","open":"events_of_the_case","orders":"all_admissible_orders","start":"first","steps":"completed_activities"}` |
| Result ID | UUIDv5 of the cache key, one namespace per kind |
| Result checksum | SHA-256 of the canonical JSON of the configuration, the versions, every count column of the result row and a digest of each table below it, by the method of ADR-0040, rows in primary-key order. **For an evaluation also `rule_checksum`,** the one other column of its row that is content: it stands in place of the rule's ID, as `model_checksum` does in a conformance result. **Each table is digested as it is stored:** the names of the resources are in it through `organization_resource`, and pairs, cases and handovers hold resource numbers; an event is in it by its record. Left out: IDs, `cache_key`, `dataset_fingerprint`, `created_at`, `library_versions` (ADR-0050, "Made exact after the design gate") |

No limit is part of an identity: each one only refuses (ADR-0046's rule). The pseudonym key is in no identity and in
no stored row.

**What is equal when.**

| Compared | Equal |
| --- | --- |
| Two computations of one dataset | Everything, and the checksum |
| One log imported as CSV, JSON and XES: its analysis | Everything but the IDs and the fingerprint, and the checksum. The analysis reads no attribute. The numbers of the resources follow the case ID, the instant and the name, so they are the same in the three imports; the records are the same because the three files hold the events in one order |
| The same: its evaluation under one rule | The same, **where the attributes of the rule's conditions have one text form in the three files,** as in the files that the generator writes, which hold every value as text. Where a JSON or XES file records a number or a boolean whose text form is not the CSV file's text (`1.0` for `1`, `true` for `True`), the rule can apply to other cases, and the totals, the rows and the checksum differ |
| The same log written with another order of its same-instant events | Every count, and the tables of resources, pairs and cases, row for row; of each handover row its case, place and resources; of each SLA row everything but its records. **Not** the records, which are positions in the file, and so not the checksum |

## 4. API

Paths are under `/api/v1`. All are new; no existing path, schema or member changes. With
`PULSE_RESOURCE_NAMES=pseudonymised` the *values* of existing `resource` members change (ADR-0048).

### Shapes

| Schema | Fields |
| --- | --- |
| `Presentation` | `resource_names`: `recorded` or `pseudonymised` |
| `ResourceRef` | `number`, `label`: the recorded name, or its pseudonym |
| `OrganizationJob` | `id`, `kind`, `status`, `dataset_id`, `rule_id`, `outcome_id`, `config`, `algorithm`, `algorithm_version`, `attempts`, `error` (`code`, `detail`), `timings`, `created_at`, `started_at`, `finished_at` |
| `OrganizationResultSummary` | `id`, `dataset_id`, `algorithm`, `algorithm_version`, `current`, `cases`, `cases_with_steps`, `resources`, `handovers`, `order_not_recorded`, `cases_returning`, `created_at` |
| `OrganizationResult` | the summary, and `schema_version`, `config` (typed), `events`, `steps`, `attributed_steps`, `other_events` (`lifecycle`, `events`), `cases_with_other_events`, `cases_without_steps`, `cases_without_resource`, `cases_with_unattributed_step`, `pairs`, `handover_pairs`, `neighbouring`, `returns`, `dataset_fingerprint`, `checksum`, `library_versions` |
| `neighbouring` | `pairs` (the sum of the four classes); `handovers`, `same_resource`, `resource_not_recorded` and `order_not_recorded`, each with `pairs` and `cases` (the cases that hold at least one pair of the class); `at_least` and `at_most`, the two bounds of the handovers: `handovers`, and `handovers` plus `order_not_recorded` |
| `returns` | `returning`, `order_not_recorded`, `none`, `no_resource`: cases |
| `OrganizationResource` | `resource` (`ResourceRef`), `steps`, `cases`, `handovers_out`, `handovers_in`, `partners`, `cases_returned_to`, `cases_may_return_to` |
| `OrganizationPair` | `a`, `b` (`ResourceRef`), `handovers_ab`, `handovers_ba`, `cases` |
| `OrganizationCase` | `case_id`, `steps`, `attributed_steps`, `other_events`, `resources` (how many), `first_resources` (up to 10 `ResourceRef`, by number), `handovers`, `same_resource`, `resource_not_recorded`, `order_not_recorded`, `returns`, `returned_to` and `may_return_to` (each `count` and up to 10 `ResourceRef`) |
| `Handover` | `case_id`, `place`, `from`, `to` (`ResourceRef`), `from_record`, `to_record` |
| `SlaRuleSummary` | `id`, `name`, `format_version`, `conditions`, `within_seconds`, `checksum`, `created_at` |
| `SlaRule` | the summary, and `rule` (the members `applies_to`, `start`, `end` of the canonical document), `submitted_sha256`, `results`, `live_jobs`, `deletable` |
| `SlaResultSummary` | `id`, `dataset_id`, `rule` (`id`, `name`), `algorithm`, `algorithm_version`, `current`, `cases`, `applicable`, `met`, `breached`, `breached_end_not_recorded`, `open`, `undetermined_order`, `undetermined_attribute`, `created_at`. **`applicable` is `met` plus `breached` plus `open` plus `undetermined_order`**; `breached` is the sum of its two columns. The breaches without a recorded end are counted wherever the breaches are, and the two kinds of undetermined are never one number (ADR-0049) |
| `SlaResult` | the summary, and `schema_version`, `config` (typed), `rule_checksum`, `within_seconds`, `events`, `steps`, `no_start`, `not_applicable` (`other_value`, `attribute_not_recorded`), `breached_by` (`end_recorded`, `end_not_recorded`), `compliance`, `changed` (`applicable`, `not_applicable`), `dataset_fingerprint`, `checksum`, `library_versions` |
| `compliance` | `met`, `decided` (met plus breached), `applicable`, `at_least` (met), `at_most` (met plus open plus `undetermined_order`), `may_belong` (`undetermined_attribute`: in neither end and not in `applicable`). No ratio is sent. `decided` 0 means that there is no figure |
| `SlaCase` | `case_id`, `verdict`, `detail`, `start_record`, `started_at`, `end_record`, `ended_at`, `elapsed_us`, `last_record`, `end_at_start_instant`, `attribute_changed` |

Every list is `items` and `next_cursor`. A figure is two whole numbers; the API sends no share, ratio or percentage.

### Operations

| Method and path | Answer | Task |
| --- | --- | --- |
| `GET /presentation` | `Presentation` | T2 |
| `POST /datasets/{id}/organization` | No body. 202 with `OrganizationJob` and `Location`, or 200 with the job of the stored result | T4 |
| `GET /datasets/{id}/organization` | `OrganizationResultSummary`, newest first, paged | T4 |
| `GET /organization-jobs/{id}` | `OrganizationJob`, of either kind, with `outcome_id` once completed | T4 |
| `GET /organization-results/{id}` | `OrganizationResult` | T4 |
| `GET /organization-results/{id}/resources` | `OrganizationResource`, by steps, most first, then number; paged. `number` keeps exactly that resource: one row, or none | T4 |
| `GET /organization-results/{id}/pairs` | `OrganizationPair` in the order of the index; paged. `resource` keeps the pairs of that resource; `handovers=true` those with a handover | T4 |
| `GET /organization-results/{id}/cases` | `OrganizationCase`, by case ID, paged. Parameters, combined with *and*: `case_id`; `returns` (`returns`, `order_not_recorded`, `none`, `no_resource`, `without_steps`); `resource`; `with` (a second resource, only with `resource`); `returned_to`; `may_return_to`; `pair_class` (`handover`, `same_resource`, `resource_not_recorded`, `order_not_recorded`: the cases that hold at least one pair of that class); `unattributed_step=true` (a step that names no resource); `other_events=true` (an event that is not a step) | T4 |
| `GET /organization-results/{id}/handovers` | `Handover`, paged. Exactly one of four narrowings: `case_id` (by place); `from` with `to` (by case ID and place); `from` alone, what a resource gives (by receiver's number, case ID and place); `to` alone, what it receives (by case ID and place) | T4 |
| `POST /sla-rules` | The body is the document. 201 with `SlaRule` and `Location`; 200 with the stored rule when the same content exists | T4 |
| `GET /sla-rules` | `SlaRuleSummary`, newest first, paged | T4 |
| `GET /sla-rules/{id}` | `SlaRule` | T4 |
| `DELETE /sla-rules/{id}` | 204. 409 while a result or a live job names the rule | T4 |
| `POST /datasets/{id}/sla` | Body `{"rule_id": uuid}`; unknown members are refused. 202 with `OrganizationJob` and `Location`, or 200 with the job of the stored result | T4 |
| `GET /datasets/{id}/sla` | `SlaResultSummary`, newest first, paged | T4 |
| `GET /sla-results/{id}` | `SlaResult` | T4 |
| `GET /sla-results/{id}/cases` | `SlaCase`, by case ID, paged. Parameters, combined with *and*: `case_id`; `verdict`; `detail`; `applies` (`yes`: met, breached, open, or undetermined for an order; `no`: not applicable; `not_recorded`: undetermined for the attribute); `attribute_changed=true` | T4 |

A resource is always addressed by its number in a result, never by its name: no name stands in an address, a query
or a cursor. The events of a case come from the existing `GET /datasets/{id}/events?case_id=`.

### Every number of the interface, and where it comes from

Every figure of an analysis or an evaluation opens onto cases and events (ADR-0012, rule 2). "List" is what the
number opens. There are two kinds, and the page says which:

- **A count of cases, of handovers or of resources** opens a list of that length.
- **A count of steps, of events or of neighbouring pairs** opens the cases that hold them. Each row shows the case's
  own count, the number is the sum over the rows, and the number of rows is a stored count too.
- **One exception: the steps of one resource.** They open the cases of that resource, a list as long as the
  resource's stored count of cases. A row holds the steps of the case, not this resource's share of them, so the
  rows do not add up to the figure. The page says so above that list, and the events of a case show the share.
  Storing it would need a row per case and resource, which ADR-0050 leaves out. What stands in its place as proof:
  the steps of all resources add up to `attributed_steps`, on `itsm-tiny` and the fixtures the steps of each
  resource are the hand-written number, and the reconciliation counts them again in the events of its cases (AC-7).

| Page | Shown | Member | List |
| --- | --- | --- | --- |
| Dataset | Per analysis: resources, handovers, cases with a step | `OrganizationResultSummary` | The result |
| Dataset, one rule | Per evaluation: met, breached and those without a recorded end, open, undetermined for an order, of the applicable cases; the cases whose applicability is not recorded | `SlaResultSummary` | The result |
| Analysis | Cases; without a completed activity | `cases`, `cases_without_steps` | `cases`; `cases?returns=without_steps` |
| Analysis | Steps; steps that name a resource | `steps`, `attributed_steps` | `cases`: the sum of each row's steps, and of its attributed steps |
| Analysis | Steps that name no resource, and the cases that have one | `steps` less `attributed_steps`; `cases_with_unattributed_step` | `cases?unattributed_step=true`: that many rows, each with its steps less its attributed steps |
| Analysis | Events that are not steps, by lifecycle value, and the cases that have one | `other_events`, `cases_with_other_events` | `cases?other_events=true`: that many rows, each with its count |
| Analysis | The four classes of neighbouring pairs, each with its cases | `neighbouring`: for each class `pairs` and `cases` | `cases?pair_class=`: `cases` rows, each with its count of the class; `pairs` is their sum. For handovers also the list of pairs, whose handovers add up to the same number |
| Analysis | Cases that return, may return, do not; cases whose steps name no resource | `returns` | `cases?returns=` |
| Analysis, resources | Per resource: its cases | `OrganizationResource.cases` | `cases?resource=` |
| Analysis, resources | Per resource: its steps | `steps` | **The exception above.** `cases?resource=`, the same list as for its cases, of the length of `OrganizationResource.cases`. A row does not hold how many of the case's steps are this resource's; the page says so, and the case's events show them |
| Analysis, resources | Per resource: handovers it gives and receives | `handovers_out`, `handovers_in` | `handovers?from=`; `handovers?to=` |
| Analysis, resources | Per resource: cases that return to it, and that may | `cases_returned_to`, `cases_may_return_to` | `cases?returned_to=`; `cases?may_return_to=` |
| Analysis, pairs and matrix | Per pair: handovers each way; common cases | `handovers_ab`, `handovers_ba`, `cases` | `handovers?from=&to=`; `cases?resource=&with=` |
| One resource | The same as its row; the resources it shares a case with | `resources?number=`; `partners` | The same lists; `pairs?resource=` |
| Cases, one case | Per case: steps, steps with a resource, events that are not steps, resources, the four classes, the return class | `OrganizationCase` | `handovers?case_id=` for its handovers; the case's events for everything else |
| Handovers | Per handover: case, the two records | `Handover` | The case's events |
| Rules, one rule | Conditions, the limit, evaluations that use it | `SlaRuleSummary`, `SlaRule` | Not a figure of an analysis: `results` has no list in this phase and is text |
| Evaluation | Cases; without a start; not applicable, by detail | `cases`, `no_start`, `not_applicable` | `cases`; `cases?verdict=`, with `detail` |
| Evaluation | Cases the rule applies to; cases whose applicability is not recorded | `applicable`; `undetermined_attribute` | `cases?applies=yes`; `cases?applies=not_recorded` |
| Evaluation | Met; breached, by detail; open; undetermined for an order | `met`, `breached_by`, `open`, `undetermined_order` | `cases?verdict=`, with `detail` |
| Evaluation | Cases in which an attribute of the rule changes, on each side | `changed` | `cases?applies=yes&attribute_changed=true`; `cases?applies=no&attribute_changed=true` |
| Evaluation, cases | Per case: verdict, start, end or last record, elapsed time | `SlaCase` | The case's events |
| Job | Attempts, timings | `OrganizationJob` | |

**Text and not a link,** because each is a sum, a difference or a bound of numbers that open their own lists:

- the cases with a completed activity (`cases_with_steps`): the cases less those without one;
- **all events of the dataset** (`events`), in "What was counted": the steps plus the events that are not steps,
  each of which opens its cases;
- **the cases with a step that names a resource,** in "Returns": no member of its own, the sum of the three return
  classes `returning`, `order_not_recorded` and `none`, each of which opens its list. It equals `cases_with_steps`
  less `cases_without_resource`. It is the one number of this list that the page adds up itself; every other is
  sent;
- all neighbouring pairs together; the two bounds of the handovers;
- the decided cases; the two ends of the compliance range;
- **the cases with a completed start of an evaluation,** in "Counts and denominators" (made exact on 2026-12-30,
  as T5 built it; the list had left it out): no member of its own, the cases of the evaluation less those with no
  start, each of which opens its list. It is the second number that the page works out itself, a difference of
  two numbers that are sent.

- **Paging** is by cursor, scoped to the list and all its parameters (`pulse.pagination`), with the range and
  surrogate checks of the conformance lists. Resources, cases and handovers return 100 rows by default and at most
  500; pairs 50 and at most 100.
- **Bounded in bytes.** A page ends before the row that would take its JSON above 1,048,576 bytes, and holds at
  least one row; the next cursor continues there. The largest row is a case row: one case ID and at most 30 labels,
  in three lists of at most 10, each text at most `PULSE_MAX_FIELD_LENGTH` characters. That is 31 texts of 4,096
  characters, at most 761,856 bytes at the six bytes that an escaped character can take, so one row always fits and
  no answer is above the limit. The limit is a constant of the module, pinned by a test with names of the greatest
  length.
- Every list read runs under `PULSE_PROVENANCE_TIMEOUT_MS`.

### Errors

RFC 9457 problems from the existing handlers (ADR-0009). A detail holds rules, counts and limits, never a submitted
value, a resource name or a case ID.

| Status, code | When |
| --- | --- |
| 413 existing `body-too-large` | A rule longer than `PULSE_SLA_RULE_MAX_BYTES`, refused unread |
| 422 `sla-rule-not-valid` | Rules 2 to 11 of ADR-0049. The answer always has the four members `rule`, `limit`, `count` and `position`; a member that the rule does not have is null. It is the shape of `reference-model-not-valid` without `exceeded`. Which rule has which, and where its position points, is the table of ADR-0049, "Made exact after the design gate": a limit for `invalid_name`, `too_many_conditions`, `too_many_values` and `invalid_limit`; a count for the two `too_many` rules only; no position for `not_json`, `too_many_conditions` and `same_activity`. The position is a JSON Pointer through the format's own members and indexes. No member holds a submitted value: the number submitted as `within_seconds` is never sent back |
| 404 `sla-rule-not-found`, `organization-job-not-found`, `organization-result-not-found`, `sla-result-not-found`; existing `dataset-not-found` | |
| 409 `sla-rule-in-use` | A deletion while a result or a live job names the rule, with both counts. The deletion asks for the rule's lock without waiting, and answers 409 when a publication holds it (TB-45) |
| 422 existing `dataset-too-large` | Over the event limit, with the limit |
| 422 `invalid-organization-request`, `invalid-sla-request` | A body that is not the request; parameters that cannot be combined (`with` without `resource`; a list of handovers with none of `case_id`, `from` and `to`, or with `case_id` and one of the others; `detail` with a verdict that has none; `applies` with a verdict of another group). The message names the rule and no value |
| 422 `unknown-resource` | A resource number that the result does not have, in a narrowing |
| 503 existing `provenance-timeout`; 400 existing `invalid-cursor`, `cursor-mismatch`; 403 existing `demo-read-only`, `cross-origin-write` | |

Job failures use stable codes with fixed texts: `dataset_not_found`, `dataset_changed`, `too_many_events`,
`too_many_resources`, `too_many_resource_pairs`, `rule_not_found`, `algorithm_version_mismatch`,
`invariant_violation`, `checksum_mismatch`, `attempts_exhausted`, `internal_error`.

Stage names in a job's `timings`, pinned by the parity test. An analysis: `retrieval_ms`, `analysis_ms`,
`verification_ms`, `serialization_ms`, `persistence_ms`, `end_to_end_ms`. An evaluation: `retrieval_ms`, `rule_ms`,
`evaluation_ms`, `verification_ms`, `serialization_ms`, `persistence_ms`, `end_to_end_ms`. The tasks are
`pulse.organization.run` and `pulse.organization.reconcile`; the logger is `pulse.organization`.

### What demo mode refuses

`POST /datasets/{id}/organization`, `POST /sla-rules`, `DELETE /sla-rules/{id}` and `POST /datasets/{id}/sla`. The
central write guard refuses each with 403 `demo-read-only` before the body is read, and the test that enumerates
every state-changing operation covers them. Every `GET` is served.

## 5. Settings

| Setting | Default; ceiling | Part of an identity | Task |
| --- | --- | --- | --- |
| `PULSE_RESOURCE_NAMES` | `recorded`; the other value is `pseudonymised` | No | T2 |
| `PULSE_RESOURCE_PSEUDONYM_KEY` | None. At least 32 characters when the setting above is `pseudonymised`; otherwise not read. Read by the API process only | No | T2 |
| `PULSE_ORGANIZATION_MAX_EVENTS` | 1,000,000 | No | T4 |
| `PULSE_ORGANIZATION_MAX_RESOURCES` | 5,000; 50,000 | No | T4 |
| `PULSE_ORGANIZATION_MAX_PAIRS` | 100,000; 1,000,000 | No | T4 |
| `PULSE_ORGANIZATION_LEASE_SECONDS`, `PULSE_ORGANIZATION_MAX_ATTEMPTS` | 600, 3; attempts at most 10 | No | T4 |
| `PULSE_SLA_RULE_MAX_BYTES` | 16,384; 262,144 | No | T4 |

- The event limit, the lease and the attempts hold for both kinds of job, as the settings of `variants` do for
  three computations.
- Derived, without a setting: the pairs of resources summed over the cases may not pass 100 times the pairs limit
  (ADR-0050); a rule has at most 4 conditions of at most 50 values, and a limit of at most 315,360,000 seconds; a
  page has at most 1,048,576 bytes.
- The key is a secret. It is never logged, never part of an error, and its name is in `.env.example` without a
  value, under a comment that says what pseudonymisation does not cover and points to the threat model.
- **Only the API needs the key** (ADR-0048). The check that refuses to start without it stands where the API
  application is created, so the worker, the scheduler and the migration load their settings without it.
- A worker adds a setting to `config.py` and `.env.example`. The eight lines of `compose.yaml` are added once, by
  the coordinator with the owner's approval, in the owner's first sitting: seven in the environment that four
  services share, and the key's line under the `api` service alone. The key's line passes the value of the
  environment through and has no default, so no key stands in a committed file. Until then the containers run with
  the defaults.

## 6. Updating the generated contracts

`packages/contracts/openapi.json` and `packages/contracts/src/schema.d.ts` are generated, never edited.

1. **One owner at a time:** T2, then T4. T5 reads them and changes neither.
2. **Additions only.** The handoff shows `git diff --numstat` of `openapi.json` against the base and explains every
   removed line. A removed or changed existing member stops the task.
3. **They are regenerated by `make check`,** in its contracts step, and by nothing else that a worker can run:
   `make contracts` goes through `uv run` and cannot start in the sandbox (decision D13), and `make test` does not
   regenerate them. So a task that changes a response model runs `make check` in its turn; the run stops at the
   contracts step by design, with the regenerated files in the tree, and the worker commits them on their own.
   The step is reached only when every test before it has passed. T2 makes no further run: its web part follows
   with targeted tests, and the run that counts for gate A covers the whole ([plan](plan.md), section 5).
4. **Tests of displayed fields read real API responses:** the integration tests of T4 compare each named answer
   with a committed file under a new folder for this phase beside `apps/web/src/test/conformance/`, with what
   changes from run to run replaced by fixed values, and write a differing or a missing answer to a folder under
   `dist/`. A test whose file is missing fails; it never passes on nothing. The component tests of T5 read these
   files and nothing made up.
5. **So T4 needs three runs, in this order.** First a run that yields the answers: the committed files do not
   exist yet, so the comparing tests fail by design and write each answer; `make test` is enough for it, since
   `make check` would stop at the same tests and not reach its contracts step. T4 reads each answer against T1's
   expectations, copies it into the folder and commits. Then `make check`, which now passes its tests and stops at
   the contracts step; T4 commits the two regenerated files. Then `make check` once more, which has to end 0 and
   counts for gate B. They are runs 4, 5 and 6 of the [plan](plan.md), section 5.
