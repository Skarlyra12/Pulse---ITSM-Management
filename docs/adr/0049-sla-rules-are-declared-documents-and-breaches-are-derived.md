# ADR-0049: An SLA rule is a declared document, and a breach is a verdict derived from the first start and the first end that the log records

- Status: Accepted (owner, G2 of Phase 07, 2026-12-31), with the section "Made exact after the design gate"
- Date: 2026-12-29
- Approved by the owner at the design gate (2026-12-29) as the basis of Phase 07, with two guardrails that this
  text carries under "The verdict" and "Totals": the uncertainty of an evaluation is kept, and a case of unknown
  applicability is outside the applicable denominator and reported on its own
  ([record](../engineering/ai-engineering/phase-07/g1-decision.md)). Accepted with the phase at G2
  ([record](../engineering/ai-engineering/phase-07/g2-decision.md)).

## Context

The roadmap asks for "user-defined SLA rules (for example 'P1 resolved within 4 hours') evaluated against events,
so each breach is derived and traceable, never an imported flag". The glossary says the same of an SLA.

A rule needs four answers that change its numbers: which cases it applies to, when its clock starts and stops,
what "within" means, and what is said of a case whose end is not in the log. Three more come from what the earlier
phases decided: a case attribute can change inside a case; two events can share an instant without a recorded
order (ADR-0014, ADR-0045); and the last event of a case is no proof that the case is finished (ADR-0028).

A rule is also a new kind of input, as a reference model was in Phase 06 (ADR-0044).

Measured on the committed logs ([output](../engineering/ai-engineering/phase-07/evidence/p07-measurements.txt)):
"P1 resolved within 4 hours" applies to 6 of 100 ITSM cases, of which 3 are met and 3 breached; 93 cases record
another priority and 1 records none. No attribute changes inside a case in any committed log. With dates only, all
6 are undetermined, because the start and an end then share an instant.

## Decision

### The document

```json
{"format": "pulse-sla-rule", "version": 1, "name": "P1 resolved within 4 hours",
 "applies_to": [{"attribute": "priority", "values": ["P1"]}],
 "start": {"activity": "Register incident"},
 "end": {"activity": "Resolve"},
 "within_seconds": 14400}
```

- The top level is an object with exactly the seven members above.
- `applies_to` is a list of at most 4 **conditions**; an empty list means that the rule applies to every case. A
  condition has exactly `attribute`, a name, and `values`, a list of 1 to 50 different texts. A case has to meet
  every condition.
- `start` and `end` are objects with exactly `activity`. The two activities differ.
- `within_seconds` is the limit, a whole number from 1 to 315,360,000.
- `name` is a label for people. It is not part of the rule.

### What the import refuses

The rules are checked in the order of the table, each over the whole document before the next, and the first that
fails is the answer; within a rule, the first failure in document order. The answer holds the rule's name, its
limit or count where it has one, and a position: a JSON Pointer cut back to the last value that is reached through
the format's own members, as in ADR-0044. **It never repeats a submitted value** (ADR-0009). Which rule has a
limit, a count and a position, and where the position points, is stated rule by rule under "Made exact after the
design gate", below.

| # | Rule | Refused when |
| --- | --- | --- |
| 1 | `too_large` | The body is longer than `PULSE_SLA_RULE_MAX_BYTES` (16,384). Checked before anything is read |
| 2 | `not_json` | The body is not UTF-8, begins with a byte order mark, or is not one JSON value |
| 3 | `duplicate_member` | An object has two members of the same name |
| 4 | `wrong_shape` | A matter of members and JSON types: a missing or unknown member, a value of another type. Also a `values` list without a value (made exact, below) |
| 5 | `unsupported_format` | `format` is another text, or `version` another number than 1, or 1 written with a fraction or an exponent |
| 6 | `invalid_name` | `name` has no character or more than 200; an attribute name none or more than 255; an activity or a value none or more than `PULSE_MAX_FIELD_LENGTH`; any of them holds a NUL or an unpaired surrogate; an activity begins or ends with white space, or a value is white space only. The import of a log trims an activity and drops such a value, so neither could ever match |
| 7 | `too_many_conditions` | More than 4 conditions |
| 8 | `too_many_values` | A condition has more than 50 values |
| 9 | `duplicate_condition` | Two conditions name one attribute, or a condition holds one value twice |
| 10 | `invalid_limit` | `within_seconds` is not a whole number from 1 to 315,360,000, or is written with a fraction or an exponent |
| 11 | `same_activity` | `start` and `end` name the same activity |

The document is read in one pass. Nothing is built from it that grows faster than its bytes.

### Made exact after the design gate (2026-12-29)

On questions of the fixtures' author, before any reader existed. No rule, limit or code is added and none changes.
One row of the table above gains a case that the format already excluded and no rule named (rule 4, the first
line below), and one sentence of "What is evaluated" is read in the wider of its two senses (the last line). The
answers follow those of a reference model (ADR-0044, and the reader of the conformance module as built).

- **A `values` list without a value is refused by rule 4, `wrong_shape`,** at the list. The format says 1 to 50
  values, so an empty list is not what the format has there. It has no limit and no count.
- **The members of an answer.** The reader's answer always has four members: `rule`, `limit`, `count`, `position`.
  A member that a rule does not have is null, as in the answer for a reference model. That answer has a fifth
  member, `exceeded`, for its one rule with several limits; no rule of an SLA document has several, so this answer
  has none. No member ever holds a submitted value: `count` is a number of conditions or of values that the reader
  counted, never the number submitted as `within_seconds`.

| # | Rule | `limit` | `count` | `position` |
| --- | --- | --- | --- | --- |
| 1 | `too_large` | `PULSE_SLA_RULE_MAX_BYTES` (16,384) | none | none |
| 2 | `not_json` | none | none | none |
| 3 | `duplicate_member` | none | none | The object that holds the repeated member |
| 4 | `wrong_shape` | none | none | The value of another type, or the empty `values` list; for a missing or an unknown member, the object that holds it. `""` is the whole document |
| 5 | `unsupported_format` | none | none | `/format` or `/version` |
| 6 | `invalid_name` | That of the kind of name at the position: 200 for `/name`, 255 for an attribute, `PULSE_MAX_FIELD_LENGTH` (4,096) for an activity or a value. It is given for every way the rule fails: no character, too long, a NUL, an unpaired surrogate, white space | none | The name itself: `/name`, `/applies_to/0/attribute`, `/applies_to/0/values/0`, `/start/activity`, `/end/activity` |
| 7 | `too_many_conditions` | 4 | The number of conditions | none: the rule counts over the document, as the blocks rule of ADR-0044 does |
| 8 | `too_many_values` | 50 | The number of values of that condition | The condition, `/applies_to/0`: the object that the rule names, as ADR-0044 places its rules 9 and 10 at the block |
| 9 | `duplicate_condition` | none | none | The later of the two equal texts: `/applies_to/1/attribute` for an attribute named twice, `/applies_to/0/values/1` for a value held twice |
| 10 | `invalid_limit` | 315,360,000, for every way the rule fails: 0, a negative number, one above, a fraction, an exponent | none | `/within_seconds` |
| 11 | `same_activity` | none | none | none: the rule names two members, neither alone breaks it, and it can fail in one place only |

- **The indexes in the table are examples.** A position holds the index of the condition and of the value that
  the rule found, counted from 0 in the order of the document.
- **Document order within a rule** is the order in which the values at the reported positions begin in the text,
  as in ADR-0044. So for members of one object it is the order in which they are written, not that of the example
  above. Two failures at one position give one answer.
- **Through the API,** rules 2 to 11 are answered with 422 `sla-rule-not-valid` and these four members. Rule 1 is
  answered before the reader by the platform's body limit, with its existing answer and no rule member, as for a
  reference model; the reader checks the length as well, for every other caller.
- **Limits that follow a setting** (rules 1 and 6) are written in fixtures for the default values.
- **White space in rule 6 is what the import of a log trims** (on a question of the engine's author). The rule
  gives its own reason: the import trims an activity and drops a value of white space, so neither could ever
  match. The import trims with Python's `str.strip()` (`apps/api/src/pulse/modules/ingestion/normalize.py`): every
  character for which `str.isspace()` is true, which is the white space of Unicode, a no-break space among it, and
  the four separators U+001C to U+001F. So an activity is refused when it begins or ends with such a character,
  and a value when it holds nothing else. An activity of a rule and an activity of an imported log can then never
  differ by white space at their edges alone, which is what the rule is for (TB-35 is not repeated). A value that
  begins or ends with white space and holds another character is accepted, because the import keeps such a value
  as it is. The rule says nothing of white space in `name` or in an attribute name, and this line adds nothing.
  No fixture is touched: each of them uses the plain space.
- **Array indexes count as the format's own,** as in ADR-0044, also the indexes under `values` (a reading of the
  engine's author). So a repeated member in an object that stands where a value should stand is refused by rule 3
  at that object, for example `/applies_to/0/values/0`, and anything inside a member that the format does not have
  is reported at the object that holds that member. A position holds the format's own member names and indexes,
  and never a submitted name.
- **Nesting decides no answer** (a reading of the engine's author). The format has no rule on depth, and a body
  within the limit of bytes can nest about 8,000 deep, which is more than a parser that calls itself reads. Rule 2
  asks only whether the body is one JSON value by RFC 8259. A deep body that is one is judged by rules 3 and 4,
  so an array at the top level is `wrong_shape` at `""` however deep it is; a body that is not one is `not_json`;
  and neither is ever a server error (the lesson of TB-18, which ADR-0044 met with a count of nesting before
  parsing). The reader therefore reads JSON in one pass without calling itself, and takes exactly what RFC 8259
  has: no `NaN` or `Infinity`, no comment, and only space, tab, line feed and carriage return between values.
- **A met case whose end stands at the start's instant names no end** (a reading of the engine's author; the data
  model says it of the columns). Its end record, end time and elapsed time are empty: the verdict holds in
  whichever order, so no one end decided it. The fixture for an end at the start's instant pins it in its cases
  E1 and E6.
- **The mark of an end at the start's instant is a fact of the events,** set for every case with a start: it is
  true exactly when a step of the end activity has the start's timestamp, whatever the verdict. So it is also
  true for a case to which the rule does not apply (pinned by case A6 of the fixture for applicability) and for
  one whose applicability is not recorded (no fixture holds such a case). It is false for a case without a start.
  It touches no verdict and no total. The changed mark stays as "What is evaluated" limits it.
- **A later list or object is a change.** In "What is evaluated", a case changes when a later event records for an
  attribute of a condition a text form that is not among the start's values, **or records it as a list or an
  object.** The record already reads a list or an object as "recorded with another value" when it decides whether
  the rule applies; the same reading holds for the mark. Such a value has no text form, so it is among no start's
  values, also when a step of the start records a list or an object itself: the two are not compared. An event
  that does not record the attribute is no change. The verdict is not touched by the mark, as before.

### Identity

The **canonical document** is the JSON of the rule without its name: keys sorted, no white space, UTF-8, the
conditions in UTF-8 byte order of their attribute names and the values of each in byte order. A rule's checksum is
the SHA-256 of that, and its ID the UUIDv5 of the checksum. The same content imported twice is one rule, under the
name it was first given. A rule is immutable, and is deleted only while no result and no live job names it.

### What is evaluated

For one case, with A the start activity, B the end activity and L the limit:

- Only **steps** count, as ADR-0039 defines them: a `start` event of A does not start the clock.
- **The start** is the earliest instant of the case with a step of A. A case without one has the verdict
  `no_start`.
- **Whether the rule applies** is read from the steps of A at that instant. A condition holds for a step when its
  event records the attribute as a text, a number or a boolean whose **text form** equals one of the values exactly.
  The text form of a number or a boolean is the one PostgreSQL writes, so `1` is not `1.0` and `true` is not `True`.
  An attribute recorded as a list or an object is recorded with another value: it equals no text. An attribute
  that the event does not record meets no condition.
  - Every such step meets every condition: **the rule applies.**
  - None does: **the rule does not apply.** The verdict is `not_applicable`, with `other_value` when a step records
    another value for some condition's attribute, and `attribute_not_recorded` otherwise.
  - They differ: **the log does not record whether the rule applies.** The verdict is `undetermined`, reason
    `attribute`. Such a case is counted with neither of the two groups above, and in no denominator of them.
- **Typed values come from the file.** A CSV file records every value as text. A JSON or XES file can record a
  number or a boolean, and the import keeps the type (an XES `float` written as `1` is stored as `1.0`). So one log
  in three formats gives one evaluation only where the attributes of the rule's conditions have the same text form
  in each; where they do not, the rule can apply in one import and not in another.
- **The value at the start decides, and a change is counted on both sides.** For an attribute of a condition, the
  start's values are the text forms that the steps of A at the start's instant record for it. A case **changes**
  when an event of the case at a later instant than the start, a step or not, records for such an attribute a text
  form that is not among the start's values, or records it as a list or an object (made exact, above). An event at
  the start's instant is not later: its order is not recorded. The verdict does not change. Changed cases are counted and listed apart for the cases to which the rule
  applies and for those to which it does not: a case that records P3 at its start and P1 afterwards is
  `not_applicable` for another value, carries the mark, and is counted among the second. A case without a start,
  or undetermined for the attribute, carries no mark.
- **The end** is the first step of B after the start: at a later instant, or at the start's instant in the orders
  that put it after the start (below). A step of B before the start is not an end.
- **Elapsed time** is the end's timestamp less the start's, in whole microseconds of UTC wall-clock time
  (ADR-0028). **"Within" includes the limit:** an elapsed time equal to L is within it.

### The verdict

The verdict of a case to which the rule applies is the one that every admissible order of its steps gives
(ADR-0045). Orders can differ only when a step of B shares the instant of the start. This walk is equivalent and
tries no order.

Let *next* be the earliest instant later than the start with a step of B, if any, and *last* the latest timestamp
of any event of the case, a step or not.

| Without a step of B at the start's instant | Verdict |
| --- | --- |
| *next* exists and is within L of the start | `met` |
| *next* exists and is later | `breached`, detail `end_recorded` |
| No *next*, and *last* is later than L after the start | `breached`, detail `end_not_recorded` |
| No *next*, and *last* is not | `open` |

With a step of B at the start's instant, one order puts it after the start, where the limit is met with no time
elapsed, and another puts it before, where the table above decides. So the verdict is `met` when the table says
`met`, and `undetermined` with the reason `order` otherwise.

- **A breach without a recorded end rests on the case's own events:** it is stated only when the case has an event
  later than the limit, so that whatever follows, no end lies within it. The end of the log as a whole is never
  used.
- **`open` says that the log does not decide yet.** It is not a verdict on the case.
- A case has exactly one of six verdicts: `no_start`, `not_applicable`, `met`, `breached`, `open`, `undetermined`.

**On `itsm-tiny`.** "Every incident resolved within 3 hours" (10,800 s): INC-1, INC-3 and INC-4 are met with 7,200
s each, INC-3 by its first Resolve; INC-2 is breached with 12,600 s, from record 6 to record 11. "P1 resolved within
4 hours": INC-4 is met; INC-1 (P2) and INC-3 (P3) are not applicable for another value, and INC-2 because it records
no priority. "P2 resolved within 1 hour 30 minutes": INC-1 is breached with 7,200 s against 5,400 s.

### What a verdict names

A row per case holds its verdict and detail; the record and time of the start; the record, time and elapsed time
of the end, where a later end decided the verdict; the record of the case's last event, for a breach without an
end; and the two marks, an end at the start's instant and a changed attribute. Among several steps of one instant,
and among several events with the case's latest timestamp, the one with the lowest source position is named, a
convention as in ADR-0045. Each record is a row of the case's events.

### Totals

- **Every case is in exactly one of four groups,** and the four add up to the cases: without a start; the rule
  does not apply, by detail; the log does not record whether it applies (`undetermined` for the attribute); the
  rule applies. The **applicable** cases are the last group: the met, the breached, the open and those undetermined
  for an order.
- **Wherever breached cases are counted, those without a recorded end are counted beside them.** The two reasons of
  `undetermined` are never added into one number: one is a case of the rule, the other may not be.
- **Compliance** is the met cases over the decided ones, met plus breached. Beside it stands the range over the
  applicable cases: at least the met ones, at most those plus the open ones and those undetermined for an order.
  The cases of which the log does not record whether the rule applies are in neither end and in no denominator;
  they are stated beside the range as cases that may belong to the rule. When no case is decided there is no
  figure. The API sends whole numbers and no ratio.

### What is not claimed, and not built

- A breach says that the record holds no end within the limit. It does not say why, and a step can happen without
  being recorded.
- **Time is wall-clock time in UTC.** No business calendar, no working hours, no holiday, no time zone and no pause
  of the clock. Every result says so.
- No verdict is attributed to a resource, and no page counts breaches per resource.
- No flag of a log is ever read as a breach. A log's own "breached" column is an attribute like any other.
- Not in this version of the format: the last end instead of the first, several starts or ends, a clock that pauses
  or restarts, conditions other than equality with a listed value, limits that depend on an attribute, and rules
  about counts or resources.

## Alternatives considered

- **An imported breach flag.** Excluded by the roadmap: it cannot be traced to events.
- **Open cases judged against the latest event of the log.** It turns most open cases into breaches or leaves them
  open on the assumption that the log is complete up to its end. ADR-0028 declined that assumption for case
  completeness; the same holds here.
- **The rule applies when any event of the case records the value,** or by the last value. A case that became P1 an
  hour before it was resolved would then be measured from its registration against the P1 limit. Reading the value
  at the start is what the example of the roadmap means for a case whose priority does not change, and is stated for
  one whose priority does.
- **`undetermined` whenever the attribute changes.** The log records every value; it is the rule that has to say
  which one counts. It says so, and the changed cases are counted on both sides.
- **Counting a case whose start is not unique among the applicable ones.** It would put into the denominator of the
  range a case that may not belong to the rule at all. It is counted on its own.
- **The last end,** so that a reopened incident counts until its final resolution. It makes a met verdict
  provisional for every case that may still be reopened. A second kind of end is a later version of the format.
- **Business calendars.** A real need, and a subsystem of its own: calendars, zones, holidays, and their own
  provenance. Phase 04 left it out for the same reason.
- **A rule language with expressions.** More power, and an interpreter for untrusted input. A fixed document with
  equality conditions can be checked by reading it.
- **Evaluating on request, without storing.** A result of a million events is read in the worker like every other
  analysis, and a stored result opens again with the same numbers (ADR-0012).

## Consequences

- A log with a coarse clock gives undetermined verdicts wherever a start and an end share an instant, and the page
  says why.
- Cases whose priority is not recorded on their first step are outside every rule about priority. They are counted
  apart from those with another value, so that a reader sees how many might belong to it.
- No committed log shows, at its recorded precision, a verdict that depends on an order, a start that is not
  unique, or a changed attribute. A breach without a recorded end and an open case occur in the noisy logs only,
  where a change removed a step. All five are proved on hand-written fixtures.
- A value recorded as a number or a boolean can be tested only from a JSON or XES file, since CSV records text. The
  fixtures for it are JSON, and the rule is tested through the import and the read of events, not in the engine,
  which receives text.
- The glossary gets entries for SLA rule, start, end, limit and the six verdicts. "Undetermined" then has a fourth
  meaning in Pulse and "open" a second; the glossary names all of them.
- Changing any rule of the evaluation is a new algorithm version; changing the document is a new format version
  (ADR-0050).
