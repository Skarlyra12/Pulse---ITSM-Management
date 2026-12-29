# SLA fixtures

Small event logs and rule documents whose expected values were **worked out by hand** from
[ADR-0049](../../../docs/adr/0049-sla-rules-are-declared-documents-and-breaches-are-derived.md) (and ADR-0039 for
what a step is), before any engine existed (Phase 07). They are the ground truth for the rule reader and the
evaluation engine. No program computed an expected value. An `expected.json` changes only with a reviewed change of
the records.

## Values that the record leaves open

ADR-0049 does not fix every member of a refusal, nor one case of a changed attribute. T1 asked; the coordinator had
stopped, and its run told T1 to decide. **Each value that T1 chose says `Chosen by T1` in its `why`** (or, for the
change, also in the description), so that a later decision of the architect or the owner can find and change it.

| Open point | Chosen |
| --- | --- |
| A condition with an empty list of values | `wrong_shape` at the list |
| `limit` of `invalid_name` when no length was passed | The limit of the kind of name at the position, as ADR-0044 reads it |
| `count` of `too_large` | None |
| `too_many_conditions`, `too_many_values` | A limit and a count, no position, as ADR-0044 does for its count of blocks |
| `limit` of `invalid_limit` | 315,360,000, for too small, too large and a fraction |
| Position of `duplicate_condition` | The second occurrence of the repeated text |
| Position of `same_activity` | `/end/activity` |
| A later event records a condition's attribute as a list or an object | No change: it has no text form |

## The files

A log folder holds `expected.json`, one or more rule documents, and `events.csv` with the columns of
[`itsm-tiny`](../itsm-tiny/), or `events.json` for typed values, which only JSON can write. `tiny` names the committed
`../itsm-tiny/events.csv`, which is not changed. A **record** is the position of an event in its file, from 1
(ADR-0014). A folder under `rules/` holds one submitted body, `rule.json` (not always a JSON value), and
`expected.json` with `limits` and either `accepted` or `refused`.

## Names of the expected values

The names are those of the [data model](../../../docs/engineering/ai-engineering/phase-07/data-and-api.md). A member
`why` says in words how the value beside it follows. A test drops every `why`.

| Member | Holds |
| --- | --- |
| `evaluations[].totals` | The count columns of `sla_result` |
| `evaluations[].groups` | The four groups of ADR-0049, which add up to the cases |
| `evaluations[].compliance` | The members of `compliance` in the API |
| `evaluations[].cases` | The columns of `sla_case`; instants follow from the records |
| `text_forms` | For typed values: whether each record holds the attribute, and its text |
| `accepted` | The columns of `sla_rule` that can be worked out by hand; `document` is the canonical document. Checksums are left out: no one computes them by hand |
| `refused` | `rule`, `limit`, `count`, `position`. A member that the answer does not hold is `null` |

## The logs and the rule each one pins

| Fixture | Pins |
| --- | --- |
| `tiny` | The three rules that ADR-0049 names, on `itsm-tiny`; two of them give a breach |
| `limit-boundary` | A limit met exactly and passed by one microsecond; wall-clock time in UTC whatever the offset |
| `no-end` | A breach without a recorded end, from the case's own later events, with two events at the latest timestamp; open with no record beyond the limit, also with the last record exactly at it; an end only before the start |
| `starts` | The earliest start counts; a start instant with two steps; a case without a start; a start that is only a `start` event; a `start` event of the end activity is no end |
| `end-at-start-instant` | An end at the start's instant with the next end in time (met), late, and absent (undetermined for the order), in either written order |
| `applicability` | Two starts at the first instant that differ on the condition: undetermined for the attribute, in no denominator; another value; not recorded |
| `changes` | A value that changes after the start, where the rule applies and where it does not; another value at the start's instant is no change |
| `changes-unmarked` | An absent later value is no change; a later event that is not a step is one; cases without a start or with unrecorded applicability carry no mark |
| `conditions` | Two conditions and two values; `other_value` before `attribute_not_recorded`; each step is judged on all conditions |
| `typed-numbers` | Text forms of numbers (`1` is not `1.0`), a text, an absent value and a JSON null |
| `typed-other` | Booleans (`true` is not `True`), a list and an object equal no text; a later list or object is no change (chosen by T1) |

## The rule documents

At a limit, accepted: `accepted-bytes-at-limit` (16,384 bytes), `accepted-name-at-limit` (200),
`accepted-attribute-at-limit` (255), `accepted-activity-at-limit` and `accepted-value-at-limit` (4,096),
`accepted-conditions-at-limit` (4), `accepted-values-at-limit` (50), `accepted-within-smallest` (1),
`accepted-within-largest` (315,360,000). `accepted-canonical` pins the canonical document and that a name is not part
of a rule.

| Refusal of ADR-0049 | Fixtures, all named `refused-…` |
| --- | --- |
| 1 `too_large` | `bytes-one-over`, `too-large-and-not-json` |
| 2 `not_json` | `not-json-cut-short`, `not-json-byte-order-mark` |
| 3 `duplicate_member` | `duplicate-member` |
| 4 `wrong_shape` | `member-missing`, `member-unknown`, `value-not-text`, `empty-values-list` (chosen by T1), `shape-before-format` |
| 5 `unsupported_format` | `format-other`, `version-two`, `version-fraction` |
| 6 `invalid_name` | `name-empty`, `name-too-long`, `attribute-too-long`, `activity-too-long`, `value-too-long`, `activity-leading-space`, `value-white-space`, `activity-surrogate`, `names-in-two-places` |
| 7 `too_many_conditions` | `too-many-conditions` |
| 8 `too_many_values` | `too-many-values` |
| 9 `duplicate_condition` | `duplicate-attribute`, `duplicate-value` |
| 10 `invalid_limit` | `within-zero`, `within-one-over`, `within-fraction` |
| 11 `same_activity` | `same-activity` |

The limits that depend on a setting are written for the default values. In the documents with long strings, the
repeated letters and the padding spaces were written by a one-line command; no expected value was computed by it.

License: CC0-1.0.
