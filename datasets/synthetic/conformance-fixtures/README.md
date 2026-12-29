# Conformance fixtures

Small reference models, event logs and refused documents whose expected values were **worked out by
hand** from the text of ADR-0044, ADR-0045 and ADR-0046 (and ADR-0039 for what a step is), and
committed before any engine existed. They are the ground truth for the conformance engine (Phase
06). No program computed an expected value. Each folder's `README.md` gives the derivation in words
and quotes the rule that it applies.

The fixtures of the size of one expression (the folders with `size` in their names; ADR-0044,
amendment of 2026-12-25) came later: they were worked out by hand in the same way and committed
before the import had that limit. The size limit has no setting of its own: it is twice
`max_blocks`.

`expected.json` changes only with a reviewed change of the records. A disagreement is settled as
the [plan](../../../docs/engineering/ai-engineering/phase-06/plan.md), section 8, says: nobody
changes their own side to agree.

## The folders

There are 92 folders: 15 logs and 77 documents only. A folder is one of two kinds.

| Kind | Files |
| --- | --- |
| A log | `model.json` (a model document), `events.csv` (and in two folders a second log), `expected.json` with `model` and `runs`, `README.md` |
| A document only | `model.json` (the submitted body, which is not always a JSON value), `expected.json` with `limits` and either `refused` or `model`, `README.md` |

`model.json` is the body as it is submitted: its bytes count, its final line feed included. In
`refused-not-utf8` it holds the byte FF and is not a text file.
`events.csv` has the columns `case_id,activity,timestamp,lifecycle`. A **record number** is the
source position of an event: its place among the data rows of its file, from 1 (ADR-0014).

## Names of the expected values

The names are those of the [data model](../../../docs/engineering/ai-engineering/phase-06/data-and-api.md),
section 1. A name in the file stands for the column of that name.

### `limits`

The settings under which the document is read: `max_bytes`, `max_blocks`, `max_depth`,
`max_states`, and `max_field_length` (`PULSE_MAX_FIELD_LENGTH`). A log fixture has no `limits`: the
defaults apply (262144, 1000, 32, 10000, 4096).

### `refused`

The answer of ADR-0044: `rule`, `limit`, `exceeded`, `count`, `position`. A member that the answer
does not hold is `null`. `position` is a JSON Pointer; the empty string is the whole document.

### `model`

| Name | Meaning |
| --- | --- |
| `name`, `format_version`, `document`, `blocks`, `activities`, `states`, `shortest_run` | The columns of `reference_model`. `document` is the canonical document, as a JSON string |
| `letters` | In some fixtures: short names used in `transitions` and `state_list`. Not a value of the model |
| `built_states` | Each built state as an expression, numbered by its place from 0. State 0 is the whole model |
| `transitions` | `[from, activity, to]`: every transition of the built states. One fixture with 40 parallel transitions writes `transitions_from`, `transitions_to` and `transition_activities` instead |
| `state_list` | The states of the model: `beginning` (one sequence of activities that leads there), `built_states` (the built states that are this one state), `may_end` |
| `a_shortest_run` | One run of the length `shortest_run`. There can be others |

Three folders give the columns only: `budget-parallel` has the model of `parallel-three` and
`same-instant-rewritten` that of `itsm-incidents`, where the states are listed, and
`deviating-unlisted` has the sequence of A and B, listed in `accepted-blocks-at-limit`.

In the expressions, `r·s` is a sequence, `{x | y}` alternatives, `r*` any number of runs of `r`,
`[x ‖ y]` parts in parallel and `ε` the empty run; round brackets group a sequence under `*`. How an expression is written here, and the order
of the list, are notes for the reader: no rule gives built states an order.

### `runs`

One entry per computation: `events_file`, `budgets` (`check` and `alignment`, each with `per_form`
and `per_result`), and the result.

| Member | Holds |
| --- | --- |
| `result` | Every count column of `conformance_result`, the fitness sums `aligned_cases`, `alignment_cost`, `alignment_worst` included |
| `activities` | One row of `conformance_activity` each |
| `forms` | The columns of `conformance_form`. `steps` are activity numbers |
| `cases` | The columns of `conformance_case` |
| `deviations` | The rows of `conformance_deviation`: `case_id`, `place`, `kind`, `activity_number`, `event`, `before_event`, `after_event` |

**How the counts follow.** The folders derive forms, verdicts, alignments and budgets. The other
rows follow from those by the definitions of the data model, and are counted from the log and the
rows above them:

- a case takes `verdict`, `reason`, `limit_scope` and `may_be_incomplete` of its form, and
  `other_events` is the number of its events that are not steps;
- a deviating case has one deviation for each move of its form's alignment that is not
  synchronous, at that move's `place`;
- an activity's `steps` are its steps in the log, `extra` and `missing` the deviation rows that
  name it, `extra_cases` and `missing_cases` the cases with at least one such row;
- in `result`, each count of cases or forms counts those rows with that verdict, reason, scope or
  mark.

`points` and `size` on a form are **not stored columns**. They show the size that the alignment
budget takes. ADR-0046: "The unit is the **size** of a form: its points (ADR-0045) times the states
of the model."

Both fitness figures are given by their whole numbers: case fitness is `conforming` over
`conforming + deviating`, and alignment fitness is `1 − alignment_cost / alignment_worst` over
`aligned_cases`. With a denominator of 0 the figure does not exist.

**A later run of a budget fixture** holds only what differs from the first run in the forms:

- `result` is complete.
- `forms_that_differ` lists, by `number`, the `verdict`, `reason`, `limit_scope`,
  `may_be_incomplete`, `pairs`, `cost` and `not_listed` of each form whose values differ. A form
  that has a `cost` here has the alignment of the first run. Every other form is as in the first run.
- `cases` are not repeated: a case takes the values of its form.
- `deviation_cases` names the cases that have deviations in this run. Their rows are those of the
  first run.
- `activities`, where not repeated, differ from the first run only in `extra`, `missing`,
  `extra_cases` and `missing_cases`, which follow from those rows.

**`rewritten`** (in `same-instant-rewritten`) is the second log: its `events_file`, the members of
the first run that are equal (`same_as_first_run`), and its own `deviations`.

## Coverage

The first column is the list of the plan, section 8, then what the task specification adds.

| Item | Fixtures |
| --- | --- |
| Activity and sequence blocks | `itsm-incidents`, `onboarding-parallel`, `choice-after-a`, `activity-in-two-branches` |
| Choice | `choice-after-a`, `beginning-or-end`, `budget-two-orders`, `empty-run`, `names-and-canonical` |
| Parallel | `onboarding-parallel`, `parallel-three`, `activity-in-two-branches`, `empty-run` |
| Repeat | `itsm-incidents`, `onboarding-parallel`; of a block longer than one activity: `accepted-repeat-of-a-sequence` |
| Optional | `itsm-incidents`, `empty-run` |
| Normalisation, the empty run | `empty-run`, `names-and-canonical` |
| An activity in several blocks | `activity-in-two-branches`, `itsm-incidents` (Resolve) |
| Rule 1, `too_large` | `refused-too-large`, `accepted-bytes-at-limit` |
| Rule 2, `not_json` | `refused-not-json-cut-short`, `refused-not-json-two-values`, `refused-not-json-nan`, `refused-not-utf8` |
| Rule 3, `duplicate_member` | `refused-duplicate-member`, `refused-duplicate-escaped-name`, `refused-duplicate-inside-unknown-member`, `refused-duplicate-inside-unknown-block-member` |
| Rule 4, `wrong_shape` | `refused-top-not-object`, `refused-member-missing`, `refused-member-unknown`, `refused-version-text`, `refused-version-boolean`, `refused-block-two-kinds`, `refused-block-unknown-kind`, `refused-activity-not-string`, `refused-list-not-array`, `refused-block-not-object`, `refused-format-not-string`, `refused-name-not-string`, `refused-model-not-object`, `refused-repeat-not-object`, `refused-optional-not-object`, `refused-block-without-member` |
| Rule 5, `unsupported_format` | `refused-format-other`, `refused-version-two`, `refused-version-fraction`, `refused-version-exponent` |
| Rule 6, `invalid_name` | `refused-name-empty`, `refused-name-too-long`, `refused-name-nul`, `refused-activity-too-long`, `refused-activity-nul`, `refused-activity-surrogate`, `refused-name-surrogate`, `accepted-name-at-limit`, `accepted-activity-at-limit` |
| Rule 7, `too_many_blocks` | `refused-blocks-one-over`, `accepted-blocks-at-limit` |
| Rule 8, `too_deep`, a block past the limit | `refused-block-too-deep`, `refused-too-deep-in-two-places` |
| Rule 9, `empty_block` | `refused-empty-block`, `refused-empty-block-in-two-places` |
| Rule 10, `empty_repetition` | `refused-empty-repetition`, `refused-empty-repetition-in-two-places` |
| Rule 8, `too_deep`, found before parsing | `refused-nesting-before-parsing`, `refused-nesting-under-the-default-limit`, `refused-nesting-at-the-count-limit`, `accepted-brackets-in-a-name`, `accepted-blocks-at-limit` (a depth at the limit) |
| Rule 11, `too_many_states` | `refused-built-states`, `accepted-states-at-limit`, `refused-transitions`, `accepted-transitions-at-limit` |
| Rule 11 counts built states, not states | `refused-itsm-at-nine-built-states`, `accepted-itsm-at-ten-built-states` |
| Rule 11, the size of the model's own expression, before anything is read | `refused-size-of-own-expression`, `accepted-size-of-own-expression-at-limit` |
| Rule 11, the size of an expression that a reading gives | `refused-size-at-a-later-reading`, `refused-size-after-a-reading-one-over`, `accepted-size-after-a-reading-at-limit` |
| Rule 11, the size under the default limits (the document that the amendment names) | `refused-size-of-ten-branches` |
| An expression of exactly the size limit, and one of one more | the model's own: `accepted-size-of-own-expression-at-limit`, `refused-size-of-own-expression`; after a reading: `accepted-size-after-a-reading-at-limit`, `refused-size-after-a-reading-one-over` |
| Rule 11, which count is named when the size is one of them | the size first: `refused-size-before-built-states`, `refused-size-before-transitions`; an earlier reading passes another count: `refused-built-states-before-size` |
| A document that breaks two rules | `refused-too-large-and-not-json`, `refused-shape-before-format`, `refused-format-and-version`, `refused-blocks-before-empty`, `refused-empty-block-before-repetition` |
| A rule broken in two places | `refused-duplicate-in-two-places`, `refused-duplicate-outer-first`, `refused-shape-in-two-places`, `refused-shape-outer-first`, `refused-names-in-two-places`, `refused-too-deep-in-two-places`, `refused-empty-block-in-two-places`, `refused-empty-repetition-in-two-places` |
| The version written as text, as `1.0` | `refused-version-text`, `refused-version-fraction` |
| Nesting deeper than twice the depth limit plus one | `refused-nesting-under-the-default-limit` |
| The canonical document, with a quote, a backslash and control characters in names | `names-and-canonical` |
| States and shortest runs | every accepted document, and every log fixture but the three named under `model` above |
| One, several and no admissible order that fits | one: `activity-in-two-branches` (W2), `onboarding-parallel` (E4); several: `activity-in-two-branches` (W1), `parallel-three` (P1); none: `parallel-three` (P2, P3), `beginning-or-end` (G5) |
| Undetermined although no step is refused | `beginning-or-end` |
| Both marks | `choice-after-a`, `parallel-three`, `itsm-incidents` |
| Cases without a step; lifecycle events that are not steps | `steps-and-lifecycle`, `empty-run`, `empty-populations` |
| Unknown activities | `empty-run` (R4), `same-instant-rewritten` (J2, J3), `names-and-canonical` (M2) |
| Equal-cost alignments; where a missing step is placed | `choice-after-a`, `onboarding-parallel` (E1), `itsm-incidents` (I1), `activity-in-two-branches` (W3), `beginning-or-end` (G5) |
| Hand-counted pairs and sizes | the log fixtures |
| Each of the four budgets at a small value and above it | `budget-parallel`, `budget-two-orders` (both hold all four); `deviating-unlisted` (the alignment budget) |
| Both fitness figures | every log fixture |
| Fitness with an empty population | `empty-populations`, `deviating-unlisted` |
| The five worked examples of ADR-0045 | 1 and 2 in `itsm-incidents`, 3 in `onboarding-parallel`, 4 in `choice-after-a`, 5 in `parallel-three` |
| One log twice, with another order of its same-instant events | `same-instant-rewritten` |
| One instant written with two offsets; two instants one microsecond apart | `offsets-and-microseconds` |
